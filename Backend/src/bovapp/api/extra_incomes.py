from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, ExtraIncome
from bovapp.schemas.extra_income import ExtraIncomeCreate, ExtraIncomeRead, ExtraIncomeUpdate

router = APIRouter()


@router.get("", response_model=list[ExtraIncomeRead])
async def list_extra_incomes(
    bus_id: int | None = Query(None),
    desde: date | None = Query(None),
    hasta: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> list[ExtraIncome]:
    stmt = select(ExtraIncome).order_by(ExtraIncome.fecha.desc(), ExtraIncome.id.desc())
    if bus_id is not None:
        stmt = stmt.where(ExtraIncome.bus_id == bus_id)
    if desde is not None:
        stmt = stmt.where(ExtraIncome.fecha >= desde)
    if hasta is not None:
        stmt = stmt.where(ExtraIncome.fecha <= hasta)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.post("", response_model=ExtraIncomeRead, status_code=status.HTTP_201_CREATED)
async def create_extra_income(
    payload: ExtraIncomeCreate, db: AsyncSession = Depends(get_db)
) -> ExtraIncome:
    bus = await db.get(Bus, payload.bus_id)
    if bus is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    extra = ExtraIncome(**payload.model_dump())
    db.add(extra)
    await db.commit()
    await db.refresh(extra)
    return extra


@router.get("/{extra_id}", response_model=ExtraIncomeRead)
async def get_extra_income(extra_id: int, db: AsyncSession = Depends(get_db)) -> ExtraIncome:
    extra = await db.get(ExtraIncome, extra_id)
    if extra is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingreso extra no encontrado")
    return extra


@router.patch("/{extra_id}", response_model=ExtraIncomeRead)
async def update_extra_income(
    extra_id: int, payload: ExtraIncomeUpdate, db: AsyncSession = Depends(get_db)
) -> ExtraIncome:
    extra = await db.get(ExtraIncome, extra_id)
    if extra is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingreso extra no encontrado")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(extra, field, value)
    await db.commit()
    await db.refresh(extra)
    return extra


@router.delete("/{extra_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_extra_income(extra_id: int, db: AsyncSession = Depends(get_db)) -> None:
    extra = await db.get(ExtraIncome, extra_id)
    if extra is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingreso extra no encontrado")
    await db.delete(extra)
    await db.commit()
