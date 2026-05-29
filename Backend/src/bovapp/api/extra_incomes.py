from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, ExtraIncome, User
from bovapp.schemas.extra_income import ExtraIncomeCreate, ExtraIncomeRead, ExtraIncomeUpdate
from bovapp.services.auth import get_current_user, require_csrf

router = APIRouter()


@router.get("", response_model=list[ExtraIncomeRead])
async def list_extra_incomes(
    current_user: Annotated[User, Depends(get_current_user)],
    bus_id: int | None = Query(None),
    desde: date | None = Query(None),
    hasta: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> list[ExtraIncome]:
    stmt = (
        select(ExtraIncome)
        .where(ExtraIncome.user_id == current_user.id)
        .order_by(ExtraIncome.fecha.desc(), ExtraIncome.id.desc())
    )
    if bus_id is not None:
        stmt = stmt.where(ExtraIncome.bus_id == bus_id)
    if desde is not None:
        stmt = stmt.where(ExtraIncome.fecha >= desde)
    if hasta is not None:
        stmt = stmt.where(ExtraIncome.fecha <= hasta)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.post(
    "",
    response_model=ExtraIncomeRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def create_extra_income(
    payload: ExtraIncomeCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> ExtraIncome:
    bus = await db.get(Bus, payload.bus_id)
    if bus is None or bus.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    extra = ExtraIncome(user_id=current_user.id, **payload.model_dump())
    db.add(extra)
    await db.commit()
    await db.refresh(extra)
    return extra


@router.get("/{extra_id}", response_model=ExtraIncomeRead)
async def get_extra_income(
    extra_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> ExtraIncome:
    extra = await db.get(ExtraIncome, extra_id)
    if extra is None or extra.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingreso extra no encontrado")
    return extra


@router.patch(
    "/{extra_id}",
    response_model=ExtraIncomeRead,
    dependencies=[Depends(require_csrf)],
)
async def update_extra_income(
    extra_id: int,
    payload: ExtraIncomeUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> ExtraIncome:
    extra = await db.get(ExtraIncome, extra_id)
    if extra is None or extra.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingreso extra no encontrado")
    data = payload.model_dump(exclude_unset=True)
    # El bus de un ingreso es obligatorio: no permitimos ponerlo en null y, si
    # se cambia, validamos que pertenezca al usuario.
    if "bus_id" in data:
        if data["bus_id"] is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "El ingreso extra requiere un bus"
            )
        bus = await db.get(Bus, data["bus_id"])
        if bus is None or bus.user_id != current_user.id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    for field, value in data.items():
        setattr(extra, field, value)
    await db.commit()
    await db.refresh(extra)
    return extra


@router.delete(
    "/{extra_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_extra_income(
    extra_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    extra = await db.get(ExtraIncome, extra_id)
    if extra is None or extra.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ingreso extra no encontrado")
    await db.delete(extra)
    await db.commit()
