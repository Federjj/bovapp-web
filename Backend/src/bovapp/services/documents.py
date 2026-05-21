"""Generador HTML → PDF / PPTX usando templates Jinja2 + Playwright.

Flujo:
  1. Recibe spec: `[{template: "flota/01_portada", data: {...}}, {...}]`
  2. Renderiza cada slide con Jinja2 (filter `money` registrado).
  3. Para cada slide:
       - reescribe paths relativos `../assets/X` a `file:///...` absolutos
       - escribe el HTML a un archivo temporal en el dir de templates (para que
         los paths relativos resuelvan correctamente)
       - abre con Chromium headless de Playwright en viewport 1280x720
       - genera PDF (1 página por slide) o screenshot PNG (para PPTX)
  4. PDF: concatena los PDFs por-slide con pypdf.
     PPTX: arma una presentación 16:9 con python-pptx, una imagen por slide.

Nota: Playwright requiere `chromium` instalado (`playwright install chromium`).
"""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import mimetypes
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any, Literal

import fitz  # PyMuPDF
from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.async_api import async_playwright
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Emu, Pt
from pypdf import PdfReader, PdfWriter

logger = logging.getLogger(__name__)


class DocumentRenderError(Exception):
    """Falla al renderizar un documento."""


# El path se resuelve relativo al package. En el container Docker el código vive
# en /app/src/bovapp/... y los templates en /app/templates/slides/.
_BACKEND_ROOT = Path(__file__).resolve().parent.parent.parent.parent
SLIDES_DIR = _BACKEND_ROOT / "templates" / "slides"
ASSETS_DIR = SLIDES_DIR / "assets"

SLIDE_WIDTH_PX = 1280
SLIDE_HEIGHT_PX = 720
ICONS_DIR = SLIDES_DIR / "assets" / "icons"
# PPTX 16:9: 13.333" x 7.5" → en EMU (914400 per inch). python-pptx default ya es 16:9
# pero lo forzamos por las dudas.
PPTX_WIDTH_EMU = Emu(13333333)  # 13.333 inches
PPTX_HEIGHT_EMU = Emu(7500000)  # 7.5 inches


# ============================== Jinja2 filters ==============================


def _money(value: Any) -> str:
    """Formatea número con coma de miles. Acepta None, str, int, float, Decimal.

    Examples:
        >>> _money(87600) → "87,600"
        >>> _money(7000.5) → "7,000.50"
        >>> _money(None) → "0"
        >>> _money("39600") → "39,600"
    """
    if value is None or value == "":
        return "0"
    try:
        n = float(value)
    except (ValueError, TypeError):
        return str(value)
    if n == int(n):
        return f"{int(n):,}"
    return f"{n:,.2f}"


def _as_dict(value: Any) -> dict[str, Any]:
    """Devuelve el valor si es dict, sino un dict vacío. Defensa contra LLM
    que pasa strings donde se espera un objeto."""
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    """Devuelve el valor si es list, sino lista vacía."""
    return value if isinstance(value, list) else []


_env = Environment(
    loader=FileSystemLoader(str(SLIDES_DIR)),
    autoescape=select_autoescape(["html", "j2"]),
)
_env.filters["money"] = _money
_env.filters["as_dict"] = _as_dict
_env.filters["as_list"] = _as_list


# ============================== Render HTML ==============================


def _asset_data_url(filename: str) -> str:
    """Devuelve un data: URL base64 con el contenido del asset.

    Usado para embeber imágenes y JS directamente en el HTML, así no dependen
    de paths file:// (que dom-to-pptx no puede cargar desde SVGs internos).
    """
    asset_path = ASSETS_DIR / filename
    if not asset_path.exists():
        # Si no existe, devolvemos el path original para que falle visiblemente
        return f"../assets/{filename}"
    mime, _ = mimetypes.guess_type(str(asset_path))
    if mime is None:
        mime = "application/octet-stream"
    data = asset_path.read_bytes()
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:{mime};base64,{b64}"


