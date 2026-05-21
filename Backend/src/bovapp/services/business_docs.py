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
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, TYPE_CHECKING

if TYPE_CHECKING:
    from docx.document import Document as DocxDocument

# Las deps pesadas (python-docx, PyMuPDF, playwright, markdown, pypdf) se
# importan LAZY dentro de las funciones que las usan. Así el módulo se puede
# inspeccionar y testear parcialmente sin tener todas instaladas.

logger = logging.getLogger(__name__)


class BusinessDocError(Exception):
    """Falla al generar un documento de negocio."""


# Path donde el endpoint /api/business/profile/letterhead guarda los archivos.
# El mismo que usa business.py — ver ASSETS_BASE allí.
ASSETS_BASE = Path("/app/data/business_assets")

# ──────────────────────── Public API ────────────────────────


@dataclass(slots=True)
class GenerationResult:
    docx_bytes: bytes | None = None
    pdf_bytes: bytes | None = None


async def generate_business_document(
    *,
    content_markdown: str,
    business_profile: Any,  # bovapp.models.BusinessProfile (instancia)
    formats: list[Literal["docx", "pdf"]],
) -> GenerationResult:
    """Genera el(los) archivo(s) pedidos a partir del contenido Markdown.

    Args:
        content_markdown: cuerpo del documento en Markdown estructurado (con
            `# Título`, `## Sección`, `**bold**`, listas, tablas, párrafos).
        business_profile: instancia del BusinessProfile del usuario. Puede
            tener letterhead_path + letterhead_mime configurados.
        formats: lista de formatos a generar. Ambos por default.

    Returns:
        GenerationResult con los bytes de cada formato pedido.
    """
    result = GenerationResult()
    formats_set = set(formats)
    if not formats_set:
        return result

    letterhead = _resolve_letterhead(business_profile)

    if "docx" in formats_set:
        try:
            result.docx_bytes = _build_docx(content_markdown, business_profile, letterhead)
        except Exception as exc:
            logger.exception("Falla al generar DOCX")
            raise BusinessDocError(f"No se pudo generar el DOCX: {exc}") from exc

    if "pdf" in formats_set:
        try:
            result.pdf_bytes = await _build_pdf(content_markdown, business_profile, letterhead)
        except Exception as exc:
            logger.exception("Falla al generar PDF")
            raise BusinessDocError(f"No se pudo generar el PDF: {exc}") from exc

    return result


# ──────────────────────── Letterhead resolution ────────────────────────


@dataclass(slots=True)
class _Letterhead:
    """Información resuelta de la hoja membretada del user."""

    kind: Literal["docx", "pdf", "none"]
    abs_path: Path | None = None
    # Si kind == "pdf", cacheamos la primera página rasterizada como PNG bytes
    # para reusarla en DOCX (como header) y para PDF (como background).
    pdf_first_page_png: bytes | None = None


def _resolve_letterhead(bp: Any) -> _Letterhead:
    letterhead_path = getattr(bp, "letterhead_path", None) if bp else None
    letterhead_mime = getattr(bp, "letterhead_mime", None) if bp else None
    if not letterhead_path:
        return _Letterhead(kind="none")

    abs_path = ASSETS_BASE / letterhead_path
    if not abs_path.exists():
        logger.warning(
            "BusinessProfile.letterhead_path=%s no existe en disco. "
            "Generando sin membretado.",
            letterhead_path,
        )
        return _Letterhead(kind="none")

    if letterhead_mime == "application/pdf" or abs_path.suffix.lower() == ".pdf":
        # Pre-rasterizamos la primera página para reusarla
        try:
            import fitz  # PyMuPDF (lazy)

            doc = fitz.open(abs_path)
            page = doc.load_page(0)
            pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0), alpha=False)
            png = pix.tobytes("png")
            doc.close()
            return _Letterhead(kind="pdf", abs_path=abs_path, pdf_first_page_png=png)
        except Exception as exc:
            logger.warning("No se pudo rasterizar letterhead PDF: %s", exc)
            return _Letterhead(kind="none")

    if abs_path.suffix.lower() == ".docx":
        return _Letterhead(kind="docx", abs_path=abs_path)

    logger.warning("letterhead_mime desconocido: %s", letterhead_mime)
    return _Letterhead(kind="none")


# ──────────────────────── DOCX builder ────────────────────────


def _build_docx(md: str, bp: Any, letterhead: _Letterhead) -> bytes:
    """Construye el DOCX final con el contenido + membretado si hay."""
    from docx import Document
    from docx.shared import Cm

    if letterhead.kind == "docx" and letterhead.abs_path is not None:
        # Estrategia: abrir la letterhead .docx existente como base y agregar
        # el contenido al final. Así preservamos su header/footer/styling.
        doc = Document(str(letterhead.abs_path))
        # Saltar a página nueva si la letterhead tiene contenido
        if doc.paragraphs and any(p.text.strip() for p in doc.paragraphs):
            last = doc.paragraphs[-1]
            run = last.add_run()
            run.add_break()
    else:
        doc = Document()
        # Si hay letterhead PDF → insertarla como imagen en el header del DOCX.
        if letterhead.kind == "pdf" and letterhead.pdf_first_page_png:
            _insert_pdf_letterhead_as_header(doc, letterhead.pdf_first_page_png)
        else:
            _insert_text_header(doc, bp)

    # Configurar márgenes razonables para un doc legal
    for section in doc.sections:
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)

    # Convertir markdown → bloques estructurales → docx
    _append_markdown_content(doc, md)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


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


