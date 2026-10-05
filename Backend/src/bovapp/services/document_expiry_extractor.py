"""Auto-extracción de fecha de vencimiento usando LLM (Fase 10.4.5).

Para documentos que el usuario subió SIN setear `fecha_vencimiento` pero que
SÍ tienen texto extraído (PDF, DOCX, XLSX, etc.), llamamos al LLM para que
busque la fecha de vigencia/vencimiento dentro del contenido.

Esto cubre el caso típico: tu padre sube un SOAT escaneado en PDF, lo nombra
"SOAT K1R" y le da subir SIN ponerle la fecha de vencimiento — el SOAT tiene
la fecha adentro, pero él era perezoso para anotarla. Acá la sacamos solos.

Flujo:
  1. Disparamos al hacer upload (fire-and-forget, no bloquea la respuesta).
  2. El scheduler de notifications también la corre periódicamente para
     documentos viejos que quedaron sin fecha.
  3. Si el LLM la encuentra con alta confianza, la guardamos en BD y la
     notif de vencimiento aparece en la próxima pasada del scheduler.
  4. Si no la encuentra o duda → no tocamos nada (el campo queda null).

Costos: cada llamada es ~500-1500 tokens (texto truncado), o sea pocos
centavos. Solo corremos cuando el doc no tiene fecha → no se ejecuta para
los que el usuario ya completó.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import date, datetime
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import SessionLocal
from bovapp.models import Document
from bovapp.services.llm_clients import LLMError, deepseek_client
from bovapp.services.timezone import today_lima

logger = logging.getLogger(__name__)

# Truncamos el texto extraído antes de mandarlo al LLM. La fecha de vigencia
# casi siempre está en la primera página de un SOAT/RT/póliza — 6000 chars
# alcanza con margen y mantiene la latencia/costo bajo.
_TEXT_MAX_CHARS = 6000

# Solo confiamos en estos niveles de confianza para guardar la fecha en BD.
# "low" o sin confidence → no tocamos, dejamos para que el usuario lo haga.
_TRUSTED_CONFIDENCE = {"high", "medium"}

# Umbral de texto "real" para un PDF. Un PDF ESCANEADO (RT/SOAT que es una foto
# adentro del PDF) puede no tener CERO texto, sino una capa delgada de basura
# (un membrete, un "Página 1 de 1", un sello) que no sirve para sacar la fecha.
# Si el texto digital de un PDF tiene menos de estos chars, lo tratamos como
# escaneado y lo mandamos a OCR Vision en vez de confiar en esa basura.
_MIN_PDF_TEXT_CHARS = 25

_PROMPT = """\
Eres un extractor de fechas de vencimiento en documentos peruanos (SOAT, \
revisiones técnicas vehiculares, pólizas, licencias, contratos, certificados).

Te paso el texto extraído de un documento. Tu trabajo es encontrar la FECHA \
DE VENCIMIENTO (o equivalente: fin de vigencia, válido hasta, próxima inspección, \
fecha de renovación obligatoria) y devolverla en formato ISO YYYY-MM-DD.

🔑 PATRONES TÍPICOS — busca CUALQUIERA de estos:

SOAT (Seguro Obligatorio):
- "Fin de vigencia: DD/MM/YYYY"
- "Hasta: DD/MM/YYYY" (en un rango "Desde / Hasta")
- "Vence el DD/MM/YYYY"
- "Vigencia hasta DD/MM/YYYY"
→ Confidence HIGH siempre que esté explícito.

Revisión Técnica Vehicular (RT / CITV):
- "FECHA PROXIMA INSPECCION: DD/MM/YYYY" ← ESTA ES LA FECHA DE VENCIMIENTO. \
La RT vence cuando llega el momento de la próxima inspección.
- "Próxima revisión: DD/MM/YYYY"
- "PROXIMA REVISION TECNICA: DD/MM/YYYY"
→ Confidence HIGH.
- "VIGENCIA DEL CERTIFICADO: N meses" + "Fecha de inspección: DD/MM/YYYY" →
  vencimiento = fecha de inspección + N meses. Confidence MEDIUM.
