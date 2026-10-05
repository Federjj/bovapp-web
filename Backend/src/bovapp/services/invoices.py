"""Servicio de procesamiento de facturas/comprobantes (Fase 6).

3 paths según el tipo de archivo:
  - **Imagen** (JPG/PNG/HEIC/WebP): GPT-4o Vision extrae datos estructurados.
  - **PDF**: PyMuPDF intenta extraer texto vectorial. Si el texto es muy
    pobre (escaneado), rasterizamos cada página y mandamos a Vision.
  - **XML SUNAT** (UBL 2.1): parser directo, sin IA. Más rápido y preciso.

Storage:
  Los archivos originales se guardan en
    `/app/data/invoices/{user_id}/{invoice_id}.{ext}`
  y NO expiran. Son la fuente de verdad para auditorías.

Modelo Vision:
  Usamos `gpt-4o` (configurable). Costo aproximado: $0.003-0.008 por imagen
  según resolución. Para PDFs escaneados con varias páginas multiplicar.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import select

from bovapp.config import get_settings
from bovapp.services.llm_clients import LLMError, openai_client

logger = logging.getLogger(__name__)

# ──────────────────────── Storage ────────────────────────
#
# Migrado a object_storage (Fase 16): en dev guarda en disco local
# (storage_local_base/invoices/...), en prod en Cloudflare R2.

import mimetypes as _mimetypes

from bovapp.services import object_storage as _object_storage

_KEY_PREFIX = "invoices"


def _key(rel_path: str) -> str:
    return f"{_KEY_PREFIX}/{rel_path}"


async def save_invoice_file(
    *, user_id: str, invoice_id: int, content: bytes, extension: str
) -> str:
    """Guarda el archivo original y devuelve el rel_path
    "{user_id}/{invoice_id}.{ext}". Es lo que se persiste en
    `Invoice.file_path`."""
    safe_ext = (extension or "bin").lstrip(".").lower()
    rel_path = f"{user_id}/{invoice_id}.{safe_ext}"
    content_type, _ = _mimetypes.guess_type(f"x.{safe_ext}")
    await _object_storage.put_bytes(
        _key(rel_path),
        content,
        content_type=content_type or "application/octet-stream",
    )
    return rel_path


async def read_invoice_bytes(rel_path: str) -> bytes:
    """Lee el contenido completo del archivo de factura."""
    return await _object_storage.get_bytes(_key(rel_path))


async def stream_invoice(rel_path: str):
    """Generator async de chunks — para `StreamingResponse`."""
    return await _object_storage.stream(_key(rel_path))


async def delete_invoice_file(rel_path: str) -> bool:
    """Borra el archivo. Devuelve True si existía."""
    return await _object_storage.delete(_key(rel_path))


def checkout_invoice_file(rel_path: str):
    """Context manager async con Path local al archivo (para PyMuPDF/etc)."""
    return _object_storage.checkout(_key(rel_path))


# ──────────────────────── Tipos / utilidades ────────────────────────


class InvoiceProcessingError(Exception):
    """Falla al procesar/extraer datos de una factura."""


# Resultado de extracción: dict normalizado con los campos que conocemos.
# Todos los campos son opcionales — el LLM puede no encontrar algunos.
ExtractedInvoice = dict[str, Any]
# Campos esperados:
#   kind: "gasto" | "ingreso" | "indeterminado"
#   emisor_razon_social: str
#   emisor_ruc: str (11 dígitos)
#   serie: str (ej. "F001")
#   numero: str (ej. "00123")
#   fecha_factura: str ISO "YYYY-MM-DD" o None
#   monto_total: float
#   moneda: str (PEN, USD, ...)
#   descripcion: str (resumen del bien/servicio)
#   items: list[dict] (opcional, líneas detalladas)
#   sugerencia_categoria: str (de las del enum ExpenseCategory si es gasto)
#   confidence: float 0..1
#   raw_text: str (texto crudo extraído, para debug)


def _file_kind_from_mime(mime: str, filename: str = "") -> Literal["image", "pdf", "xml"]:
    """Detecta si es imagen, PDF o XML según MIME o extensión."""
    mime = (mime or "").lower()
    if mime.startswith("image/"):
        return "image"
    if mime == "application/pdf":
        return "pdf"
    if mime in ("application/xml", "text/xml"):
        return "xml"
    # Fallback por extensión
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext in ("jpg", "jpeg", "png", "webp", "heic", "heif", "bmp", "gif"):
        return "image"
    if ext == "pdf":
        return "pdf"
    if ext == "xml":
        return "xml"
    raise InvoiceProcessingError(
        f"Tipo no soportado para facturas: mime={mime!r} filename={filename!r}. "
        f"Aceptamos imagen (JPG/PNG/WebP/HEIC), PDF o XML SUNAT."
    )


# ──────────────────────── Public API: analyze ────────────────────────


async def analyze_invoice(
    *, content: bytes, mime: str, filename: str = ""
) -> ExtractedInvoice:
    """Extrae datos estructurados de un comprobante.

    Dispatch automático según el tipo de archivo. Devuelve un dict normalizado
    (campos faltantes son None) — listo para crear una `Invoice` y mostrarle
    al usuario como preview editable.
    """
    file_kind = _file_kind_from_mime(mime, filename)

    if file_kind == "xml":
        return _analyze_xml(content)
    if file_kind == "image":
        return await _analyze_image(content, mime)
    if file_kind == "pdf":
        return await _analyze_pdf(content)

    raise InvoiceProcessingError(f"Tipo no soportado: {file_kind}")


# ──────────────────────── XML SUNAT (UBL 2.1) ────────────────────────

# Namespaces típicos de los XML UBL de SUNAT. Los strippeamos al parsear.
_UBL_NSMAP = {
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "ext": "urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2",
}


def _analyze_xml(content: bytes) -> ExtractedInvoice:
    """Parsea un XML SUNAT (UBL 2.1) directamente. Sin IA — más rápido y preciso.

    Soporta los tipos típicos: Factura (01), Boleta (03), Nota de Crédito (07),
    Nota de Débito (08). Para otros XMLs no estructurados, devuelve campos
    vacíos y deja que el user complete a mano.
    """
    # Decode con tolerancia (igual que hacemos en pdf_uploads para XML genérico)
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        text = content.decode("latin-1", errors="replace")
    if text.startswith("﻿"):
        text = text[1:]

    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise InvoiceProcessingError(f"XML inválido: {exc}") from exc

    def _q(tag: str, prefix: str = "cbc") -> str:
        return f"{{{_UBL_NSMAP[prefix]}}}{tag}"

    def _find_text(elem: ET.Element, path: str) -> str | None:
        """Busca por XPath simple con namespaces UBL."""
        node = elem.find(path, _UBL_NSMAP)
        if node is None or node.text is None:
            return None
        text_val = node.text.strip()
        return text_val or None

    # ID del comprobante (ej. "F001-00000123")
    full_id = _find_text(root, "cbc:ID") or ""
    serie, numero = (full_id.split("-", 1) + [""])[:2] if "-" in full_id else (full_id, "")

    # Fecha de emisión
    fecha_str = _find_text(root, "cbc:IssueDate")  # YYYY-MM-DD
    fecha_factura: str | None = None
    if fecha_str:
        try:
            date.fromisoformat(fecha_str)  # validar
            fecha_factura = fecha_str
        except ValueError:
            pass

    # Emisor (cac:AccountingSupplierParty)
    supplier = root.find("cac:AccountingSupplierParty/cac:Party", _UBL_NSMAP)
    emisor_razon_social = None
    emisor_ruc = None
    if supplier is not None:
        ruc_node = supplier.find(
            "cac:PartyIdentification/cbc:ID", _UBL_NSMAP
        )
        if ruc_node is not None and ruc_node.text:
            emisor_ruc = ruc_node.text.strip()
        name_node = supplier.find(
            "cac:PartyLegalEntity/cbc:RegistrationName", _UBL_NSMAP
        )
        if name_node is not None and name_node.text:
            emisor_razon_social = name_node.text.strip()

    # Receptor (cac:AccountingCustomerParty) — para saber si NOSOTROS somos
    # el receptor (entonces es un GASTO de nuestro lado) o el emisor (INGRESO).
    customer_ruc = None
    customer = root.find("cac:AccountingCustomerParty/cac:Party", _UBL_NSMAP)
    if customer is not None:
        cruc = customer.find("cac:PartyIdentification/cbc:ID", _UBL_NSMAP)
        if cruc is not None and cruc.text:
            customer_ruc = cruc.text.strip()

    # Monto total (cac:LegalMonetaryTotal/cbc:PayableAmount)
    monto_total = None
    monto_node = root.find(
        "cac:LegalMonetaryTotal/cbc:PayableAmount", _UBL_NSMAP
    )
    if monto_node is not None and monto_node.text:
        try:
            monto_total = float(Decimal(monto_node.text.strip()))
        except (InvalidOperation, ValueError):
            pass

    # Moneda
    moneda = "PEN"
    if monto_node is not None:
        cur = monto_node.get("currencyID")
        if cur:
            moneda = cur

    # Items (cac:InvoiceLine)
    items = []
    for line in root.findall("cac:InvoiceLine", _UBL_NSMAP):
        descripcion_item = _find_text(line, "cac:Item/cbc:Description") or ""
        cantidad_str = _find_text(line, "cbc:InvoicedQuantity") or ""
        monto_line_node = line.find("cbc:LineExtensionAmount", _UBL_NSMAP)
        monto_line = None
        if monto_line_node is not None and monto_line_node.text:
            try:
                monto_line = float(Decimal(monto_line_node.text.strip()))
            except (InvalidOperation, ValueError):
                pass
        items.append({
            "descripcion": descripcion_item,
            "cantidad": cantidad_str,
            "monto": monto_line,
        })

    # Descripción resumen: primer item o concat de los primeros
    descripcion = None
    if items:
        first_descs = [i["descripcion"] for i in items if i["descripcion"]][:3]
        descripcion = "; ".join(first_descs) or None

    # `kind`: el XML SUNAT siempre representa una factura emitida desde el
    # PUNTO DE VISTA del emisor. Si nosotros somos el emisor (RUC del user
    # coincide con emisor_ruc) → es INGRESO nuestro. Si somos receptor → es
    # GASTO nuestro. Como no sabemos acá el RUC del user (eso lo tiene el
    # caller con BusinessProfile), dejamos como `indeterminado` y el caller
    # decide. La heurística también podría ser: si XML es "01-Factura" y
    # nosotros somos el receptor → gasto, etc.
    return {
        "kind": "indeterminado",
        "emisor_razon_social": emisor_razon_social,
        "emisor_ruc": emisor_ruc,
        "receptor_ruc": customer_ruc,  # extra para que el caller compare
        "serie": serie or None,
        "numero": numero or None,
        "fecha_factura": fecha_factura,
        "monto_total": monto_total,
        "moneda": moneda,
        "descripcion": descripcion,
        "items": items,
        "sugerencia_categoria": None,
        "confidence": 1.0,  # parser estructurado, alta confianza
        "raw_text": text[:2000],
    }


# ──────────────────────── PDF ────────────────────────


async def _analyze_pdf(content: bytes) -> ExtractedInvoice:
    """Procesa un PDF. Si tiene texto vectorial usable, lo pasamos como TEXTO
    al LLM (más barato). Si está casi vacío (escaneado), rasterizamos las
    páginas y usamos Vision.
    """
    import fitz  # PyMuPDF (lazy)

    try:
        pdf = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise InvoiceProcessingError(f"PDF inválido: {exc}") from exc

    try:
        # Intentar extraer texto vectorial
        texts: list[str] = []
        for page in pdf:
            texts.append(page.get_text("text") or "")
        full_text = "\n\n".join(texts).strip()

        if len(full_text) >= 100:
            # PDF con texto vectorial → usar GPT-4o con texto (más barato)
            return await _extract_from_text(full_text, source_hint="pdf")

        # PDF escaneado → rasterizar primera página(s) y mandar a Vision
        # Limitamos a las primeras 2 páginas para acotar costos (una factura
        # típica entra en 1 página).
        page_images: list[bytes] = []
        for page_index in range(min(2, len(pdf))):
            page = pdf.load_page(page_index)
            pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0), alpha=False)
            page_images.append(pix.tobytes("png"))
        return await _extract_from_images(page_images, mime="image/png")
    finally:
        pdf.close()


# ──────────────────────── Imagen (Vision) ────────────────────────


async def _analyze_image(content: bytes, mime: str) -> ExtractedInvoice:
    """Una imagen única → llamada directa a Vision."""
    return await _extract_from_images([content], mime=mime)


_VISION_SYSTEM_PROMPT = """\
Eres un extractor especializado en comprobantes/facturas peruanas (SUNAT) y \
generales. Recibes una o más imágenes de un comprobante y debes devolver \
SOLO un objeto JSON con los datos estructurados. NADA de texto adicional, \
markdown, ni explicación.