def render_slide_html(
    template_id: str,
    data: dict[str, Any],
    *,
    embed_assets: bool = False,
) -> str:
    """Renderiza un slide a HTML string usando su template Jinja2 + data.

    Args:
        template_id: relativo a SLIDES_DIR, sin extensión (ej: "flota/01_portada").
        embed_assets: si True, embebe las imágenes/JS de `../assets/` como
            data:URL base64. Si False (default), reescribe a `file:///abs/path/`.
            Usar embed_assets=True cuando el HTML va a ser procesado por código
            cliente-side que no maneja file:// (como dom-to-pptx que arma SVGs).
    """
    template_path = f"{template_id}.html.j2"
    try:
        template = _env.get_template(template_path)
    except Exception as exc:
        raise DocumentRenderError(
            f"Template no encontrado: {template_path} (en {SLIDES_DIR})"
        ) from exc

    try:
        html = template.render(**data)
    except Exception as exc:
        # Hint específico para el error más común: el LLM pasó un string donde
        # el template esperaba un objeto/lista. Le damos pistas concretas para
        # que pueda reintentar con el shape correcto.
        hint = ""
        err_str = str(exc).lower()
        if "has no attribute" in err_str or "is undefined" in err_str:
            hint = (
                f"\n\nHINT para el LLM: el template '{template_id}' espera que "
                f"sus variables sean OBJETOS o LISTAS DE OBJETOS, NO strings. "
                f"Revisá el manifest.json y asegurate de que cada variable "
                f"matchee el shape (ej. 'totales' debe ser un dict con claves "
                f"como 'ingresos','gastos','ganancia_neta'; 'meses' debe ser "
                f"list[dict] no un string). Recibido data keys: "
                f"{list(data.keys())}"
            )
        raise DocumentRenderError(
            f"Error al renderizar {template_path}: {exc}{hint}"
        ) from exc

    if embed_assets:
        # Reemplazar `'../assets/FILENAME'` o `"../assets/FILENAME"` con data: URLs
        # Captura el nombre del archivo y lo resuelve a base64.
        def _replace(match: re.Match[str]) -> str:
            quote = match.group(1)
            filename = match.group(2)
            return f"{quote}{_asset_data_url(filename)}"

        html = re.sub(
            r"""(['"])\.\./assets/([^'"\s)]+)""",
            _replace,
            html,
        )
    else:
        # Reescribir paths relativos `../assets/X` → `file:///abs/path/assets/X` para
        # que Chromium los resuelva al abrir con set_content (los paths relativos
        # de un archivo en /tmp no resolverían a la carpeta correcta).
        assets_url = f"file://{ASSETS_DIR.as_posix()}/"
        html = re.sub(r"""(['"])\.\./assets/""", r"\1" + assets_url, html)
    return html


# ============================== Rendering con Playwright ==============================


