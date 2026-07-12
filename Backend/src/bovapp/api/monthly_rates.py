from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, MonthlyRate, User
from bovapp.schemas.monthly_rate import MonthlyRateRead, MonthlyRateUpsert
from bovapp.services.auth import get_current_user, require_csrf

router = APIRouter()


@router.get("", response_model=MonthlyRateRead | None)
async def get_monthly_rate(
    current_user: Annotated[User, Depends(get_current_user)],
    bus_id: int = Query(..., gt=0),
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: AsyncSession = Depends(get_db),
) -> MonthlyRate | None:
    """Devuelve la tarifa oficial fijada para (bus, año, mes). Si no hay
    una fijada explícitamente, devuelve null y el caller cae al fallback
    (tarifa vigente al fin del mes).
    """
    result = await db.execute(
        select(MonthlyRate)
        .where(MonthlyRate.user_id == current_user.id)
        .where(MonthlyRate.bus_id == bus_id)
        .where(MonthlyRate.year == year)
        .where(MonthlyRate.month == month)
    )
    return result.scalar_one_or_none()


@router.put(
    "",
    response_model=MonthlyRateRead,
    dependencies=[Depends(require_csrf)],
)
async def upsert_monthly_rate(
    payload: MonthlyRateUpsert,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> MonthlyRate:
    """Fija (o actualiza) la tarifa oficial del mes. Idempotente por la
    unique constraint (bus_id, year, month).
    """
    bus = await db.get(Bus, payload.bus_id)
    if bus is None or bus.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")

    result = await db.execute(
        select(MonthlyRate)
        .where(MonthlyRate.user_id == current_user.id)
        .where(MonthlyRate.bus_id == payload.bus_id)
        .where(MonthlyRate.year == payload.year)
        .where(MonthlyRate.month == payload.month)
    )
    existing = result.scalar_one_or_none()

    if existing is not None:
        existing.valor = payload.valor
        await db.commit()
        await db.refresh(existing)
        return existing

    rate = MonthlyRate(user_id=current_user.id, **payload.model_dump())
    db.add(rate)
    await db.commit()
    await db.refresh(rate)
    return rate


@router.delete(
    "",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_monthly_rate(
    current_user: Annotated[User, Depends(get_current_user)],
    bus_id: int = Query(..., gt=0),
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Borra la tarifa oficial del mes. Después de esto, el sistema
    vuelve al fallback (vigente al fin del mes) para ese (bus, mes)
    hasta que el user la fije de nuevo.
    """
    result = await db.execute(
        select(MonthlyRate)
        .where(MonthlyRate.user_id == current_user.id)
        .where(MonthlyRate.bus_id == bus_id)
        .where(MonthlyRate.year == year)
        .where(MonthlyRate.month == month)
    )
    rate = result.scalar_one_or_none()
    if rate is None:
        return
    await db.delete(rate)
    await db.commit()
