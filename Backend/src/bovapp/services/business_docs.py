"""Generador de documentos de negocio (DOCX + PDF) — Fase 6.

A diferencia de los slides (que tienen templates fijos para reportes), acá el
LLM escribe el contenido completo del documento en Markdown estructurado, y
nosotros lo convertimos a DOCX editable + PDF.

Casos de uso: contratos, cotizaciones, cartas formales, avisos, recibos.

Hoja membretada (letterhead) del BusinessProfile:
  - Si es .docx → usamos el archivo como base y agregamos el contenido al final.
    Esto preserva su header/footer/styling/imágenes nativas de Word.
  - Si es .pdf → renderizamos su primera página como imagen y la usamos como
    header en el DOCX nuevo + como background del PDF generado.
  - Si no hay letterhead → header de texto simple con razón social + RUC + datos.

Datos faltantes del BusinessProfile (RUC, razón social, representante, etc.):
  El LLM debe escribir `[FALTANTE: <campo>]` en lugar del valor en el contenido.
  No filtramos ni reemplazamos esos placeholders — quedan visibles para que el
  usuario los rellene a mano antes de firmar el doc.
"""
from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, TYPE_CHECKING

if TYPE_CHECKING:
    from docx.document import Document as DocxDocument

# Las deps pesadas (python-docx, PyMuPDF, Pillow) se importan LAZY dentro de
# las funciones que las usan. Así el módulo se puede inspeccionar/testear
# parcialmente sin tener todas instaladas.

logger = logging.getLogger(__name__)


class BusinessDocError(Exception):
    """Falla al generar un documento de negocio."""


# Los letterheads viven ahora en el object storage (R2 en prod, disco local en
# dev) bajo la key `business_assets/{user_id}/...`. Ver `business_assets.py`.

# ──────────────────────── Public API ────────────────────────


@dataclass(slots=True)
class GenerationResult:
    docx_bytes: bytes | None = None
    pdf_bytes: bytes | None = None
    # Si la conversión a PDF falló (típicamente LibreOffice), guardamos el
    # mensaje de error pero NO levantamos la excepción al caller — así el
    # DOCX (que ya se generó OK) sigue disponible para descarga.
    pdf_error: str | None = None


async def generate_business_document(
    *,
    content_markdown: str,
    business_profile: Any,  # bovapp.models.BusinessProfile (instancia)
    formats: list[Literal["docx", "pdf"]],
) -> GenerationResult:
    """Genera el(los) archivo(s) pedidos a partir del contenido Markdown.

    Estrategia única: SIEMPRE generamos el DOCX primero (que es la fuente de
    verdad — la letterhead se aplica nativamente con header/footer reales).
    Si piden PDF, lo derivamos del MISMO DOCX usando LibreOffice headless,
    así ambos formatos son visualmente idénticos y respetan letterhead.

    Args:
        content_markdown: cuerpo del documento en Markdown estructurado.
        business_profile: instancia del BusinessProfile del usuario.
        formats: lista de formatos a generar.

    Returns:
        GenerationResult con los bytes de cada formato pedido.
    """
    result = GenerationResult()
    formats_set = set(formats)
    if not formats_set:
        return result

    letterhead = await _resolve_letterhead(business_profile)

    # 1) Generar DOCX (fuente de verdad)
    try:
        docx_bytes = _build_docx(content_markdown, business_profile, letterhead)
    except Exception as exc:
        logger.exception("Falla al generar DOCX")
        raise BusinessDocError(f"No se pudo generar el DOCX: {exc}") from exc

    if "docx" in formats_set:
        result.docx_bytes = docx_bytes

    # 2) Si piden PDF, generar según el tipo de letterhead:
    #    - PDF letterhead: usar Playwright HTML→PDF + overlay del PDF original
    #      con pypdf. Esto NO depende de LibreOffice/Java, evita el bug
    #      "source file could not be loaded" que vimos con DOCX que tienen
    #      imágenes rasterizadas grandes.
    #    - DOCX letterhead o sin letterhead: usar LibreOffice headless para
    #      convertir el DOCX a PDF (preserva header/footer nativos, margins).
    #
    #    Si lo que se elige falla, registramos el error pero NO abortamos —
    #    el DOCX ya está OK para descargar.
    if "pdf" in formats_set:
        try:
            if letterhead.kind == "pdf" and letterhead.letterhead_bytes is not None:
                result.pdf_bytes = await _build_pdf_playwright(
                    content_markdown, business_profile, letterhead
                )
            else:
                result.pdf_bytes = await _docx_to_pdf(docx_bytes)
        except Exception as exc:
            logger.exception("Falla al generar PDF")
            result.pdf_error = str(exc)

    return result


# ──────────────────────── Letterhead resolution ────────────────────────


@dataclass(slots=True)
class _Letterhead:
    """Información resuelta de la hoja membretada del user."""

    kind: Literal["docx", "pdf", "none"]
    # Bytes originales del archivo letterhead (PDF o DOCX). En lugar de un Path
    # local porque ahora vive en el object storage (R2 en prod). Para los
    # subprocesos que necesitan un archivo en disco (LibreOffice, Playwright
    # overlay con pypdf trabajando en memoria), los volcamos a un tmp puntual.
    letterhead_bytes: bytes | None = None
    # Si kind == "pdf", recortamos la primera página rasterizada en:
    #   - header_png: parte superior (banner típico de logo + datos empresa)
    #   - footer_png: parte inferior (datos de contacto / pie)
    # Cada uno se inserta como `section.header` / `section.footer` real de Word,
    # así aparece en TODAS las páginas y el contenido respeta los margins.
    header_png: bytes | None = None
    footer_png: bytes | None = None
    # Dimensiones físicas (cm) calculadas a partir de las proporciones de la
    # página PDF original — para que las imágenes se inserten a su tamaño real.
    page_width_cm: float = 21.0  # A4 default
    header_height_cm: float = 3.5
    footer_height_cm: float = 2.5


async def _resolve_letterhead(bp: Any) -> _Letterhead:
    """Lee el letterhead del usuario desde el object storage y arma la
    estructura `_Letterhead` con bytes + (si es PDF) recortes rasterizados."""
    letterhead_path = getattr(bp, "letterhead_path", None) if bp else None
    letterhead_mime = getattr(bp, "letterhead_mime", None) if bp else None
    if not letterhead_path:
        return _Letterhead(kind="none")

    from bovapp.services.business_assets import read_business_asset

    try:
        data = await read_business_asset(letterhead_path)
    except FileNotFoundError:
        logger.warning(
            "BusinessProfile.letterhead_path=%s no existe en el storage. "
            "Generando sin membretado.",
            letterhead_path,
        )
        return _Letterhead(kind="none")
    except Exception as exc:  # noqa: BLE001
        logger.warning("No se pudo leer letterhead %s: %s", letterhead_path, exc)
        return _Letterhead(kind="none")

    ext = Path(letterhead_path).suffix.lower()
    if letterhead_mime == "application/pdf" or ext == ".pdf":
        return _rasterize_pdf_letterhead(data)

    if ext == ".docx":
        return _Letterhead(kind="docx", letterhead_bytes=data)

    logger.warning("letterhead_mime desconocido: %s", letterhead_mime)
    return _Letterhead(kind="none")


def _rasterize_pdf_letterhead(letterhead_bytes: bytes) -> _Letterhead:
    """Toma la primera página del PDF letterhead y la recorta en dos imágenes:
    header (parte superior) y footer (parte inferior). Las zonas centrales
    quedan fuera — es donde irá nuestro contenido.

    Heurística de recorte (ajustable):
      - Header = primer 17% vertical de la página (~5cm en A4 de 29.7cm)
      - Footer = último 10% vertical (~3cm en A4)
    Estos valores cubren la mayoría de hojas membretadas estándar (banner
    superior con logo + footer con contacto). Si el letterhead tiene un layout
    distinto, después podemos hacer detección automática del bounding box del
    contenido visible.
    """
    try:
        import fitz  # PyMuPDF (lazy)
        from PIL import Image

        doc = fitz.open(stream=letterhead_bytes, filetype="pdf")
        page = doc.load_page(0)
        # Renderizamos a 200 DPI para nitidez. A4 a 200 DPI ≈ 1654×2339 px.
        zoom = 200 / 72  # 72 DPI default → 200 DPI
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
        png_bytes = pix.tobytes("png")
        page_w_pt, page_h_pt = float(page.rect.width), float(page.rect.height)
        doc.close()

        # Calcular dimensiones físicas en cm (1 pt = 1/72 inch = 0.03528 cm)
        page_w_cm = (page_w_pt / 72.0) * 2.54
        page_h_cm = (page_h_pt / 72.0) * 2.54

        # Recortar header (17% superior) y footer (10% inferior)
        HEADER_FRAC = 0.17
        FOOTER_FRAC = 0.10
        img = Image.open(io.BytesIO(png_bytes))
        w, h = img.size
        header_h = int(h * HEADER_FRAC)
        footer_h = int(h * FOOTER_FRAC)
        header_img = img.crop((0, 0, w, header_h))
        footer_img = img.crop((0, h - footer_h, w, h))

        header_buf = io.BytesIO()
        header_img.save(header_buf, format="PNG", optimize=True)
        footer_buf = io.BytesIO()
        footer_img.save(footer_buf, format="PNG", optimize=True)

        return _Letterhead(
            kind="pdf",
            letterhead_bytes=letterhead_bytes,
            header_png=header_buf.getvalue(),
            footer_png=footer_buf.getvalue(),
            page_width_cm=page_w_cm,
            header_height_cm=page_h_cm * HEADER_FRAC,
            footer_height_cm=page_h_cm * FOOTER_FRAC,
        )
    except Exception as exc:
        logger.warning("No se pudo rasterizar letterhead PDF: %s", exc)
        return _Letterhead(kind="none")


# ──────────────────────── DOCX builder ────────────────────────


def _build_docx(md: str, bp: Any, letterhead: _Letterhead) -> bytes:
    """Construye el DOCX final con el contenido + membretado si hay.

    Estrategia diferenciada por tipo de letterhead:

    - **letterhead.docx**: NO usamos python-docx (corrompe letterheads complejos:
      pierde media files no estándar como HD Photo .wdp, rompe anchors de shapes
      flotantes, reescribe relationships de forma que LibreOffice rechaza). En
      su lugar, copiamos el ZIP del letterhead **bit a bit** y solo modificamos
      `word/document.xml` insertando nuestros párrafos antes del sectPr final.
      Esto preserva al 100% el header/footer/drawings originales.

    - **letterhead.pdf**: usamos python-docx normal (Document() limpio + insertar
      imágenes recortadas en header/footer reales de Word). Esto sí lo maneja
      bien python-docx porque no hay XML legacy del letterhead que preservar.

    - **sin letterhead**: Document() limpio + header de texto.
    """
    if letterhead.kind == "docx" and letterhead.letterhead_bytes is not None:
        return _build_docx_from_letterhead_xml(letterhead.letterhead_bytes, md)

    from docx import Document
    from docx.shared import Cm

    if letterhead.kind == "pdf" and letterhead.header_png and letterhead.footer_png:
        doc = Document()
        _apply_pdf_letterhead(doc, letterhead)
    else:
        doc = Document()
        for section in doc.sections:
            section.top_margin = Cm(2.5)
            section.bottom_margin = Cm(2.5)
            section.left_margin = Cm(2.5)
            section.right_margin = Cm(2.5)
        _insert_text_header(doc, bp)

    # Convertir markdown → bloques estructurales → docx
    _append_markdown_content(doc, md)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ────────────────────── XML-direct: letterhead.docx ──────────────────────
#
# Para letterhead DOCX usamos manipulación directa del ZIP/XML en lugar de
# python-docx. Razón: python-docx al cargar y guardar:
#   - Pierde media files no estándar (ej. HD Photo .wdp del letterhead de
#     turismo bova → LibreOffice rechaza el archivo resultante)
#   - Reescribe relationships con orden distinto al original → puede romper
#     referencias internas
#   - No siempre preserva los anchors de shapes flotantes (drawings) → se
#     mueven a posiciones incorrectas (header/footer se ven "pegados a la
#     derecha" como reportó el usuario)
#
# La estrategia copia el ZIP bit a bit y solo toca word/document.xml para
# insertar nuestros párrafos. Cero riesgo de corromper el letterhead.


# Namespaces de Word XML (los más comunes en .docx)
_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_NSMAP = {"w": _W_NS}