- Si solo está "fecha de inspección" sin más info — asume +1 año (los buses \
de transporte público en Perú típicamente revisan cada 6 meses, los \
particulares cada año). Confidence LOW.

Pólizas / Contratos / Licencias:
- "Válido hasta DD/MM/YYYY", "Vence DD/MM/YYYY", "Plazo: hasta DD/MM/YYYY"
- En un rango "Vigencia desde X hasta Y" → usa Y (el final).

🚨 REGLAS DE DESAMBIGUACIÓN:
- "Fecha de emisión" / "Fecha de expedición" NO es vencimiento — es cuando \
se imprimió. NO la uses como fecha_vencimiento.
- "Fecha de inspección" SOLA (sin "próxima") es cuando se hizo la inspección, \
NO el vencimiento. Pero si tienes "vigencia: N meses", puedes sumarle.
- "Fecha próxima inspección" SÍ es vencimiento (es el siguiente check obligatorio).
- Si hay MÚLTIPLES fechas posibles, elige la que sea MAYOR (la más en el futuro), \
porque típicamente las otras son "desde" / "emisión" / "pago".
- Si no encuentras NINGUNA fecha clara de vencimiento, devuelve fecha null y \
confidence "none". NO inventes ni adivines.

Formatos de fecha aceptados: DD/MM/YYYY, DD-MM-YYYY, DD de MES de YYYY. \
Conviértelos a ISO YYYY-MM-DD (ej. "11/01/2025" → "2025-01-11" porque en Perú \
es DD/MM/YYYY).

Responde SOLO un JSON con esta forma exacta:
{
  "fecha_vencimiento": "YYYY-MM-DD" o null,
  "confidence": "high" | "medium" | "low" | "none",
  "evidence": "fragmento corto del texto donde la encontraste (max 200 chars)" o null,
  "reasoning": "1-2 frases: qué patrón identificaste y por qué"
}
"""


async def extract_expiry_from_text(text: str) -> dict[str, Any] | None:
    """Llama al LLM con el texto del documento. Devuelve dict con la fecha y
    confianza, o None si la llamada falla totalmente."""
    if not text or not text.strip():
        return None

    truncated = text.strip()[:_TEXT_MAX_CHARS]
    if len(text) > _TEXT_MAX_CHARS:
        truncated += "\n\n[... texto truncado ...]"

    messages = [
        {"role": "system", "content": _PROMPT},
        {
            "role": "user",
            "content": f"Texto del documento:\n\n{truncated}",
        },
    ]

    try:
        client = deepseek_client()
    except LLMError as exc:
        logger.warning("Auto-expiry: cliente LLM no disponible: %s", exc)
        return None

    try:
        # Forzamos JSON object para que devuelva siempre JSON parseable.
        response = await client.chat(
            messages,
            temperature=0.0,  # determinista
            max_tokens=1500,  # ↑ era 600. Documentos largos con muchas
                              # fechas necesitan más espacio para el reasoning.
        )
    except LLMError as exc:
        logger.warning("Auto-expiry: fallo LLM: %s", exc)
        return None
    except Exception as exc:  # noqa: BLE001
        logger.warning("Auto-expiry: error inesperado en LLM: %s", exc)
        return None

    try:
        content = response["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError):
        logger.warning("Auto-expiry: respuesta LLM con forma inesperada")
        return None

    # El LLM puede envolver el JSON con texto extra o backticks. Intentamos
    # primero parsear directo, después extraer entre llaves.
    parsed = _try_parse_json(content)
    if parsed is None:
        logger.warning(
            "Auto-expiry: no pude parsear JSON del LLM. content=%r",
            content[:300],
        )
        return None

    return parsed


def _try_parse_json(s: str) -> dict[str, Any] | None:
    """Intenta extraer el primer JSON object del string. Maneja casos donde
    el LLM puso markdown ```json o texto antes/después del JSON."""
    s = s.strip()
    # Quitar bloque markdown ```json ... ```
    if s.startswith("```"):
        match = re.search(r"```(?:json)?\s*(.+?)\s*```", s, re.DOTALL)
        if match:
            s = match.group(1)
    # Tomar desde la primera { hasta la última }
    start = s.find("{")
    end = s.rfind("}")
    if start == -1 or end == -1 or end < start:
        return None
    candidate = s[start : end + 1]
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        return None