Campos a devolver (omite los que no encuentres en lugar de inventarlos):

{
  "kind": "gasto" | "ingreso" | "indeterminado",
    // - "gasto" si el comprobante es una factura/boleta de COMPRA \
    // (el usuario es el RECEPTOR, alguien le vendió algo)
    // - "ingreso" si es de VENTA emitida por el usuario (raro recibirla \
    // como foto, suele ser XML)
    // - "indeterminado" si no tienes contexto suficiente
  "emisor_razon_social": "TURISMO PERU SAC" o null,
  "emisor_ruc": "20512345678" o null,  // 11 dígitos exactos
  "serie": "F001" o "B001" o null,
  "numero": "00000123" o null,  // sin el guion ni la serie
  "fecha_factura": "2026-05-21" o null,  // ISO 8601 YYYY-MM-DD
  "monto_total": 1234.56 o null,  // número, sin "S/" ni comas
  "moneda": "PEN" | "USD" | "EUR",  // por default PEN (Perú)
  "descripcion": "Combustible 12 galones grifo Primax" o null,
    // Resumen libre de qué bien/servicio se compró/vendió, máx ~120 chars
  "items": [
    {"descripcion": "...", "cantidad": "1", "monto": 100.50}
  ],  // opcional, lista de líneas
  "sugerencia_categoria": "llantas" | "combustible" | "sueldo" | \
"mantenimiento" | "repuestos" | "soat_seguro" | "peaje" | "otro",
    // Solo si kind="gasto". Infiere la categoría más probable.
  "confidence": 0.85,  // tu confianza global 0..1
  "notas_ocr": "el monto está borroso, podría ser 1234.50 o 1234.56"
    // opcional, comentarios para el user sobre incertidumbres
}