def _build_docx_from_letterhead_xml(letterhead_bytes: bytes, md: str) -> bytes:
    """Genera el DOCX preservando EXACTAMENTE el letterhead original.

    Pasos:
      1. Leer el .docx letterhead como ZIP.
      2. Parsear `word/document.xml` con lxml.
      3. Construir nuestros párrafos en XML a partir del markdown.
      4. Insertarlos en el `<w:body>` ANTES del `<w:sectPr>` final
         (que contiene los margins/orientación/refs a header/footer).
      5. Reescribir el ZIP, reemplazando solo `word/document.xml`. Todos los
         demás archivos (media, header.xml, footer.xml, rels, etc.) se
         copian byte a byte sin tocar.
    """
    import zipfile

    from lxml import etree

    src_bytes = letterhead_bytes

    with zipfile.ZipFile(io.BytesIO(src_bytes), "r") as src_zip:
        # 1) Parsear document.xml
        doc_xml_bytes = src_zip.read("word/document.xml")
        tree = etree.fromstring(doc_xml_bytes)
        body = tree.find(f"{{{_W_NS}}}body")
        if body is None:
            raise BusinessDocError(
                "El letterhead DOCX no tiene <w:body> — archivo inválido"
            )

        # 2) Localizar el sectPr (puede estar como hijo directo del body o
        #    embebido en el último párrafo como w:pPr/w:sectPr)
        insert_before = _find_sectpr_insertion_point(body)

        # 3) Generar nuestros párrafos como XML
        new_elements = _markdown_to_docx_xml(md)

        # 4) Insertar antes del punto de inserción
        if insert_before is not None:
            for elem in new_elements:
                insert_before.addprevious(elem)
        else:
            for elem in new_elements:
                body.append(elem)

        new_doc_xml = etree.tostring(
            tree, xml_declaration=True, encoding="UTF-8", standalone=True
        )

        # 5) Reescribir el ZIP. Copiamos TODO bit-a-bit excepto document.xml.
        out_buf = io.BytesIO()
        with zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as out_zip:
            for item in src_zip.infolist():
                if item.filename == "word/document.xml":
                    # Reemplazar con la versión modificada
                    out_zip.writestr(item, new_doc_xml)
                else:
                    # Copiar tal cual — preserva media, headers, footers,
                    # rels, drawings, todo.
                    out_zip.writestr(item, src_zip.read(item.filename))

    return out_buf.getvalue()


def _find_sectpr_insertion_point(body):
    """Devuelve el elemento ANTES del cual hay que insertar nuestros párrafos.

    Hay tres casos típicos:
      (a) <w:body> ... <w:p>último párrafo de la letterhead</w:p> <w:sectPr/> </w:body>
          → insertar antes de <w:sectPr> directo del body
      (b) <w:body> ... <w:p><w:pPr><w:sectPr/></w:pPr>...</w:p> </w:body>
          → el sectPr está embebido en el último párrafo; insertar antes de
          ese párrafo
      (c) <w:body> ... </w:body>  (sin sectPr explícito, raro)
          → insertar al final del body (None)
    """
    # Caso (a): sectPr como hijo directo del body
    sect = body.find(f"{{{_W_NS}}}sectPr")
    if sect is not None:
        return sect
    # Caso (b): sectPr embebido en último párrafo
    for p in reversed(list(body.findall(f"{{{_W_NS}}}p"))):
        pPr = p.find(f"{{{_W_NS}}}pPr")
        if pPr is not None and pPr.find(f"{{{_W_NS}}}sectPr") is not None:
            return p
    # Caso (c): no hay sectPr
    return None


# Helper para construir nodos XML del namespace de Word
def _w(tag: str):
    """Construye un Element del namespace de Word (lxml.etree.Element)."""
    from lxml import etree
    return etree.Element(f"{{{_W_NS}}}{tag}")


def _w_sub(parent, tag: str, **attrs):
    """SubElement con atributos en namespace w:."""
    from lxml import etree
    elem = etree.SubElement(parent, f"{{{_W_NS}}}{tag}")
    for k, v in attrs.items():
        elem.set(f"{{{_W_NS}}}{k}", str(v))
    return elem


def _markdown_to_docx_xml(md: str) -> list:
    """Convierte el markdown a una lista de elementos XML (`<w:p>`, `<w:tbl>`)
    listos para insertar en el body.

    Soporta los mismos elementos que el parser de python-docx:
      - `# H1`, `## H2`, `### H3`
      - Párrafos con `**bold**`, `*italic*`
      - Listas con `-` o `1.`
      - Tablas con `| col | col |\n|---|---|\n| x | y |`
      - `---` separador
    """
    elements: list = []
    lines = md.replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Horizontal rule
        if _HR_RE.match(line):
            elements.append(_make_hr_paragraph())
            i += 1
            continue

        # Heading
        m_head = _HEADING_RE.match(line)
        if m_head:
            level = len(m_head.group(1))
            text = m_head.group(2)
            elements.append(_make_heading_paragraph(text, level))
            i += 1
            continue

        # Tabla
        if "|" in stripped and i + 1 < len(lines) and _TABLE_DIVIDER_RE.match(lines[i + 1]):
            table_elem, consumed = _make_table(lines, i)
            elements.append(table_elem)
            i += consumed
            continue

        # Listas
        if _BULLET_RE.match(stripped) or _NUMBERED_RE.match(stripped):
            list_paragraphs, consumed = _make_list(lines, i)
            elements.extend(list_paragraphs)
            i += consumed
            continue

        # Párrafo normal: juntar líneas consecutivas
        para_lines: list[str] = []
        while i < len(lines):
            curr = lines[i]
            curr_stripped = curr.strip()
            if not curr_stripped:
                break
            if (
                _HR_RE.match(curr)
                or _HEADING_RE.match(curr)
                or _BULLET_RE.match(curr_stripped)
                or _NUMBERED_RE.match(curr_stripped)
            ):
                break
            if (
                "|" in curr_stripped
                and i + 1 < len(lines)
                and _TABLE_DIVIDER_RE.match(lines[i + 1])
                and para_lines
            ):
                break
            para_lines.append(curr_stripped)
            i += 1
        if para_lines:
            elements.append(_make_paragraph(" ".join(para_lines)))

    return elements


