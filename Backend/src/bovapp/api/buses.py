from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, User
from bovapp.schemas.bus import BusCreate, BusRead, BusUpdate
from bovapp.services.auth import get_current_user, require_csrf

router = APIRouter()


@router.get("", response_model=list[BusRead])
async def list_buses(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> list[Bus]:
    result = await db.execute(
        select(Bus).where(Bus.user_id == current_user.id).order_by(Bus.id)
    )
    return list(result.scalars().all())


@router.post(
    "",
    response_model=BusRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def create_bus(
    payload: BusCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Bus:
    bus = Bus(user_id=current_user.id, **payload.model_dump())
    db.add(bus)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Placa o alias ya existe") from exc
    await db.refresh(bus)
    return bus


@router.get("/{bus_id}", response_model=BusRead)
async def get_bus(
    bus_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Bus:
    bus = await db.get(Bus, bus_id)
    if bus is None or bus.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    return bus


@router.patch(
    "/{bus_id}",
    response_model=BusRead,
    dependencies=[Depends(require_csrf)],
)
async def update_bus(
    bus_id: int,
    payload: BusUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> Bus:
    bus = await db.get(Bus, bus_id)
    if bus is None or bus.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(bus, field, value)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Placa o alias ya existe") from exc
    await db.refresh(bus)
    return bus


@router.delete(
    "/{bus_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_bus(
    bus_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
) -> None:
    bus = await db.get(Bus, bus_id)
    if bus is None or bus.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    await db.delete(bus)
    await db.commit()
