"""Scheduler de notificaciones (Fase 10.4).

Job periódico que reconcilia las notificaciones del usuario contra el estado
actual de la BD. Para Fase 10.4 cubre exclusivamente vencimientos de
documentos.

Estrategia de reconciliación (por usuario, por kind):
  1. Calcular qué documentos DEBERÍAN tener una notificación viva ahora.
  2. Comparar con las que ya hay en la tabla (kind + related_document_id).
  3. Crear las que faltan.
  4. Actualizar (title/body/severity/triggered_at) las que ya existen — el
     mensaje cambia con los días: "vence en 12 días" → "vence en 11 días".
  5. Eliminar las obsoletas (ej. el usuario renovó el SOAT y la nueva
     fecha está fuera de la ventana).

El UNIQUE PARCIAL `uq_notifications_user_kind_doc_alive` garantiza que no
podamos crear duplicados. Si el usuario descarta (`dismissed`) una notif,
queda archivada y NO se recrea en las pasadas siguientes; solo vuelve si el
documento se edita después de descartarla (ej. nueva fecha) o si cambia de
kind (el "por vencer" descartado no tapa el "vencido").

Convenciones de copy:
  - Para "expiring soon" usamos severidad WARN (ámbar).
  - Para "expired" usamos ERROR (rojo).
  - Los títulos son cortos para caber en una card.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Iterable

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import SessionLocal
from bovapp.models import (
    Bus,
    Document,
    DocumentBus,
    DocumentScope,
    Notification,
    NotificationKind,
    NotificationSeverity,
)
from bovapp.services.timezone import today_lima

logger = logging.getLogger(__name__)

# Ventana en días: documentos que vencen dentro de esta cantidad disparan
# notificación EXPIRING_SOON. Más allá de eso, no notificamos (todavía).
# 45 días (~6 semanas) para que el dueño vea los vencimientos con MUCHA
# anticipación y no ande el mismo día pendiente de renovar SOAT/RT.
EXPIRING_SOON_WINDOW_DAYS = 45


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _format_bus_label(doc: Document, buses_by_id: dict[int, Bus]) -> str | None:
    """Devuelve 'k1r', 'k1r y p2r', 'toda la flota', etc. — para el body de la
    notificación. None si el doc no tiene buses asociados."""
    if doc.scope == DocumentScope.TODOS_LOS_BUSES:
        return "toda la flota"
    if doc.scope == DocumentScope.UN_BUS and doc.bus_id is not None:
        b = buses_by_id.get(doc.bus_id)
        return b.alias if b else f"bus #{doc.bus_id}"
    if doc.scope == DocumentScope.VARIOS_BUSES and doc.bus_links:
        aliases = [
            buses_by_id[bl.bus_id].alias
            for bl in doc.bus_links
            if bl.bus_id in buses_by_id
        ]
        if not aliases:
            return None
        if len(aliases) == 1:
            return aliases[0]
        if len(aliases) == 2:
            return f"{aliases[0]} y {aliases[1]}"
        return f"{', '.join(aliases[:-1])} y {aliases[-1]}"
    return None


def _format_es_date(d: date) -> str:
    """Formatea una fecha en español natural: '15 de agosto de 2026'."""
    meses = (
        "enero", "febrero", "marzo", "abril", "mayo", "junio",
        "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
    )
    return f"{d.day} de {meses[d.month - 1]} de {d.year}"


def _build_notification_payload(
    doc: Document, today: date, buses_by_id: dict[int, Bus]
) -> tuple[NotificationKind, NotificationSeverity, str, str] | None:
    """Calcula qué notificación corresponde a este documento (o None si no
    corresponde ninguna). Devuelve (kind, severity, title, body).

    Reglas:
      - Sin fecha de vencimiento → no notifica (no hay nada que avisar).
      - Vence en el pasado → DOCUMENT_EXPIRED (error, rojo).
      - Vence en [hoy, hoy+45d] → DOCUMENT_EXPIRING_SOON (warn, ámbar).
      - Vence después → no notifica.
    """
    if doc.fecha_vencimiento is None:
        return None

    delta = (doc.fecha_vencimiento - today).days
    bus_label = _format_bus_label(doc, buses_by_id)
    bus_suffix = f" ({bus_label})" if bus_label else ""
    fecha_es = _format_es_date(doc.fecha_vencimiento)

    if delta < 0:
        # Ya vencido
        abs_days = abs(delta)
        days_label = "ayer" if abs_days == 1 else f"hace {abs_days} días"
        return (
            NotificationKind.DOCUMENT_EXPIRED,
            NotificationSeverity.ERROR,
            f"{doc.name}{bus_suffix} venció {days_label}",
            (
                f"Tu documento {doc.name!r}{bus_suffix} venció el {fecha_es}. "
                "Conviene renovarlo cuanto antes para evitar multas o problemas."
            ),
        )

    if delta <= EXPIRING_SOON_WINDOW_DAYS:
        if delta == 0:
            when = "hoy"
        elif delta == 1:
            when = "mañana"
        else:
            when = f"en {delta} días"
        return (
            NotificationKind.DOCUMENT_EXPIRING_SOON,
            NotificationSeverity.WARN,
            f"{doc.name}{bus_suffix} vence {when}",
            (
                f"Tu documento {doc.name!r}{bus_suffix} vence el {fecha_es}. "
                "Recuerda renovarlo a tiempo."
            ),
        )

    return None


async def reconcile_user_notifications(
    db: AsyncSession, user_id, today: date | None = None
) -> dict[str, int]:
    """Reconcilia las notificaciones de UN usuario contra el estado actual.

    Devuelve un dict con counts: `created`, `updated`, `deleted` — útil para
    logs y testing.
    """
    today = today or today_lima()
    stats = {"created": 0, "updated": 0, "deleted": 0}

    # Map de buses para enriquecer body
    buses = (
        await db.execute(select(Bus).where(Bus.user_id == user_id))
    ).scalars().all()
    buses_by_id = {b.id: b for b in buses}

    # 1. Documentos con fecha_vencimiento dentro de la ventana ampliada
    # (vencidos o por vencer en ≤EXPIRING_SOON_WINDOW_DAYS días), con sus
    # bus_links precargados (para varios_buses).
    upper = today + timedelta(days=EXPIRING_SOON_WINDOW_DAYS)
    from sqlalchemy.orm import selectinload
    docs = (
        await db.execute(
            select(Document)
            .where(
                Document.user_id == user_id,
                Document.fecha_vencimiento.is_not(None),
                Document.fecha_vencimiento <= upper,
            )
            .options(selectinload(Document.bus_links))
        )
    ).scalars().all()

    # Build desired set: (kind, doc_id) → (severity, title, body, fecha_venc)
    desired: dict[tuple[NotificationKind, int], tuple[NotificationSeverity, str, str]] = {}
    for d in docs:
        payload = _build_notification_payload(d, today, buses_by_id)
        if payload is None:
            continue
        kind, sev, title, body = payload
        desired[(kind, d.id)] = (sev, title, body)

    # 2. Notifs vivas existentes para los kinds que manejamos
    managed_kinds: Iterable[NotificationKind] = (
        NotificationKind.DOCUMENT_EXPIRING_SOON,
        NotificationKind.DOCUMENT_EXPIRED,
    )
    existing = (
        await db.execute(
            select(Notification).where(
                Notification.user_id == user_id,
                Notification.kind.in_(managed_kinds),
                Notification.dismissed_at.is_(None),
                Notification.related_document_id.is_not(None),
            )
        )
    ).scalars().all()
    existing_by_key = {
        (n.kind, n.related_document_id): n for n in existing
    }

    # Avisos que el usuario DESCARTÓ: no los volvemos a crear en la próxima
    # pasada (antes reaparecían a las pocas horas). Solo vuelven si el
    # documento se editó DESPUÉS de descartarlo (ej. le cambió la fecha) o si
    # cambia de kind (el "por vencer" descartado no tapa el "vencido").
    dismissed_rows = (
        await db.execute(
            select(
                Notification.kind,
                Notification.related_document_id,
                func.max(Notification.dismissed_at),
            )
            .where(
                Notification.user_id == user_id,
                Notification.kind.in_(managed_kinds),
                Notification.dismissed_at.is_not(None),
                Notification.related_document_id.is_not(None),
            )
            .group_by(Notification.kind, Notification.related_document_id)
        )
    ).all()
    dismissed_at_by_key = {(k, doc_id): ts for k, doc_id, ts in dismissed_rows}
    docs_by_id = {d.id: d for d in docs}

    now = _utc_now()

    # 3. Crear / actualizar
    for key, (sev, title, body) in desired.items():
        cur = existing_by_key.get(key)
        if cur is None:
            kind, doc_id = key
            dismissed_at = dismissed_at_by_key.get(key)
            doc_updated = docs_by_id[doc_id].updated_at
            if dismissed_at is not None and (
                doc_updated is None or doc_updated <= dismissed_at
            ):
                continue
            db.add(
                Notification(
                    user_id=user_id,
                    kind=kind,
                    severity=sev,
                    title=title,
                    body=body,
                    related_document_id=doc_id,
                    triggered_at=now,
                )
            )
            stats["created"] += 1
        else:
            # Actualizar solo si cambió algo material (días restantes cambian
            # cada día, así que el title casi siempre cambia).
            changed = (
                cur.severity != sev
                or cur.title != title
                or cur.body != body
            )
            if changed:
                cur.severity = sev
                cur.title = title
                cur.body = body
                cur.triggered_at = now
                stats["updated"] += 1

    # 4. Eliminar las que ya no corresponden (ej. el doc se renovó)
    for key, notif in existing_by_key.items():
        if key not in desired:
            await db.delete(notif)
            stats["deleted"] += 1

    await db.commit()
    return stats


async def reconcile_all_users(db: AsyncSession) -> dict[str, int]:
    """Corre la reconciliación para todos los usuarios. Devuelve totales.

    También aprovecha la pasada periódica para intentar auto-extraer fechas
    de vencimiento con LLM (Fase 10.4.5) en docs sin fecha — cubre los que
    el usuario subió antes de que existiera la feature, o los que el LLM
    no encontró al primer intento. Se limita a `max_docs_per_user` para no
    quemar tokens si el user tiene cientos de docs sin fecha.
    """
    from bovapp.models import User
    from bovapp.services.document_expiry_extractor import auto_extract_for_user

    users = (await db.execute(select(User))).scalars().all()
    totals = {
        "users": len(users),
        "created": 0,
        "updated": 0,
        "deleted": 0,
        "auto_expiry_set": 0,
    }
    for u in users:
        try:
            # 1. Auto-extract de fechas faltantes. Si hay éxito, el siguiente
            #    reconcile creará las notifs correspondientes.
            extract_stats = await auto_extract_for_user(db, u.id, max_docs=10)
            totals["auto_expiry_set"] += extract_stats.get("set", 0)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Auto-expiry batch falló para user %s: %s", u.id, exc
            )

        try:
            stats = await reconcile_user_notifications(db, u.id)
            for k in ("created", "updated", "deleted"):
                totals[k] += stats[k]
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Falló reconciliación de notificaciones para user %s: %s",
                u.id, exc,
            )
    return totals


async def notifications_scheduler_loop(interval_hours: int = 6) -> None:
    """Loop background. Corre una vez al startup y después cada
    `interval_hours` horas. Tolera fallos (loggea y sigue)."""
    interval_seconds = max(60, interval_hours * 3600)
    while True:
        try:
            async with SessionLocal() as db:
                totals = await reconcile_all_users(db)
            if any(totals[k] for k in ("created", "updated", "deleted")):
                logger.info(
                    "Notificaciones reconciliadas: users=%d created=%d "
                    "updated=%d deleted=%d",
                    totals["users"], totals["created"],
                    totals["updated"], totals["deleted"],
                )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "Falla en el scheduler de notificaciones: %s", exc
            )
        await asyncio.sleep(interval_seconds)