def _make_paragraph(text: str, *, align: str | None = None, bold_all: bool = False, size_pt: int | None = None):
    """Construye `<w:p>` con runs (`<w:r>`) para el texto, con inline formatting
    bold/italic procesado."""
    p = _w("p")
    if align or size_pt:
        pPr = _w_sub(p, "pPr")
        if align:
            _w_sub(pPr, "jc", val=align)
    # Inline formatting → tokens (text, bold, italic)
    segments: list[tuple[str, bool, bool]] = []
    _tokenize_inline(text, bold_all, False, segments)
    for seg_text, bold, italic in segments:
        if not seg_text:
            continue
        _append_run(p, seg_text, bold=bold, italic=italic, size_pt=size_pt)
    return p


def _append_run(p, text: str, *, bold: bool = False, italic: bool = False, size_pt: int | None = None):
    """Agrega un `<w:r>` con `<w:t>` al párrafo."""
    from lxml import etree
    r = _w_sub(p, "r")
    rPr = None
    if bold or italic or size_pt:
        rPr = _w_sub(r, "rPr")
        if bold:
            _w_sub(rPr, "b")
        if italic:
            _w_sub(rPr, "i")
        if size_pt:
            # w:sz usa half-points
            _w_sub(rPr, "sz", val=str(size_pt * 2))
            _w_sub(rPr, "szCs", val=str(size_pt * 2))
    t = etree.SubElement(r, f"{{{_W_NS}}}t")
    t.text = text
    # Preservar espacios al inicio/final
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")


def _make_heading_paragraph(text: str, level: int):
    """Heading como párrafo bold con tamaño distintivo. NO usamos los estilos
    nativos de Word ("Heading 1", etc.) porque dependen de los estilos del
    documento — y la letterhead puede no tenerlos. Hacemos bold + size manual."""
    size = 16 if level == 1 else 13 if level == 2 else 11
    align = "center" if level == 1 else "left"
    return _make_paragraph(text, align=align, bold_all=True, size_pt=size)


def _make_hr_paragraph():
    """Línea horizontal como párrafo con guión Unicode."""
    return _make_paragraph("─" * 60, align="center")


def _make_list(lines: list[str], start: int) -> tuple[list, int]:
    """Genera párrafos de lista con sangría manual. Devuelve (paragraphs, consumed_lines)."""
    out: list = []
    consumed = 0
    while start + consumed < len(lines):
        s = lines[start + consumed].strip()
        m_b = _BULLET_RE.match(s)
        m_n = _NUMBERED_RE.match(s)
        if not m_b and not m_n:
            break
        item_idx = consumed + 1
        prefix = f"{item_idx}.  " if m_n else "•   "
        text = (m_b or m_n).group(1)
        # Párrafo con sangría izquierda; el bullet/número va inline (más simple
        # que usar estilos numerados de Word).
        p = _w("p")
        pPr = _w_sub(p, "pPr")
        ind = _w_sub(pPr, "ind")
        ind.set(f"{{{_W_NS}}}left", "360")  # ~0.6cm en twentieths
        # Run del prefix (bullet/número) en negrita opcionalmente
        _append_run(p, prefix)
        # Run del contenido (procesado inline)
        segments: list[tuple[str, bool, bool]] = []
        _tokenize_inline(text, False, False, segments)
        for seg_text, bold, italic in segments:
            if not seg_text:
                continue
            _append_run(p, seg_text, bold=bold, italic=italic)
        out.append(p)
        consumed += 1
    return out, consumed


def _make_table(lines: list[str], start: int) -> tuple[Any, int]:
    """Construye `<w:tbl>` con header + rows. Devuelve (tbl_elem, consumed)."""
    from lxml import etree

    header = _split_table_row(lines[start])
    rows: list[list[str]] = []
    i = start + 2  # skip header + divider
    while i < len(lines):
        s = lines[i].strip()
        if not s or "|" not in s:
            break
        rows.append(_split_table_row(lines[i]))
        i += 1

    n_cols = len(header)
    tbl = _w("tbl")
    # tblPr básico con borders
    tblPr = _w_sub(tbl, "tblPr")
    tblBorders = _w_sub(tblPr, "tblBorders")
    for border_kind in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b = etree.SubElement(tblBorders, f"{{{_W_NS}}}{border_kind}")
        b.set(f"{{{_W_NS}}}val", "single")
        b.set(f"{{{_W_NS}}}sz", "4")
        b.set(f"{{{_W_NS}}}color", "999999")
    tblW = _w_sub(tblPr, "tblW")
    tblW.set(f"{{{_W_NS}}}w", "5000")  # 100% del ancho disponible
    tblW.set(f"{{{_W_NS}}}type", "pct")

    # tblGrid
    tblGrid = _w_sub(tbl, "tblGrid")
    for _ in range(n_cols):
        _w_sub(tblGrid, "gridCol")

    # Header row (bold)
    tr_header = _w_sub(tbl, "tr")
    for cell_text in header:
        tc = _w_sub(tr_header, "tc")
        _w_sub(_w_sub(tc, "tcPr"), "tcW")
        tc.append(_make_paragraph(cell_text, bold_all=True))

    # Body rows
    for row in rows:
        tr = _w_sub(tbl, "tr")
        for col_idx in range(n_cols):
            text = row[col_idx] if col_idx < len(row) else ""
            tc = _w_sub(tr, "tc")
            _w_sub(_w_sub(tc, "tcPr"), "tcW")
            tc.append(_make_paragraph(text))

    return tbl, (i - start)


