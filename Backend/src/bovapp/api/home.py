"""Endpoint del HomeScreen de la app móvil (Fase B4.A).

`GET /api/home/snapshot` devuelve en una sola request:
  - El estado de cada bus para HOY (worked / not_worked / no_record + tarifa).
  - Las últimas N actividades del usuario (gastos, ingresos, días marcados),
    ordenadas por fecha de creación descendente.

Diseñado para minimizar roundtrips desde el cel — UNA sola llamada en vez
de 3 (buses + records + expenses + extras).
"""
from datetime import date, datetime, timezone
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, DailyRecord, Expense, ExtraIncome, Tarifa, User
from bovapp.schemas.home import (
    BusTodayDto,
    HomeSnapshotDto,
    RecentActivityDto,
)
from bovapp.services.auth import get_current_user

router = APIRouter()

# TZ en la que opera el negocio (Perú = UTC-5, sin DST). Usamos esto para
# calcular "hoy" del lado del backend, así el cel del usuario y el server
# coinciden aunque el cel esté en otro huso.
LIMA_TZ = ZoneInfo("America/Lima")

# Cuántas actividades máximo devolver. Suficiente para llenar la lista visible
# sin scroll inicial. Si en el futuro hace falta paginación, agregar `cursor`.
DEFAULT_ACTIVITY_LIMIT = 10


@router.get("/snapshot", response_model=HomeSnapshotDto)
async def get_home_snapshot(
    current_user: Annotated[User, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
    limit: int = Query(
        DEFAULT_ACTIVITY_LIMIT,
        ge=1,
        le=50,
        description="Máximo de actividades recientes a devolver",
    ),
) -> HomeSnapshotDto:
    """Snapshot único para el HomeScreen — buses del día + actividad reciente."""
    today = datetime.now(LIMA_TZ).date()

    # ─── 1) Buses del usuario ──────────────────────────────────────────────
    buses_q = await db.execute(
        select(Bus).where(Bus.user_id == current_user.id).order_by(Bus.id)
    )
    buses = list(buses_q.scalars().all())
    buses_by_id = {b.id: b for b in buses}

    if not buses:
        # User sin buses todavía — devolvemos un snapshot vacío válido.
        return HomeSnapshotDto(today=today, buses_today=[], recent_activity=[])

    # ─── 2) Records de HOY (uno por bus, único) ─────────────────────────────
    records_q = await db.execute(
        select(DailyRecord)
        .where(DailyRecord.user_id == current_user.id)
        .where(DailyRecord.fecha == today)
    )
    records_today_by_bus = {r.bus_id: r for r in records_q.scalars().all()}

    # ─── 3) Tarifas vigentes HOY (una por bus) ─────────────────────────────
    # `valor` = monto por día trabajado.
    tarifas_q = await db.execute(
        select(Tarifa)
        .where(Tarifa.user_id == current_user.id)
        .where(Tarifa.fecha_inicio <= today)
        .where(or_(Tarifa.fecha_fin.is_(None), Tarifa.fecha_fin >= today))
        .order_by(Tarifa.fecha_inicio.desc())
    )
    # Si hay varias vigentes para un mismo bus (no debería pasar pero defensivo),
    # nos quedamos con la primera (la más reciente por ORDER BY).
    tarifa_by_bus: dict[int, Tarifa] = {}
    for t in tarifas_q.scalars().all():
        tarifa_by_bus.setdefault(t.bus_id, t)

    # ─── 4) Armar `buses_today` ────────────────────────────────────────────
    buses_today: list[BusTodayDto] = []
    for bus in buses:
        record = records_today_by_bus.get(bus.id)
        if record is None:
            status_val = "no_record"
            tarifa_val = None
            note = None
        elif record.trabajado:
            status_val = "worked"
            tarifa_obj = tarifa_by_bus.get(bus.id)
            tarifa_val = tarifa_obj.valor if tarifa_obj else None
            note = record.notas
        else:
            status_val = "not_worked"
            tarifa_val = None
            note = record.notas

        buses_today.append(
            BusTodayDto(
                bus_id=bus.id,
                alias=bus.alias,
                placa=bus.placa,
                status=status_val,
                tarifa=tarifa_val,
                note=note,
            )
        )

    # ─── 5) Actividad reciente ─────────────────────────────────────────────
    # Estrategia: traemos los últimos N de CADA tipo (records, expenses,
    # extras), los mergeamos en memoria por `created_at`, y nos quedamos
    # con los top N. Como `limit` <= 50, esto es ~150 filas en el peor caso
    # — perfectamente cacheable y rápido.

    records_recent_q = await db.execute(
        select(DailyRecord)
        .where(DailyRecord.user_id == current_user.id)
        .order_by(DailyRecord.created_at.desc())
        .limit(limit)
    )
    expenses_recent_q = await db.execute(
        select(Expense)
        .where(Expense.user_id == current_user.id)
        .order_by(Expense.created_at.desc())
        .limit(limit)
    )
    extras_recent_q = await db.execute(
        select(ExtraIncome)
        .where(ExtraIncome.user_id == current_user.id)
        .order_by(ExtraIncome.created_at.desc())
        .limit(limit)
    )

    activities: list[RecentActivityDto] = []

    for r in records_recent_q.scalars().all():
        bus = buses_by_id.get(r.bus_id)
        bus_alias = bus.alias if bus else None
        if r.trabajado:
            kind: str = "day_worked"
            desc = f"{bus_alias or 'Bus'} trabajó"
        else:
            kind = "day_not_worked"
            desc = f"{bus_alias or 'Bus'} marcado como no trabajó"
        activities.append(
            RecentActivityDto(
                kind=kind,  # type: ignore[arg-type]
                description=desc,
                bus_alias=bus_alias,
                amount=None,
                category=None,
                occurred_at=_ensure_utc(r.created_at),
            )
        )

    for e in expenses_recent_q.scalars().all():
        bus = buses_by_id.get(e.bus_id) if e.bus_id else None
        activities.append(
            RecentActivityDto(
                kind="expense",
                description=e.descripcion,
                bus_alias=bus.alias if bus else None,
                amount=e.monto,
                category=(e.categoria.value if e.categoria else None),
                occurred_at=_ensure_utc(e.created_at),
            )
        )

    for ei in extras_recent_q.scalars().all():
        bus = buses_by_id.get(ei.bus_id)
        activities.append(
            RecentActivityDto(
                kind="income",
                description=ei.descripcion,
                bus_alias=bus.alias if bus else None,
                amount=ei.monto,
                category=None,
                occurred_at=_ensure_utc(ei.created_at),
            )
        )

    activities.sort(key=lambda a: a.occurred_at, reverse=True)
    recent_activity = activities[:limit]

    return HomeSnapshotDto(
        today=today,
        buses_today=buses_today,
        recent_activity=recent_activity,
    )


def _ensure_utc(dt: datetime) -> datetime:
    """Garantiza que el datetime tiene tzinfo. Postgres timestamptz devuelve
    aware, pero por defensiva si viene naive lo tratamos como UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt
