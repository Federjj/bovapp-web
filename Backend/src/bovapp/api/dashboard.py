import calendar as cal
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, DailyRecord, Expense, Tarifa
from bovapp.schemas.dashboard import DashboardBus, DashboardMonth, DashboardTotals

router = APIRouter()


@router.get("", response_model=DashboardMonth)
async def get_dashboard(
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: AsyncSession = Depends(get_db),
) -> DashboardMonth:
    last_day = cal.monthrange(year, month)[1]
    inicio = date(year, month, 1)
    fin = date(year, month, last_day)

    buses = list((await db.execute(select(Bus).order_by(Bus.id))).scalars().all())

    # Agregado de DailyRecord por bus: días trabajados/no trabajados + ingresos
    records_stmt = (
        select(
            DailyRecord.bus_id,
            func.sum(case((DailyRecord.trabajado.is_(True), 1), else_=0)).label("trabajados"),
            func.sum(case((DailyRecord.trabajado.is_(False), 1), else_=0)).label("no_trabajados"),
            func.coalesce(
                func.sum(
                    case(
                        (DailyRecord.trabajado.is_(True), Tarifa.valor),
                        else_=Decimal("0"),
                    )
                ),
                Decimal("0"),
            ).label("ingresos"),
        )
        .select_from(DailyRecord)
        .outerjoin(Tarifa, DailyRecord.tarifa_aplicada_id == Tarifa.id)
        .where(DailyRecord.fecha >= inicio)
        .where(DailyRecord.fecha <= fin)
        .group_by(DailyRecord.bus_id)
    )
    records_by_bus = {row.bus_id: row for row in (await db.execute(records_stmt)).all()}

    # Agregado de gastos por bus (solo los que tienen bus_id)
    expenses_stmt = (
        select(
            Expense.bus_id,
            func.coalesce(func.sum(Expense.monto), Decimal("0")).label("total"),
        )
        .where(Expense.fecha >= inicio)
        .where(Expense.fecha <= fin)
        .where(Expense.bus_id.is_not(None))
        .group_by(Expense.bus_id)
    )
    expenses_by_bus = {row.bus_id: row.total for row in (await db.execute(expenses_stmt)).all()}

    # Gastos generales (sin bus_id)
    general_q = await db.execute(
        select(func.coalesce(func.sum(Expense.monto), Decimal("0")))
        .where(Expense.fecha >= inicio)
        .where(Expense.fecha <= fin)
        .where(Expense.bus_id.is_(None))
    )
    gastos_generales: Decimal = general_q.scalar_one() or Decimal("0")

    bus_rows: list[DashboardBus] = []
    total_ingresos = Decimal("0")
    total_gastos_por_bus = Decimal("0")
    total_dias_trabajados = 0
    total_dias_no_trabajados = 0

    for bus in buses:
        rec = records_by_bus.get(bus.id)
        trabajados = int(rec.trabajados or 0) if rec else 0
        no_trabajados = int(rec.no_trabajados or 0) if rec else 0
        ingresos = Decimal(rec.ingresos or 0) if rec else Decimal("0")
        gastos = Decimal(expenses_by_bus.get(bus.id, 0))
        sin_registro = last_day - trabajados - no_trabajados

        bus_rows.append(
            DashboardBus(
                bus_id=bus.id,
                alias=bus.alias,
                placa=bus.placa,
                dias_trabajados=trabajados,
                dias_no_trabajados=no_trabajados,
                dias_sin_registro=sin_registro,
                ingresos=ingresos,
                total_gastos=gastos,
                ganancia_neta=ingresos - gastos,
            )
        )

        total_ingresos += ingresos
        total_gastos_por_bus += gastos
        total_dias_trabajados += trabajados
        total_dias_no_trabajados += no_trabajados

    total_gastos = total_gastos_por_bus + gastos_generales

    totals = DashboardTotals(
        ingresos=total_ingresos,
        gastos_por_bus=total_gastos_por_bus,
        gastos_generales=gastos_generales,
        total_gastos=total_gastos,
        ganancia_neta=total_ingresos - total_gastos,
        dias_trabajados=total_dias_trabajados,
        dias_no_trabajados=total_dias_no_trabajados,
    )

    return DashboardMonth(year=year, month=month, buses=bus_rows, totals=totals)