def _apply_pdf_letterhead(doc: "DocxDocument", letterhead: _Letterhead) -> None:
    """Aplica un letterhead PDF al documento como header/footer reales de Word.

    El letterhead PDF se rasterizó en dos imágenes (header_png, footer_png).
    Las metemos en `section.header` y `section.footer`, ajustando margins +
    indent negativo del párrafo para que la imagen pueda extenderse de borde
    a borde del papel (sin respetar los left/right margins del body), tal
    como hace una plantilla de Word profesional con banner edge-to-edge.

    Sin el indent negativo, la imagen quedaba "pegada a la derecha" porque su
    ancho (21cm) superaba el ancho útil del header (16cm = 21 - 2.5 - 2.5).
    """
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm

    section = doc.sections[0]
    page_w_cm = letterhead.page_width_cm or 21.0
    # Margins del BODY (donde va el contenido): respetamos 2.5cm a los lados
    # para que el texto tenga su zona normal, y arriba/abajo dejamos espacio
    # para header/footer + colchón de respiro.
    body_left_cm = 2.5
    body_right_cm = 2.5
    section.top_margin = Cm(letterhead.header_height_cm + 0.8)
    section.bottom_margin = Cm(letterhead.footer_height_cm + 0.8)
    section.left_margin = Cm(body_left_cm)
    section.right_margin = Cm(body_right_cm)
    # Header/footer distance: distancia desde el borde del papel hasta el borde
    # de la imagen. Pequeño para que la imagen toque el borde superior.
    section.header_distance = Cm(0.3)
    section.footer_distance = Cm(0.3)

    # El ancho útil para la imagen, edge-to-edge, es page_width_cm. Pero el
    # header del Word por default respeta los left/right margins del body.
    # Truco: usar indent negativo en el párrafo del header (= -body_left_cm)
    # para "sacar" la imagen fuera del area del body y que se extienda full-width.
    edge_to_edge_indent_cm = -body_left_cm

    if letterhead.header_png:
        _insert_header_footer_image(
            section.header,
            letterhead.header_png,
            width_cm=page_w_cm,
            left_indent_cm=edge_to_edge_indent_cm,
            align="center",
        )

    if letterhead.footer_png:
        _insert_header_footer_image(
            section.footer,
            letterhead.footer_png,
            width_cm=page_w_cm,
            left_indent_cm=edge_to_edge_indent_cm,
            align="center",
        )


def _insert_header_footer_image(
    container,  # _Header o _Footer de python-docx
    png_bytes: bytes,
    *,
    width_cm: float,
    left_indent_cm: float,
    align: str = "center",
) -> None:
    """Mete una imagen en el header/footer con indent negativo para que pueda
    extenderse fuera del area normal del body (edge-to-edge banner).

    `left_indent_cm` se acepta NEGATIVO — eso hace que el paragraph empiece a
    la izquierda de donde lo haría normalmente (afuera del left_margin del body).
    """
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm

    para = container.paragraphs[0]
    # Limpiar runs viejos si los hay
    for run in list(para.runs):
        run._element.getparent().remove(run._element)

    # Alignment + indent negativo (el indent va a paragraph_format.left_indent)
    para.alignment = WD_ALIGN_PARAGRAPH.CENTER if align == "center" else WD_ALIGN_PARAGRAPH.LEFT
    para.paragraph_format.left_indent = Cm(left_indent_cm)
    # En Word, el right indent también ayuda a que la imagen no se restrinja
    # por la derecha
    para.paragraph_format.right_indent = Cm(left_indent_cm)

    # Insertar imagen
    run = para.add_run()
    try:
        run.add_picture(io.BytesIO(png_bytes), width=Cm(width_cm))
    except Exception as exc:
        logger.warning("No se pudo insertar imagen del header/footer: %s", exc)


def _insert_text_header(doc: "DocxDocument", bp: Any) -> None:
    """Header de texto cuando no hay letterhead. Razón social + RUC + dirección."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor

    if bp is None:
        return
    razon = getattr(bp, "razon_social", None) or "[FALTANTE: razón social]"
    ruc = getattr(bp, "ruc", None) or "[FALTANTE: RUC]"
    direccion = getattr(bp, "direccion", None)
    ciudad = getattr(bp, "ciudad", None)
    telefono = getattr(bp, "telefono", None)
    email = getattr(bp, "email", None)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(razon)
    run.bold = True
    run.font.size = Pt(13)

    line2_parts = [f"RUC: {ruc}"]
    if direccion:
        line2_parts.append(direccion)
    if ciudad:
        line2_parts.append(ciudad)
    p2 = doc.add_paragraph(" · ".join(line2_parts))
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.runs[0].font.size = Pt(9)

    contact = []
    if telefono:
        contact.append(f"Tel. {telefono}")
    if email:
        contact.append(email)
    if contact:
        p3 = doc.add_paragraph(" · ".join(contact))
        p3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p3.runs[0].font.size = Pt(9)

    # Línea horizontal separadora (con un párrafo de guiones)
    sep = doc.add_paragraph("─" * 60)
    sep.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sep.runs[0].font.color.rgb = RGBColor(0xCC, 0xCC, 0xCC)




# ──────────────────────── Markdown → DOCX ────────────────────────
#
# Soportamos un subset de Markdown común:
#   # H1 / ## H2 / ### H3
#   párrafos normales (líneas no vacías agrupadas)
#   **bold**, *italic* (también _italic_, __bold__)
#   listas con `- `, `* ` (sin nested)
#   listas numeradas con `1. `
#   tablas: | a | b |\n|---|---|\n| x | y |
#   ---  (horizontal rule)


_HR_RE = re.compile(r"^\s*[-*_]{3,}\s*$")
_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
_BULLET_RE = re.compile(r"^[-*]\s+(.+)$")
_NUMBERED_RE = re.compile(r"^\d+\.\s+(.+)$")
_TABLE_DIVIDER_RE = re.compile(r"^\s*\|?\s*(:?-+:?\s*\|)+\s*:?-+:?\s*\|?\s*$")


def _append_markdown_content(doc: "DocxDocument", md: str) -> None:
    """Parsea Markdown línea por línea y agrega los elementos al docx."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt, RGBColor

    lines = md.replace("\r\n", "\n").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Línea vacía → separador
        if not stripped:
            i += 1
            continue

        # Horizontal rule
        if _HR_RE.match(line):
            p = doc.add_paragraph("─" * 60)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.runs[0].font.color.rgb = RGBColor(0xCC, 0xCC, 0xCC)
            i += 1
            continue

        # Heading
        m_head = _HEADING_RE.match(line)
        if m_head:
            level = len(m_head.group(1))
            text = m_head.group(2)
            p = doc.add_paragraph()
            run = p.add_run(text)
            run.bold = True
            run.font.size = Pt(16 if level == 1 else 13 if level == 2 else 11)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if level == 1 else WD_ALIGN_PARAGRAPH.LEFT
            i += 1
            continue

        # Tabla: si línea actual tiene `|` y la siguiente es divider
        if "|" in stripped and i + 1 < len(lines) and _TABLE_DIVIDER_RE.match(lines[i + 1]):
            consumed = _parse_table(doc, lines, i)
            i += consumed
            continue

        # Lista con bullets
        if _BULLET_RE.match(stripped) or _NUMBERED_RE.match(stripped):
            consumed = _parse_list(doc, lines, i)
            i += consumed
            continue

        # Párrafo: junta líneas consecutivas no vacías que no sean los patrones de arriba
        para_lines: list[str] = []
        while i < len(lines):
            curr = lines[i]
            curr_stripped = curr.strip()
            if not curr_stripped:
                break
            if (
                _HR_RE.match(curr)
                or _HEADING_RE.match(curr)
                or _BULLET_RE.match(curr_stripped)
                or _NUMBERED_RE.match(curr_stripped)
            ):
                break
            # Si la SIG línea es un divider de tabla, ya cortamos
            if (
                "|" in curr_stripped
                and i + 1 < len(lines)
                and _TABLE_DIVIDER_RE.match(lines[i + 1])
                and para_lines  # ya tenemos contenido → no metas la fila de tabla acá
            ):
                break
            para_lines.append(curr_stripped)
            i += 1
        if para_lines:
            _add_paragraph_with_inline(doc, " ".join(para_lines))