async def _slide_html_to_pdf_bytes(html: str) -> bytes:
    """Toma HTML completo de UN slide y devuelve PDF de 1 página (1280x720)."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--no-sandbox"])
        try:
            page = await browser.new_page(
                viewport={"width": SLIDE_WIDTH_PX, "height": SLIDE_HEIGHT_PX}
            )
            await page.set_content(html, wait_until="networkidle")
            # `print_background=True` para que se vea el fondo azul/gradient del slide
            pdf = await page.pdf(
                width=f"{SLIDE_WIDTH_PX}px",
                height=f"{SLIDE_HEIGHT_PX}px",
                print_background=True,
                margin={"top": "0", "right": "0", "bottom": "0", "left": "0"},
                prefer_css_page_size=False,
            )
            return pdf
        finally:
            await browser.close()


async def _slide_html_to_png_bytes(html: str) -> bytes:
    """Toma HTML completo de UN slide y devuelve PNG 1280x720 (para PPTX)."""
    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--no-sandbox"])
        try:
            page = await browser.new_page(
                viewport={"width": SLIDE_WIDTH_PX, "height": SLIDE_HEIGHT_PX}
            )
            await page.set_content(html, wait_until="networkidle")
            png = await page.screenshot(
                type="png",
                full_page=False,
                clip={"x": 0, "y": 0, "width": SLIDE_WIDTH_PX, "height": SLIDE_HEIGHT_PX},
            )
            return png
        finally:
            await browser.close()


# ============================== Combinadores ==============================


async def slides_to_pdf(slides: list[dict[str, Any]]) -> bytes:
    """Genera un PDF concatenando todos los slides.

    `slides` = [{"template": "flota/01_portada", "data": {...}}, ...]
    """
    if not slides:
        raise DocumentRenderError("Lista de slides vacía")

    pdfs: list[bytes] = []
    for i, slide in enumerate(slides):
        template_id = slide.get("template")
        data = slide.get("data", {})
        if not template_id:
            raise DocumentRenderError(f"Slide #{i} sin 'template'")
        html = render_slide_html(template_id, data)
        try:
            pdf_bytes = await _slide_html_to_pdf_bytes(html)
        except Exception as exc:
            raise DocumentRenderError(
                f"Falló render de slide #{i} ({template_id}): {exc}"
            ) from exc
        pdfs.append(pdf_bytes)

    # Concatenar todos los PDFs en uno solo
    writer = PdfWriter()
    for pdf_bytes in pdfs:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        for page in reader.pages:
            writer.add_page(page)

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


async def slides_to_pptx_visual(slides: list[dict[str, Any]]) -> bytes:
    """PPTX modo `visual`: cada slide = imagen PNG full-bleed.

    Calidad visual perfecta (idéntico al HTML), pero **no editable**.
    Útil para mandar/presentar sin que el receptor pueda modificar.
    """
    if not slides:
        raise DocumentRenderError("Lista de slides vacía")

    images: list[bytes] = []
    for i, slide in enumerate(slides):
        template_id = slide.get("template")
        data = slide.get("data", {})
        if not template_id:
            raise DocumentRenderError(f"Slide #{i} sin 'template'")
        html = render_slide_html(template_id, data)
        try:
            png_bytes = await _slide_html_to_png_bytes(html)
        except Exception as exc:
            raise DocumentRenderError(
                f"Falló render de slide #{i} ({template_id}): {exc}"
            ) from exc
        images.append(png_bytes)

    pres = Presentation()
    pres.slide_width = PPTX_WIDTH_EMU
    pres.slide_height = PPTX_HEIGHT_EMU
    blank_layout = pres.slide_layouts[6]  # blank layout (sin placeholders)

    for png_bytes in images:
        pptx_slide = pres.slides.add_slide(blank_layout)
        pptx_slide.shapes.add_picture(
            io.BytesIO(png_bytes),
            left=Emu(0),
            top=Emu(0),
            width=PPTX_WIDTH_EMU,
            height=PPTX_HEIGHT_EMU,
        )

    out = io.BytesIO()
    pres.save(out)
    return out.getvalue()


def _pdf_bytes_to_pptx_bytes(pdf_bytes: bytes) -> bytes:
    """Convierte PDF a PPTX editable usando PyMuPDF + python-pptx.

    Estrategia:
      1. Para cada página del PDF:
         a. Rasterizamos la página completa como imagen PNG (alta res) → fondo full-bleed
            del slide. Esto garantiza que el diseño visual sea idéntico al HTML
            (colores, gradientes, charts, gráficos vectoriales).
         b. Extraemos cada span de texto con su bounding box, font y color desde el PDF
            (porque Playwright print-to-PDF preserva texto vectorial, no rasterizado).
         c. Para cada span, agregamos una caja de texto EDITABLE en la posición exacta
            (sin borde, sin fill) con el texto, font size y color del original.

    Resultado: el slide se ve idéntico al HTML, y si abrís en PowerPoint podés hacer
    click sobre cualquier texto y editarlo. Las cajas editables se superponen
    perfectamente con el texto rasterizado del fondo, así que la primera vista es
    indistinguible. Cuando editás, el texto cambia (queda el texto viejo "detrás"
    en la imagen pero al cambiar el texto se cubre con el nuevo).

    Tradeoffs honestos:
      - Charts/SVG quedan como imagen (en el fondo). No editables.
      - Si editás un texto y queda más corto, podés ver el texto viejo "asomar" detrás
        (porque la imagen de fondo sigue con el texto original). Solución: el usuario
        puede borrar parte de la imagen o cubrir con un rectángulo.
      - Fonts: usa la que detecta del PDF; si PowerPoint no la tiene, sustituye por
        una similar (típicamente Calibri).
    """
    pdf = fitz.open(stream=pdf_bytes, filetype="pdf")
    pres = Presentation()
    pres.slide_width = PPTX_WIDTH_EMU
    pres.slide_height = PPTX_HEIGHT_EMU
    blank_layout = pres.slide_layouts[6]  # layout blank, sin placeholders

    # Render zoom: rasterizamos a 2x para que la imagen del fondo se vea nítida si el
    # PPTX se abre en pantalla grande.
    render_zoom = 2.0
    render_matrix = fitz.Matrix(render_zoom, render_zoom)

    try:
        for page in pdf:
            pptx_slide = pres.slides.add_slide(blank_layout)

            page_w_pt = float(page.rect.width)
            page_h_pt = float(page.rect.height)
            if page_w_pt <= 0 or page_h_pt <= 0:
                continue

            # Escala PDF pt → EMU del slide
            scale_x = float(pres.slide_width) / page_w_pt
            scale_y = float(pres.slide_height) / page_h_pt

            # 1) Imagen de fondo (rasterización de la página completa)
            pix = page.get_pixmap(matrix=render_matrix, alpha=False)
            png_bytes = pix.tobytes("png")
            pptx_slide.shapes.add_picture(
                io.BytesIO(png_bytes),
                left=Emu(0),
                top=Emu(0),
                width=pres.slide_width,
                height=pres.slide_height,
            )

            # 2) Cajas de texto editables superpuestas
            text_dict = page.get_text("dict")
            for block in text_dict.get("blocks", []):
                # block.type: 0 = text, 1 = image. Solo nos interesa el texto.
                if block.get("type", 0) != 0:
                    continue
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        text = span.get("text", "")
                        if not text.strip():
                            continue
                        bbox = span.get("bbox")
                        if not bbox or len(bbox) != 4:
                            continue
                        x0, y0, x1, y1 = bbox
                        width = (x1 - x0) * scale_x
                        height = (y1 - y0) * scale_y
                        if width <= 0 or height <= 0:
                            continue

                        # Margen extra horizontal para que texto editado no se trunque
                        extra_w = max(width * 0.15, 20000)  # ~20k EMU = ~0.02"
                        try:
                            tb = pptx_slide.shapes.add_textbox(
                                left=Emu(int(x0 * scale_x)),
                                top=Emu(int(y0 * scale_y)),
                                width=Emu(int(width + extra_w)),
                                height=Emu(int(height * 1.2)),  # un poco más alta
                            )
                        except Exception:
                            continue

                        tf = tb.text_frame
                        tf.margin_left = Emu(0)
                        tf.margin_right = Emu(0)
                        tf.margin_top = Emu(0)
                        tf.margin_bottom = Emu(0)
                        tf.word_wrap = False

                        para = tf.paragraphs[0]
                        run = para.add_run()
                        run.text = text

                        # Font size (en puntos)
                        font_size = span.get("size", 12)
                        try:
                            run.font.size = Pt(font_size)
                        except Exception:
                            pass

                        # Color (entero RGB en PDF: 0xRRGGBB)
                        color_int = span.get("color", 0)
                        try:
                            r = (color_int >> 16) & 0xFF
                            g = (color_int >> 8) & 0xFF
                            b = color_int & 0xFF
                            run.font.color.rgb = RGBColor(r, g, b)
                        except Exception:
                            pass

                        # Caja transparente sin borde — para que la imagen de fondo se vea
                        try:
                            tb.fill.background()
                        except Exception:
                            pass
                        try:
                            tb.line.fill.background()
                        except Exception:
                            pass
    finally:
        pdf.close()

    out = io.BytesIO()
    pres.save(out)
    return out.getvalue()


_DOM_TO_PPTX_CDN = "https://cdn.jsdelivr.net/npm/dom-to-pptx@latest/dist/dom-to-pptx.bundle.js"


# Regex para los <i class="material-icons">name</i>. Captura clases adicionales
# y el nombre del ícono, para reemplazar con un SVG inline preservando las clases.
_MATERIAL_ICON_RE = re.compile(
    r"""<i\s+class=(['"])([^'"]*\bmaterial-icons\b[^'"]*)\1[^>]*>\s*([a-z_]+)\s*</i>""",
    re.IGNORECASE,
)


def _load_icon_svg(name: str) -> str | None:
    """Lee el SVG del ícono Material por nombre. Devuelve None si no existe
    o si el archivo no es un SVG válido (puede haber quedado un HTML de error
    de un download fallido).
    """
    svg_path = ICONS_DIR / f"{name}.svg"
    if not svg_path.exists():
        return None
    try:
        text = svg_path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None
    # Validar: debe empezar con <svg o <?xml (después de cualquier whitespace inicial)
    stripped = text.lstrip()
    if not (stripped.startswith("<svg") or stripped.startswith("<?xml")):
        # No es un SVG válido (probablemente HTML de error 404). Logueamos y
        # devolvemos None para que el ícono no aparezca, en lugar de meter
        # el HTML del error como texto en el slide.
        logger.warning(
            "Asset icons/%s.svg no es un SVG válido (primeros 60 chars: %r). "
            "Lo ignoramos para no romper el slide.",
            name, stripped[:60],
        )
        return None
    return text


def _replace_material_icons_with_svg(html: str) -> str:
    """Reemplaza `<i class="material-icons">name</i>` por SVG inline.

    Necesario para PPTX porque dom-to-pptx no sabe sobre la font Material Icons
    (mete el nombre del ícono como texto literal "trending_up" en lugar del glifo).
    Al usar SVG inline con `fill="currentColor"`, el ícono hereda el color del CSS.
    """
    def _replace(match: re.Match[str]) -> str:
        classes = match.group(2)
        icon_name = match.group(3)
        svg_text = _load_icon_svg(icon_name)
        if svg_text is None:
            # Si no tenemos el SVG, dejamos el texto vacío (en lugar del nombre crudo)
            return f'<span class="{classes}"></span>'
        # Inyectar las clases en el <svg> raíz para que herede styles (font-size, color)
        # El style en el span le permite a dom-to-pptx ver el bounding box correcto
        return svg_text.replace(
            "<svg ",
            f'<svg class="{classes}" ',
            1,
        )

    return _MATERIAL_ICON_RE.sub(_replace, html)


_GRADIENT_IMAGE_BG_RE = re.compile(
    r"""background:\s*linear-gradient\([^;]+?url\(['"]?[^'")]+['"]?\)[^;]*?;""",
    re.IGNORECASE | re.DOTALL,
)


def _simplify_background_for_dom2pptx(html: str) -> str:
    """Reemplaza `background: linear-gradient(...) url('img.jpg');` por un color sólido.

    dom-to-pptx tiene un bug que crashea con esa combinación: arma un SVG inválido
    donde mete la URL de la imagen como `stop-color` del gradient. Las portadas
    del reporte usan esta sintaxis (overlay azul navy + imagen de bus de fondo).

    Reemplazo: dejamos solo el color sólido del overlay (azul navy #19376D) sin
    la imagen. Las portadas perderán la imagen del bus en PPTX pero el resto del
    diseño se mantiene.
    """
    return _GRADIENT_IMAGE_BG_RE.sub(
        "background: #19376D;", html
    )


def _preprocess_html_for_pptx(html: str) -> str:
    """Aplica todas las transformaciones necesarias antes de pasar a dom-to-pptx.

    1. Reemplaza Material Icons (fonts) por SVGs inline (dom-to-pptx no las soporta).
    2. Simplifica `background: gradient + url(image)` por color sólido (bug de
       dom-to-pptx con esa combinación).
    """
    html = _replace_material_icons_with_svg(html)
    html = _simplify_background_for_dom2pptx(html)
    return html


async def _slide_html_to_pptx_bytes_dom2pptx(html: str) -> bytes:
    """Convierte UN slide HTML a PPTX usando dom-to-pptx (JS lib en Playwright).

    dom-to-pptx recorre el DOM real, calcula estilos computados y posiciones, y
    mapea cada elemento a un shape nativo de PowerPoint (rectángulos, text boxes,
    tablas, imágenes). El resultado es un PPTX **completamente editable**,
    sin usar screenshots.

    El HTML que llega acá debe tener `embed_assets=True` para que las imágenes
    sean data:URLs (dom-to-pptx falla con file:// porque arma SVGs internos).
    """
    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--no-sandbox"])
        try:
            ctx = await browser.new_context(
                viewport={"width": SLIDE_WIDTH_PX, "height": SLIDE_HEIGHT_PX},
                accept_downloads=True,
            )
            page = await ctx.new_page()
            await page.set_content(html, wait_until="networkidle")
            # Inyectar dom-to-pptx desde CDN; requiere internet en el container
            await page.add_script_tag(url=_DOM_TO_PPTX_CDN)
            # Disparar el export. Como dom-to-pptx dispara un download del browser,
            # interceptamos ese evento para capturar los bytes.
            async with page.expect_download(timeout=60000) as dl_info:
                await page.evaluate(
                    "async () => { await window.domToPptx.exportToPptx('.slide', { fileName: 'out.pptx' }); }"
                )
            download = await dl_info.value
            tmp_path = await download.path()
            if tmp_path is None:
                raise DocumentRenderError("dom-to-pptx no produjo descarga")
            return Path(tmp_path).read_bytes()
        finally:
            await browser.close()


_NOTES_SLIDE_REL_TYPE = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide"
)


def _strip_notes_slide_rels(rels_xml: str) -> str:
    """Elimina los `<Relationship Type=".../notesSlide">` del XML de rels.

    Cuando mergeamos múltiples PPTX cada slide trae un rel a `notesSlide1.xml`
    (su slide de notas). Como solo hay UN `notesSlide1.xml` en el PPTX final y
    sus rels apuntan recíprocamente solo al primer slide, mantener esos rels
    en los slides 2+ deja refs cruzadas inválidas que PowerPoint detecta como
    corrupción ("tuvo que quitar contenido", bloquea edición).
    Solución: simplemente quitamos los rels de notesSlide en los slides mergeados.
    Los slides quedan sin "notas del orador" (que igual no usamos).
    """
    return re.sub(
        r'<Relationship\s+[^>]*Type="' + re.escape(_NOTES_SLIDE_REL_TYPE) + r'"[^>]*/>',
        "",
        rels_xml,
    )


def _merge_pptx_files(pptx_blobs: list[bytes]) -> bytes:
    """Mergea N archivos PPTX (cada uno con UN slide) en uno solo de N slides.

    dom-to-pptx genera un PPTX por slide (porque cada llamada exporta un `.slide`
    del DOM). Para reportes multi-slide, generamos uno por uno y mergeamos
    manipulando el ZIP/XML directamente.

    Fixes que aplica:
      1. **Skip entradas de directorio** del zip (terminan en '/') para no crear
         archivos vacíos basura en ppt/media/.
      2. **Strip notesSlide rels** de los slides mergeados (causaban refs cruzadas
         hacia notesSlide1.xml que solo referencia el primer slide → PowerPoint
         detectaba corrupción y bloqueaba la edición).
      3. **Renombra media files** con prefijo `merge{N}_` para evitar colisiones.
    """
    import zipfile

    if not pptx_blobs:
        raise DocumentRenderError("Lista de PPTX vacía para merge")
    if len(pptx_blobs) == 1:
        return pptx_blobs[0]

    base = io.BytesIO(pptx_blobs[0])
    base_data: dict[str, bytes] = {}
    with zipfile.ZipFile(base, "r") as zf:
        for name in zf.namelist():
            # Skip directory entries (no aportan contenido y mi código viejo
            # las renombraba a archivos vacíos basura)
            if name.endswith("/"):
                continue
            base_data[name] = zf.read(name)

    existing_slides = sorted(
        n for n in base_data if re.match(r"ppt/slides/slide\d+\.xml$", n)
    )
    next_idx = len(existing_slides) + 1

    pres_rels_path = "ppt/_rels/presentation.xml.rels"
    pres_xml_path = "ppt/presentation.xml"
    content_types_path = "[Content_Types].xml"

    pres_rels_xml = base_data[pres_rels_path].decode("utf-8")
    pres_xml = base_data[pres_xml_path].decode("utf-8")
    content_types_xml = base_data[content_types_path].decode("utf-8")

    for blob in pptx_blobs[1:]:
        with zipfile.ZipFile(io.BytesIO(blob), "r") as zf:
            names = zf.namelist()
            src_slide_names = [n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)]
            if not src_slide_names:
                continue
            src_slide = src_slide_names[0]
            src_slide_rels = src_slide.replace("ppt/slides/", "ppt/slides/_rels/") + ".rels"

            new_slide_name = f"ppt/slides/slide{next_idx}.xml"
            new_rels_name = f"ppt/slides/_rels/slide{next_idx}.xml.rels"
            base_data[new_slide_name] = zf.read(src_slide)

            # Copiar media files con prefijo único, evitando directorios
            media_map: dict[str, str] = {}
            for n in names:
                if not n.startswith("ppt/media/") or n.endswith("/"):
                    continue
                fname = n.split("/", 2)[-1]
                if not fname:  # blanco después de ppt/media/
                    continue
                new_fname = f"merge{next_idx}_{fname}"
                new_path = f"ppt/media/{new_fname}"
                if new_path not in base_data:
                    base_data[new_path] = zf.read(n)
                media_map[fname] = new_fname

            # Copiar rels del slide: reescribir paths de media y QUITAR notesSlide rel
            if src_slide_rels in names:
                rels_text = zf.read(src_slide_rels).decode("utf-8")
                for old, new in media_map.items():
                    rels_text = rels_text.replace(f"../media/{old}", f"../media/{new}")
                rels_text = _strip_notes_slide_rels(rels_text)
                base_data[new_rels_name] = rels_text.encode("utf-8")

            # Agregar el slide al presentation.xml.rels
            existing_ids = [int(m) for m in re.findall(r'Id="rId(\d+)"', pres_rels_xml)]
            next_rid = (max(existing_ids) if existing_ids else 0) + 1
            new_rel = (
                f'<Relationship Id="rId{next_rid}" '
                f'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" '
                f'Target="slides/slide{next_idx}.xml"/>'
            )
            pres_rels_xml = pres_rels_xml.replace(
                "</Relationships>", new_rel + "</Relationships>"
            )

            # Agregar el slide al presentation.xml (sldIdLst)
            existing_sld_ids = [int(m) for m in re.findall(r'<p:sldId\s+id="(\d+)"', pres_xml)]
            next_sld_id = (max(existing_sld_ids) if existing_sld_ids else 255) + 1
            new_sld = f'<p:sldId id="{next_sld_id}" r:id="rId{next_rid}"/>'
            pres_xml = re.sub(r"(</p:sldIdLst>)", new_sld + r"\1", pres_xml, count=1)

            # Override en [Content_Types]
            new_override = (
                f'<Override PartName="/{new_slide_name}" '
                f'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
            )
            if new_override not in content_types_xml:
                content_types_xml = content_types_xml.replace(
                    "</Types>", new_override + "</Types>"
                )

            next_idx += 1

    base_data[pres_rels_path] = pres_rels_xml.encode("utf-8")
    base_data[pres_xml_path] = pres_xml.encode("utf-8")
    base_data[content_types_path] = content_types_xml.encode("utf-8")

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in base_data.items():
            zf.writestr(name, data)
    return out.getvalue()


async def slides_to_pptx_editable(slides: list[dict[str, Any]]) -> bytes:
    """PPTX modo `editable`: cada slide HTML → PPTX editable con dom-to-pptx.

    Estrategia:
      - dom-to-pptx recorre el DOM real con getComputedStyle y getBoundingClientRect,
        y mapea cada elemento a un shape nativo de PowerPoint.
      - Resultado: PPTX 100% editable. Rectángulos de fondo son shapes, textos son
        cajas de texto editables, tablas son tablas PPTX, imágenes son imágenes,
        gradientes/sombras/border-radius se preservan.
      - Charts dinámicos de Chart.js: como ya se renderizaron en el canvas en
        Playwright, dom-to-pptx los captura como imagen (no editable, esperado).

    Para multi-slide, generamos un PPTX por slide y los mergeamos.
    """
    if not slides:
        raise DocumentRenderError("Lista de slides vacía")

    pptx_blobs: list[bytes] = []
    for i, slide in enumerate(slides):
        template_id = slide.get("template")
        data = slide.get("data", {})
        if not template_id:
            raise DocumentRenderError(f"Slide #{i} sin 'template'")
        # embed_assets=True es crítico: dom-to-pptx no puede cargar file:// URLs.
        # Además aplicamos pre-procesador específico para PPTX (íconos a SVG +
        # backgrounds simplificados para evitar el bug de gradient+image).
        html = render_slide_html(template_id, data, embed_assets=True)
        html = _preprocess_html_for_pptx(html)
        try:
            pptx = await _slide_html_to_pptx_bytes_dom2pptx(html)
        except Exception as exc:
            raise DocumentRenderError(
                f"Falló render dom-to-pptx slide #{i} ({template_id}): {exc}"
            ) from exc
        pptx_blobs.append(pptx)

    # Mergear todos los PPTX en uno
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _merge_pptx_files, pptx_blobs)


# Default público: el LLM y el endpoint exponen el modo `editable` como default
# porque el usuario lo pidió. Si querés calidad pixel-perfect, usá `visual`.
async def slides_to_pptx(
    slides: list[dict[str, Any]],
    mode: Literal["editable", "visual"] = "editable",
) -> bytes:
    if mode == "visual":
        return await slides_to_pptx_visual(slides)
    return await slides_to_pptx_editable(slides)


# ============================== Manifest helper ==============================


def load_manifest() -> dict[str, Any]:
    """Lee el manifest.json con la lista de templates disponibles.

    Útil para que el LLM sepa qué templates puede invocar.
    """
    manifest_path = SLIDES_DIR / "manifest.json"
    if not manifest_path.exists():
        return {"templates": []}
    with open(manifest_path, encoding="utf-8") as f:
        return json.load(f)


# ============================== High-level API ==============================


async def generate_document(
    slides: list[dict[str, Any]],
    format: Literal["pdf", "pptx"],
    pptx_mode: Literal["editable", "visual"] = "editable",
) -> tuple[bytes, str]:
    """Renderiza la lista de slides en el formato pedido.

    Args:
        slides: lista de {template, data}
        format: 'pdf' o 'pptx'
        pptx_mode: solo aplica si format='pptx'. 'editable' usa LibreOffice
                   (texto editable, diseño ~80%). 'visual' usa imágenes
                   (no editable, diseño 100%).

    Returns:
        (bytes_del_archivo, content_type)
    """
    if format == "pdf":
        return await slides_to_pdf(slides), "application/pdf"
    if format == "pptx":
        return (
            await slides_to_pptx(slides, mode=pptx_mode),
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )
    raise DocumentRenderError(f"Formato no soportado: {format}")


def make_filename(format: str, base_name: str | None = None) -> str:
    """Genera un nombre de archivo único."""
    base = base_name or "reporte"
    safe = re.sub(r"[^a-zA-Z0-9_\-]+", "_", base).strip("_") or "reporte"
    return f"{safe}_{uuid.uuid4().hex[:8]}.{format}"