def _validate_iso_date(s: str | None) -> date | None:
    """Convierte string ISO a date. None si no parsea o si la fecha es muy
    fuera de rango razonable (ej. el LLM alucinó '0001-01-01' o '9999-12-31')."""
    if not s:
        return None
    try:
        d = datetime.strptime(s, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None
    # Sanity check: aceptamos fechas entre 2000 y hoy + 50 años.
    today = today_lima()
    if d.year < 2000 or d.year > today.year + 50:
        return None
    return d


async def try_auto_set_expiry(
    db: AsyncSession, document_id: int
) -> dict[str, Any]:
    """Intenta detectar y setear `fecha_vencimiento` para un documento.

    Devuelve dict con stats útiles para logs/debugging:
      - status: "set" | "skipped_no_text" | "skipped_already_set" |
                "no_confidence" | "error"
      - fecha (si status="set")
      - confidence (si el LLM respondió)
    """
    doc = await db.get(Document, document_id)
    if doc is None:
        return {"status": "not_found"}

    # Si el usuario ya puso fecha, no la tocamos.
    if doc.fecha_vencimiento is not None:
        return {"status": "skipped_already_set"}

    text_to_analyze = doc.extracted_text

    # Fallback OCR Vision para PDFs escaneados: rasterizamos las primeras
    # páginas y las OCR-eamos con GPT-4o Vision. Esto cubre el caso típico de
    # RT/SOAT escaneados (foto del original) que no tienen texto digital útil.
    # Disparamos el OCR cuando el PDF NO tiene texto O tiene una capa delgada
    # de basura (< _MIN_PDF_TEXT_CHARS) — antes solo cubríamos el caso de CERO
    # texto y un membrete/sello corto se colaba y saltaba el OCR.
    stripped_text = (text_to_analyze or "").strip()
    pdf_text_too_thin = len(stripped_text) < _MIN_PDF_TEXT_CHARS
    if pdf_text_too_thin and doc.file_extension.lower() == "pdf":
        from bovapp.services.documents_storage import (
            ocr_pdf_with_vision,
            read_document_bytes,
        )
        try:
            pdf_bytes = await read_document_bytes(doc.file_path)
        except FileNotFoundError:
            pdf_bytes = None
        if pdf_bytes is not None:
            try:
                ocr_text = await ocr_pdf_with_vision(pdf_bytes)
            except Exception as exc:  # noqa: BLE001
                logger.warning("OCR Vision falló para doc=%s: %s", document_id, exc)
                ocr_text = None
            if ocr_text:
                # Cacheamos en BD: la próxima consulta de read_document ya
                # tiene el texto OCR-eado, sin necesidad de re-Vision.
                doc.extracted_text = ocr_text
                await db.commit()
                await db.refresh(doc)
                text_to_analyze = ocr_text
                logger.info(
                    "OCR Vision aplicado a doc=%s (%d chars extraídos)",
                    document_id, len(ocr_text),
                )

    if not text_to_analyze or not text_to_analyze.strip():
        # Sin texto ni siquiera con OCR (probablemente imagen pura JPG/PNG —
        # eso queda fuera de scope de Fase 10.4.5).
        return {"status": "skipped_no_text"}

    result = await extract_expiry_from_text(text_to_analyze)
    if result is None:
        return {"status": "error"}

    confidence = (result.get("confidence") or "").lower()
    fecha_str = result.get("fecha_vencimiento")
    parsed_date = _validate_iso_date(fecha_str) if fecha_str else None

    if not parsed_date or confidence not in _TRUSTED_CONFIDENCE:
        logger.info(
            "Auto-expiry doc=%s: no se setea (confidence=%s, fecha=%s, "
            "reasoning=%r)",
            document_id, confidence, fecha_str,
            (result.get("reasoning") or "")[:120],
        )
        return {
            "status": "no_confidence",
            "confidence": confidence,
            "fecha_raw": fecha_str,
        }

    # UPDATE condicional en la BD: solo escribe si la fecha SIGUE vacía. Antes
    # "re-leíamos" con db.get(), que devuelve el objeto cacheado en la sesión
    # (no la BD), así que una fecha que el usuario puso a mano mientras
    # esperábamos al LLM se pisaba con la detectada.
    res = await db.execute(
        update(Document)
        .where(Document.id == document_id, Document.fecha_vencimiento.is_(None))
        .values(fecha_vencimiento=parsed_date)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    if not res.rowcount:
        # El usuario la seteó (o el doc se borró) mientras esperábamos al LLM.
        return {"status": "skipped_already_set"}
    logger.info(
        "Auto-expiry doc=%s: seteada a %s (confidence=%s, evidence=%r)",
        document_id, parsed_date, confidence,
        (result.get("evidence") or "")[:120],
    )
    return {
        "status": "set",
        "fecha": parsed_date.isoformat(),
        "confidence": confidence,
        "evidence": result.get("evidence"),
    }


def schedule_expiry_extraction(document_id: int) -> None:
    """Dispara la extracción en background (fire-and-forget).

    Pensado para el endpoint de upload: el usuario no debería esperar al
    LLM (1-3 segundos extra). El doc se crea sin fecha; si el LLM la
    encuentra, se setea unos segundos después.
    """

    async def _run() -> None:
        try:
            async with SessionLocal() as db:
                await try_auto_set_expiry(db, document_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Background expiry extraction falló para doc=%s: %s",
                document_id, exc,
            )

    asyncio.create_task(_run())


async def auto_extract_for_user(
    db: AsyncSession, user_id, max_docs: int = 20
) -> dict[str, int]:
    """Corre la extracción para todos los docs SIN fecha de UN usuario.

    Llamada desde el scheduler periódico (Fase 10.4.2). Se limita a
    `max_docs` por pasada para no quemar tokens si el user tiene cientos
    de docs sin fecha — el resto se procesan en pasadas siguientes.
    """
    docs = (
        await db.execute(
            select(Document)
            .where(
                Document.user_id == user_id,
                Document.fecha_vencimiento.is_(None),
                # Procesamos docs sin fecha que TIENEN texto, O que son PDF
                # (aunque no tengan texto: son escaneados y el OCR Vision los
                # cubre). Antes exigíamos texto != null → un PDF escaneado cuyo
                # OCR de upload falló quedaba EXCLUIDO para siempre del retry.
                # Los que sí OCR-ean bien cachean su texto y no se re-procesan.
                or_(
                    Document.extracted_text.is_not(None),
                    Document.file_extension == "pdf",
                ),
            )
            .order_by(Document.created_at.desc())  # los más recientes primero
            .limit(max_docs)
        )
    ).scalars().all()

    stats = {
        "scanned": len(docs),
        "set": 0,
        "no_confidence": 0,
        "errors": 0,
    }
    for d in docs:
        try:
            result = await try_auto_set_expiry(db, d.id)
            if result["status"] == "set":
                stats["set"] += 1
            elif result["status"] == "no_confidence":
                stats["no_confidence"] += 1
            elif result["status"] == "error":
                stats["errors"] += 1
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Auto-expiry batch: error en doc=%s: %s", d.id, exc
            )
            stats["errors"] += 1
    return stats