def _parse_list(doc: "DocxDocument", lines: list[str], start: int) -> int:
    """Parsea un bloque de lista. Devuelve cuántas líneas consumió."""
    from docx.shared import Cm

    consumed = 0
    while start + consumed < len(lines):
        s = lines[start + consumed].strip()
        m_b = _BULLET_RE.match(s)
        m_n = _NUMBERED_RE.match(s)
        if not m_b and not m_n:
            break
        text = (m_b or m_n).group(1)
        style = "List Number" if m_n else "List Bullet"
        try:
            p = doc.add_paragraph(style=style)
        except KeyError:
            # Si el estilo no está disponible, usamos uno básico con sangría
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6)
        _fill_paragraph_inline(p, text)
        consumed += 1
    return consumed


def _parse_table(doc: "DocxDocument", lines: list[str], start: int) -> int:
    """Parsea una tabla markdown. Devuelve cuántas líneas consumió."""
    header = _split_table_row(lines[start])
    # lines[start+1] es divider; skip
    rows: list[list[str]] = []
    i = start + 2
    while i < len(lines):
        s = lines[i].strip()
        if not s or "|" not in s:
            break
        rows.append(_split_table_row(lines[i]))
        i += 1

    if not header:
        return 1  # nada útil, skip una línea

    table = doc.add_table(rows=1 + len(rows), cols=len(header))
    table.style = "Light Grid Accent 1" if "Light Grid Accent 1" in [s.name for s in doc.styles] else "Table Grid"
    # Header
    for col_idx, cell_text in enumerate(header):
        cell = table.rows[0].cells[col_idx]
        cell.text = ""
        p = cell.paragraphs[0]
        run = p.add_run(cell_text)
        run.bold = True
    # Body
    for row_idx, row in enumerate(rows, start=1):
        for col_idx in range(len(header)):
            text = row[col_idx] if col_idx < len(row) else ""
            cell = table.rows[row_idx].cells[col_idx]
            cell.text = ""
            _fill_paragraph_inline(cell.paragraphs[0], text)
    return (i - start)


def _split_table_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


# Inline formatting: **bold**, __bold__, *italic*, _italic_
_BOLD_RE = re.compile(r"(\*\*|__)(.+?)\1")
_ITALIC_RE = re.compile(r"(?<![*_])([*_])(?!\s)(.+?)(?<!\s)\1(?![*_])")


def _add_paragraph_with_inline(doc: "DocxDocument", text: str) -> None:
    p = doc.add_paragraph()
    _fill_paragraph_inline(p, text)


def _fill_paragraph_inline(p, text: str) -> None:
    """Llena un párrafo procesando inline formatting (bold/italic).

    Implementación simple: tokenizamos el texto en runs según los marcadores
    de bold (`**X**` / `__X__`) y de italic (`*X*` / `_X_`). No soporta
    nested formatting (bold dentro de italic) — para nuestro caso de uso
    legal/comercial es suficiente.
    """
    # Reemplazo iterativo: encuentro marcadores y armo segmentos con flags.
    segments: list[tuple[str, bool, bool]] = []  # (text, bold, italic)
    _tokenize_inline(text, False, False, segments)
    for seg_text, bold, italic in segments:
        if not seg_text:
            continue
        run = p.add_run(seg_text)
        if bold:
            run.bold = True
        if italic:
            run.italic = True


def _tokenize_inline(
    text: str, parent_bold: bool, parent_italic: bool, out: list[tuple[str, bool, bool]]
) -> None:
    """Recursivo: busca marcadores y emite segmentos con sus flags."""
    if not text:
        return
    # Bold tiene prioridad sobre italic (porque `**` debe matchear antes que `*`)
    m_bold = _BOLD_RE.search(text)
    m_italic = _ITALIC_RE.search(text)

    # Elegir el match que aparece PRIMERO en la cadena
    chosen = None
    chosen_type = None
    if m_bold and m_italic:
        if m_bold.start() <= m_italic.start():
            chosen, chosen_type = m_bold, "bold"
        else:
            chosen, chosen_type = m_italic, "italic"
    elif m_bold:
        chosen, chosen_type = m_bold, "bold"
    elif m_italic:
        chosen, chosen_type = m_italic, "italic"

    if chosen is None:
        out.append((text, parent_bold, parent_italic))
        return

    # Texto antes del match
    before = text[: chosen.start()]
    if before:
        out.append((before, parent_bold, parent_italic))
    inner = chosen.group(2)
    if chosen_type == "bold":
        _tokenize_inline(inner, True, parent_italic, out)
    else:
        _tokenize_inline(inner, parent_bold, True, out)
    after = text[chosen.end():]
    if after:
        _tokenize_inline(after, parent_bold, parent_italic, out)


# ──────────────────────── PDF con letterhead PDF (Playwright + overlay) ────────────────────────
#
# Cuando la letterhead es PDF, hacemos:
#   1) Markdown → HTML con estilos doc-formales (Helvetica, márgenes pensados
#      para letterheads de banner+footer)
#   2) Playwright headless Chromium → PDF "limpio"
#   3) pypdf merge_page: superponemos cada página del contenido SOBRE la
#      primera página del letterhead PDF. El resultado: cada página del doc
#      final tiene la letterhead como background + el contenido encima.
#
# Esto NO depende de LibreOffice/Java — usa solo Chromium y pypdf que ya
# tenemos. Es el approach probado que funcionaba antes del refactor.