def _insert_pdf_letterhead_as_header(doc: "DocxDocument", png_bytes: bytes) -> None:
    """Inserta la primera página de la letterhead PDF como imagen al inicio."""
    from docx.shared import Cm

    img_io = io.BytesIO(png_bytes)
    p = doc.add_paragraph()
    run = p.add_run()
    try:
        # Asumimos A4 (21cm); insertamos full-width respetando márgenes mínimos
        run.add_picture(img_io, width=Cm(16))
    except Exception as exc:
        logger.warning("No pude insertar imagen del letterhead PDF: %s", exc)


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


# ──────────────────────── PDF builder ────────────────────────


async def _build_pdf(md: str, bp: Any, letterhead: _Letterhead) -> bytes:
    """Construye el PDF final. Estrategia: Markdown → HTML → Playwright PDF.

    Si hay letterhead PDF, lo overlay-eamos como background con pypdf después
    de generar el PDF "limpio".
    """
    from playwright.async_api import async_playwright

    html = _markdown_to_html_document(md, bp, letterhead)

    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--no-sandbox"])
        try:
            page = await browser.new_page()
            await page.set_content(html, wait_until="networkidle")
            pdf_bytes = await page.pdf(
                format="A4",
                print_background=True,
                margin={"top": "2cm", "bottom": "2cm", "left": "2cm", "right": "2cm"},
            )
        finally:
            await browser.close()

    # Overlay letterhead PDF si corresponde
    if letterhead.kind == "pdf" and letterhead.abs_path is not None:
        try:
            pdf_bytes = _overlay_letterhead_pdf(pdf_bytes, letterhead.abs_path)
        except Exception as exc:
            logger.warning("No se pudo overlay letterhead PDF: %s", exc)

    return pdf_bytes


def _markdown_to_html_document(md: str, bp: Any, letterhead: _Letterhead) -> str:
    """Wrap markdown en un HTML completo con estilos doc-formales."""
    import markdown as md_lib

    # Header HTML (solo si NO hay letterhead PDF, porque ese se overlay-ea aparte)
    header_html = ""
    if letterhead.kind == "none" and bp is not None:
        razon = getattr(bp, "razon_social", None) or "[FALTANTE: razón social]"
        ruc = getattr(bp, "ruc", None) or "[FALTANTE: RUC]"
        direccion = getattr(bp, "direccion", "") or ""
        ciudad = getattr(bp, "ciudad", "") or ""
        line2 = " · ".join(filter(None, [f"RUC: {ruc}", direccion, ciudad]))
        header_html = (
            f'<div class="header">'
            f'<div class="razon">{_escape(razon)}</div>'
            f'<div class="meta">{_escape(line2)}</div>'
            f'<hr/></div>'
        )

    body_html = md_lib.markdown(md, extensions=["tables", "fenced_code"])

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<style>
  @page {{ size: A4; margin: 2cm; }}
  body {{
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
  h2 {{ font-size: 13pt; margin: 18px 0 8px; border-bottom: 1px solid #eee; padding-bottom: 4px; }}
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


def _escape(s: str) -> str:
    return (
        s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def _overlay_letterhead_pdf(content_pdf: bytes, letterhead_pdf_path: Path) -> bytes:
    """Toma el PDF generado y le pone la letterhead PDF como BACKGROUND en
    cada página. Usa pypdf merge_page para componer.

    Si la letterhead tiene varias páginas, usa la primera como fondo para
    todas las páginas del contenido. Si querés usar varias páginas distintas,
    eso es para otra iteración.
    """
    from pypdf import PdfReader, PdfWriter

    lh = PdfReader(str(letterhead_pdf_path))
    if not lh.pages:
        return content_pdf
    bg_page = lh.pages[0]

    content_reader = PdfReader(io.BytesIO(content_pdf))
    writer = PdfWriter()
    for page in content_reader.pages:
        # Clonamos la página del letterhead y le mergeamos el contenido ENCIMA
        # (transformación: content sobre background)
        new_bg = deepcopy(bg_page)
        new_bg.merge_page(page)
        writer.add_page(new_bg)

    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


# ──────────────────────── Filename helper ────────────────────────


def make_business_doc_filename(format: str, base_name: str | None = None) -> str:
    import uuid

    base = base_name or "documento"
    safe = re.sub(r"[^a-zA-Z0-9_\-]+", "_", base).strip("_") or "documento"
    return f"{safe}_{uuid.uuid4().hex[:8]}.{format}"
