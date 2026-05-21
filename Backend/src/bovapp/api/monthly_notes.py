from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, MonthlyNote, User
from bovapp.schemas.monthly_note import MonthlyNoteRead, MonthlyNoteUpsert
from bovapp.services.auth import get_current_user, require_csrf

router = APIRouter()


@router.get("", response_model=MonthlyNoteRead | None)
async def get_monthly_note(
    current_user: Annotated[User, Depends(get_current_user)],
    bus_id: int = Query(..., gt=0),
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: AsyncSession = Depends(get_db),
) -> MonthlyNote | None:
    result = await db.execute(
        select(MonthlyNote)
        .where(MonthlyNote.user_id == current_user.id)
        .where(MonthlyNote.bus_id == bus_id)
        .where(MonthlyNote.year == year)
        .where(MonthlyNote.month == month)
    )
    return result.scalar_one_or_none()


@router.put(
    "",
    response_model=MonthlyNoteRead,
    dependencies=[Depends(require_csrf)],
)
async def upsert_monthly_note(
    payload: MonthlyNoteUpsert,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> MonthlyNote:
    bus = await db.get(Bus, payload.bus_id)
    if bus is None or bus.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")

    result = await db.execute(
        select(MonthlyNote)
        .where(MonthlyNote.user_id == current_user.id)
        .where(MonthlyNote.bus_id == payload.bus_id)
        .where(MonthlyNote.year == payload.year)
        .where(MonthlyNote.month == payload.month)
    )
    existing = result.scalar_one_or_none()

    if existing is not None:
        existing.contenido = payload.contenido
        await db.commit()
        await db.refresh(existing)
        return existing

    note = MonthlyNote(user_id=current_user.id, **payload.model_dump())
    db.add(note)
    await db.commit()
    await db.refresh(note)
    return note
