from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, User
from bovapp.schemas.payroll import PayrollWeek
from bovapp.services.auth import get_current_user
from bovapp.services.payroll import compute_week

router = APIRouter()


@router.get("/week", response_model=PayrollWeek)
async def get_payroll_week(
    current_user: Annotated[User, Depends(get_current_user)],
    bus_id: int = Query(..., gt=0),
    fecha: date = Query(..., description="Cualquier día de la semana lun–sáb a liquidar"),
    db: AsyncSession = Depends(get_db),
) -> PayrollWeek:
    """Liquidación del chofer para la semana lun–sáb que contiene `fecha`."""
    bus = await db.get(Bus, bus_id)
    if bus is None or bus.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")
    return await compute_week(db, current_user.id, bus, fecha)