async def _build_pdf_playwright(md: str, bp: Any, letterhead: _Letterhead) -> bytes:
    """Genera PDF con letterhead PDF aplicada como background."""
    from playwright.async_api import async_playwright

    html = _markdown_to_html_document(md, bp, letterhead)

    # Margins ajustados según el alto del header/footer del letterhead.
    # `letterhead.header_height_cm` y `footer_height_cm` se calcularon al
    # rasterizar el PDF; agregamos +0.5cm de respiro.
    top_cm = (letterhead.header_height_cm or 5.0) + 0.5
    bottom_cm = (letterhead.footer_height_cm or 3.0) + 0.5

    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--no-sandbox"])
        try:
            page = await browser.new_page()
            await page.set_content(html, wait_until="networkidle")
            pdf_bytes = await page.pdf(
                format="A4",
                print_background=True,
                margin={
                    "top": f"{top_cm}cm",
                    "bottom": f"{bottom_cm}cm",
                    "left": "2cm",
                    "right": "2cm",
                },
            )
        finally:
            await browser.close()

    # Overlay del letterhead PDF como background
    if letterhead.letterhead_bytes is not None:
        try:
            pdf_bytes = _overlay_letterhead_pdf(pdf_bytes, letterhead.letterhead_bytes)
        except Exception as exc:
            logger.warning("Overlay letterhead PDF falló (pdf sin background): %s", exc)
    return pdf_bytes


