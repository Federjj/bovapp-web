from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, User
from bovapp.schemas.bus import BusCreate, BusRead, BusUpdate
from bovapp.services.auth import get_current_user, require_csrf

router = APIRouter()

# Paleta compartida con la migration `c3d5e7f9a2b4_add_bus_color`. Si
# cambian estos valores, actualizar también la migration y la constante
# del frontend (Frontend/src/constants/busColors.ts). El auto-asign usa
# el count de buses del user como índice → primer bus rojo, segundo
# naranja, etc.
BUS_COLOR_PALETTE = [
    "#EF4444",  # rojo
    "#F97316",  # naranja
    "#EAB308",  # amarillo
    "#22C55E",  # verde
    "#06B6D4",  # cyan
    "#3B82F6",  # azul
    "#A855F7",  # morado
    "#EC4899",  # rosa
]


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
    data = payload.model_dump()
    # Auto-asignar color de la paleta si el user no eligió uno. Índice =
    # count actual de buses del user → rota cíclicamente cada 8.
    if data.get("color") is None:
        count = await db.scalar(
            select(func.count())
            .select_from(Bus)
            .where(Bus.user_id == current_user.id)
        )
        data["color"] = BUS_COLOR_PALETTE[(count or 0) % len(BUS_COLOR_PALETTE)]
    bus = Bus(user_id=current_user.id, **data)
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
