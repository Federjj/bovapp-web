"""API REST para notifications (Fase 10.4).

Endpoints:
  - GET    /api/notifications                → lista (filtros: unread, kind)
  - GET    /api/notifications/counts         → contadores para el badge
  - POST   /api/notifications/{id}/seen      → marca como vista
  - POST   /api/notifications/mark-all-seen  → marca todas
  - DELETE /api/notifications/{id}           → dismiss (archiva, no borra)
  - POST   /api/notifications/reconcile      → fuerza reconciliación ya
    (útil para pruebas y para refrescar después de subir un doc).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import (
    Document,
    Notification,
    NotificationKind,
    User,
)
from bovapp.schemas.notification import NotificationCounts, NotificationRead
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.notifications_scheduler import reconcile_user_notifications

router = APIRouter()


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


async def _to_read(
    notif: Notification, doc_names: dict[int, str]
) -> NotificationRead:
    out = NotificationRead.model_validate(notif)
    if notif.related_document_id is not None:
        out.related_document_name = doc_names.get(notif.related_document_id)
    return out


@router.get("", response_model=list[NotificationRead])
async def list_notifications(
    current_user: Annotated[User, Depends(get_current_user)],
    unread_only: bool = Query(
        False, description="Solo no leídas (seen_at IS NULL)"
    ),
    include_dismissed: bool = Query(
        False, description="Incluir las descartadas (archivadas)"
    ),
    kind: NotificationKind | None = Query(
        None, description="Filtrar por tipo"
    ),
    limit: int = Query(100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
) -> list[NotificationRead]:
    """Lista notificaciones del usuario actual.

    Por defecto excluye las descartadas (`dismissed_at IS NOT NULL`); pasá
    `include_dismissed=true` para incluirlas (vista de archivo).
    """
    conditions = [Notification.user_id == current_user.id]
    if not include_dismissed:
        conditions.append(Notification.dismissed_at.is_(None))
    if unread_only:
        conditions.append(Notification.seen_at.is_(None))
    if kind is not None:
        conditions.append(Notification.kind == kind)

    # Orden: severidad descendente (ERROR primero) → triggered_at descendente.
    # Postgres ordena enums por su orden de definición, así que usamos un
    # CASE explícito para asegurar ERROR > WARN > INFO.
    from sqlalchemy import case
    sev_order = case(
        (Notification.severity == "ERROR", 0),
        (Notification.severity == "WARN", 1),
        (Notification.severity == "INFO", 2),
        else_=3,
    )

    notifs = (
        await db.execute(
            select(Notification)
            .where(*conditions)
            .order_by(sev_order, Notification.triggered_at.desc())
            .limit(limit)
        )
    ).scalars().all()

    # Enrich con nombre del doc relacionado (una sola query)
    doc_ids = {n.related_document_id for n in notifs if n.related_document_id}
    doc_names: dict[int, str] = {}
    if doc_ids:
        rows = (
            await db.execute(
                select(Document.id, Document.name).where(Document.id.in_(doc_ids))
            )
        ).all()
        doc_names = {r[0]: r[1] for r in rows}

    return [await _to_read(n, doc_names) for n in notifs]


@router.get("/counts", response_model=NotificationCounts)
async def get_counts(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> NotificationCounts:
    """Devuelve `total` (vivas — no descartadas) y `unread` (sin ver) — para el
    badge del sidebar. Cacheable cada 60s en el frontend."""
    base_filter = and_(
        Notification.user_id == current_user.id,
        Notification.dismissed_at.is_(None),
    )
    total = (
        await db.execute(
            select(func.count(Notification.id)).where(base_filter)
        )
    ).scalar_one()
    unread = (
        await db.execute(
            select(func.count(Notification.id)).where(
                base_filter, Notification.seen_at.is_(None)
            )
        )
    ).scalar_one()
    return NotificationCounts(total=total, unread=unread)


@router.post(
    "/{notification_id}/seen",
    response_model=NotificationRead,
    dependencies=[Depends(require_csrf)],
)
async def mark_seen(
    notification_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> NotificationRead:
    """Marca una notificación como vista (`seen_at = now`)."""
    notif = await db.get(Notification, notification_id)
    if notif is None or notif.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notificación no encontrada")
    if notif.seen_at is None:
        notif.seen_at = _utc_now()
        await db.commit()
        await db.refresh(notif)
    doc_names: dict[int, str] = {}
    if notif.related_document_id is not None:
        doc = await db.get(Document, notif.related_document_id)
        if doc is not None:
            doc_names[doc.id] = doc.name
    return await _to_read(notif, doc_names)


@router.post(
    "/mark-all-seen",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def mark_all_seen(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    """Marca todas las notificaciones vivas y no leídas como vistas."""
    await db.execute(
        update(Notification)
        .where(
            Notification.user_id == current_user.id,
            Notification.seen_at.is_(None),
            Notification.dismissed_at.is_(None),
        )
        .values(seen_at=_utc_now())
    )
    await db.commit()


@router.delete(
    "/{notification_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def dismiss_notification(
    notification_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    """Descarta (archiva) la notificación. NO la borra — queda en BD con
    `dismissed_at` seteado, para historial. El scheduler la ignora en
    futuras pasadas, pero si vuelve a aparecer el trigger (ej. el doc se
    renueva y luego vuelve a vencer), se crea una nueva."""
    notif = await db.get(Notification, notification_id)
    if notif is None or notif.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notificación no encontrada")
    if notif.dismissed_at is None:
        notif.dismissed_at = _utc_now()
        await db.commit()


@router.post(
    "/reconcile",
    dependencies=[Depends(require_csrf)],
)
async def force_reconcile(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Fuerza una pasada del reconciler para el usuario actual. Útil después
    de subir o editar documentos (para que el badge refresque sin esperar al
    próximo tick del scheduler)."""
    stats = await reconcile_user_notifications(db, current_user.id)
    return {"ok": True, **stats}