def _markdown_to_html_document(md: str, bp: Any, letterhead: _Letterhead) -> str:
    """Markdown → HTML con estilos formales. Si no hay letterhead, agrega
    header de texto con datos de la empresa."""
    # Convert markdown to HTML
    try:
        import markdown as md_lib
        body_html = md_lib.markdown(md, extensions=["tables", "fenced_code"])
    except ImportError:
        # Fallback: simple replacement (markdown is optional)
        body_html = _simple_md_to_html(md)

    # Header HTML solo si no hay letterhead (el letterhead PDF se overlay-ea aparte)
    header_html = ""
    if letterhead.kind == "none" and bp is not None:
        razon = getattr(bp, "razon_social", None) or "[FALTANTE: razón social]"
        ruc = getattr(bp, "ruc", None) or "[FALTANTE: RUC]"
        direccion = getattr(bp, "direccion", "") or ""
        ciudad = getattr(bp, "ciudad", "") or ""
        line2 = " · ".join(filter(None, [f"RUC: {ruc}", direccion, ciudad]))
        header_html = (
            f'<div class="header">'
            f'<div class="razon">{_html_escape(razon)}</div>'
            f'<div class="meta">{_html_escape(line2)}</div>'
            f"<hr/></div>"
        )

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<style>
  /* IMPORTANTE: NO setear `@page margin` aquí — Playwright pasa los margins
     via page.pdf(margin={{...}}) que ya están calculados para esquivar el
     header/footer del letterhead. Si seteamos `@page margin: 0` acá, ese
     CSS pisa los margins de Playwright y el contenido se renderea
     edge-to-edge encima del letterhead (bug visible en las capturas). */
  @page {{ size: A4; }}
  html, body {{
    margin: 0; padding: 0;
    font-family: 'Helvetica Neue', Arial, sans-serif;
    color: #1a1a1a;
    line-height: 1.55;
    font-size: 11pt;
  }}
  .header {{ text-align: center; margin-bottom: 24px; }}
  .header .razon {{ font-weight: 700; font-size: 13pt; }}
  .header .meta {{ font-size: 9pt; color: #555; margin-top: 4px; }}
  .header hr {{ border: none; border-top: 1px solid #ccc; margin-top: 10px; }}
  h1 {{ font-size: 16pt; text-align: center; margin: 12px 0 18px; }}
  h2 {{ font-size: 13pt; margin: 18px 0 8px; }}
  h3 {{ font-size: 11pt; margin: 12px 0 6px; }}
  p {{ margin: 6px 0; text-align: justify; }}
  ul, ol {{ margin: 6px 0 6px 20px; }}
  li {{ margin: 3px 0; }}
  table {{ border-collapse: collapse; width: 100%; margin: 12px 0; }}
  th, td {{ border: 1px solid #ccc; padding: 6px 10px; text-align: left; }}
  th {{ background: #f5f5f5; }}
  strong {{ font-weight: 700; }}
  em {{ font-style: italic; }}
  hr {{ border: none; border-top: 1px solid #ddd; margin: 16px 0; }}
</style>
</head>
<body>
{header_html}
{body_html}
</body>
</html>
"""


def _simple_md_to_html(md: str) -> str:
    """Fallback Markdown→HTML sin librería externa. Soporta headings, bold,
    italic, párrafos y listas básicas."""
    html_lines: list[str] = []
    lines = md.replace("\r\n", "\n").split("\n")
    in_list = False
    para_buf: list[str] = []

    def flush_para():
        nonlocal para_buf
        if para_buf:
            text = " ".join(para_buf)
            text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
            text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
            html_lines.append(f"<p>{text}</p>")
            para_buf = []

    for line in lines:
        s = line.strip()
        if not s:
            flush_para()
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            continue
        if s.startswith("### "):
            flush_para()
            html_lines.append(f"<h3>{_html_escape(s[4:])}</h3>")
        elif s.startswith("## "):
            flush_para()
            html_lines.append(f"<h2>{_html_escape(s[3:])}</h2>")
        elif s.startswith("# "):
            flush_para()
            html_lines.append(f"<h1>{_html_escape(s[2:])}</h1>")
        elif s.startswith("- ") or s.startswith("* "):
            flush_para()
            if not in_list:
                html_lines.append("<ul>")
                in_list = True
            item = s[2:]
            item = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", item)
            html_lines.append(f"<li>{item}</li>")
        elif _HR_RE.match(s):
            flush_para()
            html_lines.append("<hr/>")
        else:
            if in_list:
                html_lines.append("</ul>")
                in_list = False
            para_buf.append(s)
    flush_para()
    if in_list:
        html_lines.append("</ul>")
    return "\n".join(html_lines)


def _html_escape(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _overlay_letterhead_pdf(content_pdf: bytes, letterhead_bytes: bytes) -> bytes:
    """Pone el letterhead PDF como BACKGROUND de TODAS las páginas del contenido.

    Usa la primera página del letterhead como fondo de cada página del doc.
    Si el letterhead tiene varias páginas (poco común), solo se usa la primera.

    Implementación: releemos el PDF letterhead desde sus bytes en cada
    iteración para tener una página totalmente independiente. Antes usaba
    `deepcopy` pero ese approach comparte algunos recursos internos de pypdf
    (XObjects, imágenes embebidas) entre las páginas clonadas, y como
    resultado el banner solo se rendea en la PRIMERA página del PDF final.
    Re-leyendo desde bytes garantizamos páginas 100% independientes.
    """
    from pypdf import PdfReader, PdfWriter

    # Sanity check: que el letterhead tenga al menos 1 página
    if not PdfReader(io.BytesIO(letterhead_bytes)).pages:
        return content_pdf

    content_reader = PdfReader(io.BytesIO(content_pdf))
    writer = PdfWriter()
    for content_page in content_reader.pages:
        # Lectura fresca del letterhead en cada iteración. Esto crea una
        # PageObject totalmente nueva cuyos recursos (imágenes, fuentes)
        # son independientes de los demás backgrounds. Cuesta un poco más
        # de RAM (~200KB extra por página) pero garantiza correctness.
        fresh_lh = PdfReader(io.BytesIO(letterhead_bytes))
        bg_page = fresh_lh.pages[0]
        # merge_page: el contenido VA ENCIMA del bg
        bg_page.merge_page(content_page)
        writer.add_page(bg_page)

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


# ──────────────────────── DOCX → PDF (LibreOffice) ────────────────────────


async def _docx_to_pdf(docx_bytes: bytes) -> bytes:
    """Convierte DOCX a PDF usando LibreOffice headless (ya instalado en el
    container — ver Dockerfile).

    Esta es la fuente DE VERDAD del PDF: como el DOCX ya tiene la letterhead
    aplicada (header/footer reales), LibreOffice respeta toda esa estructura
    al convertir, garantizando que DOCX y PDF se vean idénticos.

    Por qué no Playwright: Playwright rendea HTML desde cero, sin saber del
    DOCX ni de su letterhead. Antes producía PDFs sin membretado para el caso
    letterhead=DOCX y se superponía con el header en el caso letterhead=PDF.
    """
    import asyncio

    return await asyncio.get_event_loop().run_in_executor(
        None, _run_libreoffice_conversion, docx_bytes
    )


def _run_libreoffice_conversion(docx_bytes: bytes) -> bytes:
    """Bloqueante: invoca `soffice --headless --convert-to pdf` en un tmpdir.

    Lo corremos en threadpool desde `_docx_to_pdf` para no bloquear el event
    loop del backend (la conversión típica toma 1-3 segundos).
    """
    import subprocess
    import tempfile
    import zipfile

    # Validar que sea un ZIP válido (sanity check antes de pasar a LibreOffice)
    try:
        with zipfile.ZipFile(io.BytesIO(docx_bytes)) as z:
            zip_files = z.namelist()
        logger.info(
            "DOCX → PDF: archivo válido como ZIP, %d files, %d bytes",
            len(zip_files), len(docx_bytes),
        )
    except zipfile.BadZipFile as exc:
        # Guardar para debug
        debug_path = Path("/tmp/bovapp_failed_docx.bin")
        debug_path.write_bytes(docx_bytes)
        raise BusinessDocError(
            f"El DOCX generado NO es un ZIP válido ({exc}). "
            f"Guardé el blob en {debug_path} para diagnóstico. "
            f"Size: {len(docx_bytes)} bytes."
        ) from exc

    with tempfile.TemporaryDirectory(prefix="bovapp_docx2pdf_") as tmp:
        tmp_path = Path(tmp)
        docx_path = tmp_path / "input.docx"
        docx_path.write_bytes(docx_bytes)

        # LibreOffice headless puede tener problemas con su user profile cuando
        # corre varias veces concurrentemente. Le damos un profile dedicado
        # dentro del tempdir para evitar conflictos.
        user_profile = tmp_path / "lo_profile"
        user_profile.mkdir()

        try:
            proc = subprocess.run(
                [
                    "soffice",
                    "--headless",
                    f"-env:UserInstallation=file://{user_profile}",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    str(tmp_path),
                    str(docx_path),
                ],
                capture_output=True,
                text=True,
                timeout=120,
            )
        except FileNotFoundError as exc:
            raise BusinessDocError(
                "LibreOffice (soffice) no está disponible en el sistema. "
                "Asegúrate de que el container tenga `libreoffice-impress libreoffice-core`."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise BusinessDocError(
                "LibreOffice tardó más de 2 minutos convirtiendo el DOCX. "
                "Prueba con un documento más corto o reporta el problema."
            ) from exc

        pdf_path = tmp_path / "input.pdf"
        if proc.returncode != 0 or not pdf_path.exists():
            # Guardar el DOCX problemático en un path persistente para que el
            # usuario pueda inspeccionarlo (no /tmp del tempdir, que se borra)
            debug_path = Path("/tmp/bovapp_failed_docx.docx")
            debug_path.write_bytes(docx_bytes)
            logger.error(
                "DOCX → PDF falló. Guardé el DOCX en %s para inspección. "
                "Files in zip: %d. LibreOffice stdout=%r stderr=%r",
                debug_path, len(zip_files), proc.stdout[:300], proc.stderr[:300],
            )
            raise BusinessDocError(
                f"LibreOffice no pudo convertir el DOCX (code {proc.returncode}). "
                f"Guardé el archivo en {debug_path}. "
                f"Stderr: {proc.stderr[:300] or '(vacío)'} | "
                f"Stdout: {proc.stdout[:200] or '(vacío)'}"
            )
        return pdf_path.read_bytes()


# ──────────────────────── Filename helper ────────────────────────


def make_business_doc_filename(format: str, base_name: str | None = None) -> str:
    import uuid

    base = base_name or "documento"
    safe = re.sub(r"[^a-zA-Z0-9_\-]+", "_", base).strip("_") or "documento"
    return f"{safe}_{uuid.uuid4().hex[:8]}.{format}"