CRÍTICO:
- Devuelve SOLO el JSON. Sin ```json``` ni texto antes/después.
- Si la imagen NO es una factura/comprobante (es otra cosa), devuelve:
    {"kind": "indeterminado", "notas_ocr": "no parece ser una factura"}
- Los números van como números, no strings. Sin "S/", sin comas separadoras.
- Las fechas en ISO YYYY-MM-DD. Si solo ves "21/05/2026" convierte a "2026-05-21".
- Si hay ambigüedad (foto borrosa, parcialmente cortada), baja confidence \
  y menciónalo en notas_ocr.
"""


async def _extract_from_images(
    images: list[bytes], mime: str
) -> ExtractedInvoice:
    """Manda 1 o más imágenes a GPT-4o Vision con el system prompt estructurado.

    Múltiples imágenes se usan cuando un PDF tiene varias páginas (poco común
    para facturas, pero soportado).
    """
    settings = get_settings()
    # Modelo de vision: GPT-4o por default. Si en el futuro queremos cambiar,
    # agregar `openai_vision_model` a config.
    model = getattr(settings, "openai_vision_model", None) or "gpt-4o"

    # Convertir cada imagen a data URL base64
    content_blocks: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": (
                "Analiza este comprobante y devuélveme el JSON estructurado "
                "según las instrucciones del system prompt. Cero texto "
                "adicional fuera del JSON."
            ),
        }
    ]
    for img in images:
        b64 = base64.b64encode(img).decode("ascii")
        content_blocks.append({
            "type": "image_url",
            "image_url": {
                "url": f"data:{mime};base64,{b64}",
                # Detail "high" para que lea texto chico de facturas
                "detail": "high",
            },
        })

    try:
        response = await openai_client().chat(
            model=model,
            messages=[
                {"role": "system", "content": _VISION_SYSTEM_PROMPT},
                {"role": "user", "content": content_blocks},  # type: ignore[arg-type]
            ],
            temperature=0.1,  # determinístico para extracción
            max_tokens=6000,  # ↑ era 1500. Facturas con muchos ítems necesitan
                              # más espacio para devolver el JSON completo.
        )
    except LLMError as exc:
        raise InvoiceProcessingError(
            f"Vision falló al procesar la imagen: {exc}"
        ) from exc

    raw = (response["choices"][0]["message"].get("content") or "").strip()
    return _parse_vision_json(raw)


async def _extract_from_text(text: str, source_hint: str = "text") -> ExtractedInvoice:
    """Cuando el PDF tiene texto vectorial limpio, mandamos al LLM solo el
    texto (mucho más barato que Vision)."""
    settings = get_settings()
    # Para puro texto usamos el modelo "normal" — no hace falta Vision.
    model = settings.openai_model

    prompt = (
        f"Te paso el TEXTO extraído de un {source_hint} que es probablemente "
        f"una factura/comprobante peruano. Devuélveme SOLO el JSON estructurado "
        f"según las instrucciones del system prompt — cero texto adicional.\n\n"
        f"TEXTO DEL COMPROBANTE:\n```\n{text[:8000]}\n```"
    )

    try:
        response = await openai_client().chat(
            model=model,
            messages=[
                {"role": "system", "content": _VISION_SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            max_tokens=6000,  # ↑ era 1500. Facturas con muchos ítems necesitan
                              # más espacio para devolver el JSON completo.
        )
    except LLMError as exc:
        raise InvoiceProcessingError(
            f"LLM falló al procesar el texto: {exc}"
        ) from exc

    raw = (response["choices"][0]["message"].get("content") or "").strip()
    return _parse_vision_json(raw)


# ──────────────────────── JSON parsing helpers ────────────────────────


def _parse_vision_json(raw: str) -> ExtractedInvoice:
    """Parsea la respuesta del LLM (que debería ser JSON puro) tolerando que
    a veces venga envuelta en ```json...``` o con texto antes/después."""
    if not raw:
        raise InvoiceProcessingError("El LLM devolvió respuesta vacía")

    # Si vino con fences markdown, los sacamos
    cleaned = raw
    if "```" in cleaned:
        # Encontrar el primer { hasta el último }
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if 0 <= start < end:
            cleaned = cleaned[start : end + 1]

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.warning(
            "Vision devolvió JSON inválido. raw[:500]=%r", raw[:500]
        )
        raise InvoiceProcessingError(
            f"El LLM devolvió un JSON inválido: {exc}"
        ) from exc

    if not isinstance(parsed, dict):
        raise InvoiceProcessingError(
            f"El LLM devolvió un valor no-dict: {type(parsed).__name__}"
        )

    # Normalizar tipos / valores
    return _normalize_extracted(parsed)


def _normalize_extracted(d: dict[str, Any]) -> ExtractedInvoice:
    """Aplica normalizaciones para que los datos del LLM queden en el formato
    que esperamos (números reales, fechas ISO, RUCs sin caracteres extra)."""
    out: ExtractedInvoice = {}

    # kind
    kind = str(d.get("kind") or "indeterminado").lower()
    if kind not in ("gasto", "ingreso", "indeterminado"):
        kind = "indeterminado"
    out["kind"] = kind

    # Strings simples
    for key in (
        "emisor_razon_social",
        "emisor_ruc",
        "serie",
        "numero",
        "fecha_factura",
        "descripcion",
        "sugerencia_categoria",
        "notas_ocr",
    ):
        val = d.get(key)
        if val is None or val == "":
            out[key] = None
        else:
            out[key] = str(val).strip() or None

    # RUC: solo dígitos, 11 chars exactos esperado
    if out.get("emisor_ruc"):
        ruc_clean = re.sub(r"\D", "", out["emisor_ruc"])
        out["emisor_ruc"] = ruc_clean if len(ruc_clean) == 11 else None

    # Fecha: validar ISO
    if out.get("fecha_factura"):
        try:
            date.fromisoformat(out["fecha_factura"])  # type: ignore[arg-type]
        except (ValueError, TypeError):
            # Intentar formatos comunes peruanos: DD/MM/YYYY, DD-MM-YYYY
            f = str(out["fecha_factura"])
            m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})$", f)
            if m:
                d_, mo, y = m.groups()
                if len(y) == 2:
                    y = "20" + y
                try:
                    parsed_date = date(int(y), int(mo), int(d_))
                    out["fecha_factura"] = parsed_date.isoformat()
                except ValueError:
                    out["fecha_factura"] = None
            else:
                out["fecha_factura"] = None

    # Números
    for num_key in ("monto_total", "confidence"):
        val = d.get(num_key)
        if val is None or val == "":
            out[num_key] = None
        else:
            try:
                # Sacar "S/", ",", espacios
                clean = re.sub(r"[^\d.\-]", "", str(val))
                out[num_key] = float(clean) if clean else None
            except (ValueError, TypeError):
                out[num_key] = None

    # Moneda
    moneda = str(d.get("moneda") or "PEN").upper().strip()
    if moneda not in ("PEN", "USD", "EUR"):
        moneda = "PEN"  # default Perú
    out["moneda"] = moneda

    # Items
    items = d.get("items") or []
    if isinstance(items, list):
        out["items"] = items
    else:
        out["items"] = []

    # raw_text guardamos lo que vino completo del LLM (para audit)
    out["raw_text"] = str(d.get("raw_text") or "")[:5000]

    return out


# ──────────────────────── Registro como Expense / ExtraIncome ────────────────────────
#
# Estos helpers convierten una factura ya guardada en un gasto/ingreso, dejando
# el vínculo (invoice.expense_id / invoice.extra_income_id) y fijando el `kind`.
# Los usan TANTO los endpoints REST (módulo Facturas) como las tools del chat,
# así que la lógica vive en un solo lugar.
#
# Toman defaults de la factura cuando no se pasan overrides. Lanzan ValueError
# con un mensaje legible si algo falla (el caller lo traduce a HTTP/JSON).


def _default_categoria_from_raw(raw: dict[str, Any] | None):  # type: ignore[no-untyped-def]
    """Deriva la categoría de gasto sugerida por el OCR (si la hay)."""
    from bovapp.models import ExpenseCategory

    if not raw:
        return ExpenseCategory.OTRO
    sug = raw.get("sugerencia_categoria")
    if not sug:
        return ExpenseCategory.OTRO
    try:
        return ExpenseCategory(str(sug).strip().lower())
    except ValueError:
        return ExpenseCategory.OTRO


async def register_invoice_as_expense(
    db,  # type: ignore[no-untyped-def]  # AsyncSession
    *,
    invoice,  # Invoice
    bus_id: int | None = None,
    fecha: date | None = None,
    descripcion: str | None = None,
    monto: Decimal | None = None,
    categoria=None,  # ExpenseCategory | None
    scope=None,  # ExpenseScope | None
    bus_shares: list[tuple[int, Decimal]] | None = None,
    created_by: str = "factura",
):
    """Crea un Expense a partir de la factura y los vincula.

    Defaults (si no se pasan overrides):
      - fecha:       fecha_factura → fecha_subida (date)
      - descripcion: descripcion → "F001-123" → emisor → genérico
      - monto:       monto_total de la factura
      - categoria:   sugerencia del OCR → OTRO

    `scope` + `bus_shares` (lista de (bus_id, monto_parte)) para gastos compartidos:
      - varios_buses / todos_los_buses: bus_id null, reparto en `expense_buses`.
        La suma de las partes debe dar el monto del gasto.
      - un_bus: requiere bus_id.
      - extracurricular: sin bus.
    Si no se pasa `scope`, se deriva: un_bus si hay bus_id, sino extracurricular.
    """
    from bovapp.models import Bus, Expense, ExpenseBus, ExpenseScope, InvoiceKind

    if invoice.expense_id is not None:
        raise ValueError(
            f"Esta factura ya está registrada como gasto (id={invoice.expense_id})."
        )

    final_fecha = fecha or invoice.fecha_factura or invoice.fecha_subida.date()
    final_desc = (
        descripcion
        or invoice.descripcion
        or (
            f"Factura {invoice.serie}-{invoice.numero}"
            if invoice.serie and invoice.numero
            else None
        )
        or invoice.emisor_razon_social
        or "Gasto desde factura"
    )
    final_monto = monto if monto is not None else invoice.monto_total
    if final_monto is None:
        raise ValueError(
            "La factura no tiene un monto detectado; especifica uno para registrar el gasto."
        )
    final_monto = Decimal(str(final_monto))
    final_cat = categoria or _default_categoria_from_raw(invoice.raw_extracted)

    # Determinar el scope.
    final_scope = scope or (
        ExpenseScope.UN_BUS if bus_id is not None else ExpenseScope.EXTRACURRICULAR
    )
    shared = final_scope in (ExpenseScope.VARIOS_BUSES, ExpenseScope.TODOS_LOS_BUSES)

    resolved_bus_id: int | None = None
    links: list[tuple[int, Decimal]] = []

    if shared:
        if not bus_shares:
            raise ValueError("Un gasto compartido necesita el reparto entre buses.")
        # Validar buses del usuario + sin duplicados.
        seen: set[int] = set()
        suma = Decimal("0")
        for b_id, parte in bus_shares:
            if b_id in seen:
                raise ValueError(f"Bus id={b_id} repetido en el reparto.")
            seen.add(b_id)
            bus = await db.get(Bus, b_id)
            if bus is None or bus.user_id != invoice.user_id:
                raise ValueError(f"Bus id={b_id} no encontrado o no pertenece al usuario.")
            parte_d = Decimal(str(parte))
            if parte_d <= 0:
                raise ValueError("Cada parte del reparto debe ser mayor a 0.")
            suma += parte_d
            links.append((b_id, parte_d))
        if suma != final_monto:
            raise ValueError(
                f"El reparto (S/ {suma}) no coincide con el monto del gasto (S/ {final_monto})."
            )
    elif final_scope == ExpenseScope.UN_BUS:
        if bus_id is None:
            raise ValueError("Un gasto de un bus necesita el bus.")
        bus = await db.get(Bus, bus_id)
        if bus is None or bus.user_id != invoice.user_id:
            raise ValueError(f"Bus id={bus_id} no encontrado o no pertenece al usuario.")
        resolved_bus_id = bus.id
    # extracurricular: sin bus, sin links.

    expense = Expense(
        user_id=invoice.user_id,
        bus_id=resolved_bus_id,
        fecha=final_fecha,
        descripcion=str(final_desc),
        monto=final_monto,
        categoria=final_cat,
        scope=final_scope,
        created_by=created_by,
    )
    db.add(expense)
    await db.flush()  # asigna expense.id

    for b_id, parte_d in links:
        db.add(ExpenseBus(expense_id=expense.id, bus_id=b_id, monto_parte=parte_d))

    invoice.expense_id = expense.id
    invoice.kind = InvoiceKind.GASTO
    invoice.guardada = True  # registrar archiva la factura
    invoice.bus_id = resolved_bus_id  # un_bus → ese bus; compartido/extra → null

    await db.commit()
    await db.refresh(expense)
    await db.refresh(invoice)
    return expense


async def register_invoice_as_income(
    db,  # type: ignore[no-untyped-def]  # AsyncSession
    *,
    invoice,  # Invoice
    bus_id: int,
    fecha: date | None = None,
    descripcion: str | None = None,
    monto: Decimal | None = None,
    created_by: str = "factura",
):
    """Crea un ExtraIncome a partir de la factura y los vincula.

    `bus_id` es obligatorio (los ingresos extra siempre pertenecen a un bus)."""
    from bovapp.models import Bus, ExtraIncome, InvoiceKind

    if invoice.extra_income_id is not None:
        raise ValueError(
            f"Esta factura ya está registrada como ingreso (id={invoice.extra_income_id})."
        )

    bus = await db.get(Bus, bus_id)
    if bus is None or bus.user_id != invoice.user_id:
        raise ValueError(f"Bus id={bus_id} no encontrado o no pertenece al usuario.")

    final_fecha = fecha or invoice.fecha_factura or invoice.fecha_subida.date()
    final_desc = (
        descripcion
        or invoice.descripcion
        or invoice.emisor_razon_social
        or "Ingreso desde factura"
    )
    final_monto = monto if monto is not None else invoice.monto_total
    if final_monto is None:
        raise ValueError(
            "La factura no tiene un monto detectado; especifica uno para registrar el ingreso."
        )

    ei = ExtraIncome(
        user_id=invoice.user_id,
        bus_id=bus.id,
        fecha=final_fecha,
        descripcion=str(final_desc),
        monto=Decimal(str(final_monto)),
        created_by=created_by,
    )
    db.add(ei)
    await db.flush()

    invoice.extra_income_id = ei.id
    invoice.kind = InvoiceKind.INGRESO
    invoice.bus_id = bus.id
    invoice.guardada = True  # registrar archiva la factura

    await db.commit()
    await db.refresh(ei)
    await db.refresh(invoice)
    return ei


# ──────────────────────── Limpieza de borradores huérfanos ────────────────────────


async def cleanup_orphan_invoice_drafts(
    db,  # type: ignore[no-untyped-def]  # AsyncSession
    *,
    older_than_hours: int = 6,
) -> int:
    """Borra facturas en estado BORRADOR (guardada=False) más viejas que el TTL.

    Son borradores abandonados: el usuario subió una factura, se abrió el preview
    y nunca la guardó ni registró (típicamente cerró el navegador de golpe). NO
    tienen gasto/ingreso vinculado (registrar siempre archiva), así que es seguro
    borrarlas junto con su archivo en disco. Devuelve cuántas borró.
    """
    from bovapp.models import Invoice

    cutoff = datetime.now(timezone.utc) - timedelta(hours=max(0, older_than_hours))
    rows = (
        await db.execute(
            select(Invoice)
            .where(Invoice.guardada.is_(False))
            .where(Invoice.created_at < cutoff)
        )
    ).scalars().all()

    count = 0
    for inv in rows:
        if inv.file_path:
            try:
                await delete_invoice_file(inv.file_path)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "No pude borrar el archivo del borrador %s: %s", inv.file_path, exc
                )
        await db.delete(inv)
        count += 1

    if count:
        await db.commit()
    return count
