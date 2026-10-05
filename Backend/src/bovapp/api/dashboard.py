import calendar as cal
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import case, extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import Bus, DailyRecord, Expense, ExtraIncome, Tarifa, User
from bovapp.models.expense import ExpenseScope
from bovapp.services.auth import get_current_user
from bovapp.services.expense_queries import (
    shared_shares_by_bus,
    shared_shares_by_category,
    shared_shares_by_month,
)
from bovapp.schemas.dashboard import (
    CajaChicaBusBreakdown,
    DashboardBus,
    DashboardCajaChica,
    DashboardCategoryBreakdown,
    DashboardInsight,
    DashboardProjection,
    DashboardRanking,
    DashboardSummary,
    DashboardTotals,
    DashboardTrend,
    DashboardYearOverYear,
    ProjectionPoint,
    TrendPoint,
    YoYMonthPoint,
)
from bovapp.services.timezone import today_lima

router = APIRouter()


def _parse_bus_ids(raw: str | None) -> list[int] | None:
    if raw is None or raw.strip() == "":
        return None
    try:
        return [int(x.strip()) for x in raw.split(",") if x.strip()]
    except ValueError as e:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "bus_ids debe ser CSV de enteros"
        ) from e


@router.get("", response_model=DashboardSummary)
async def get_dashboard(
    current_user: Annotated[User, Depends(get_current_user)],
    desde: date = Query(...),
    hasta: date = Query(...),
    bus_ids: str | None = Query(None, description="CSV de IDs de buses, omitir = todos"),
    db: AsyncSession = Depends(get_db),
) -> DashboardSummary:
    if hasta < desde:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "hasta debe ser >= desde"
        )

    parsed_bus_ids = _parse_bus_ids(bus_ids)

    bus_stmt = select(Bus).where(Bus.user_id == current_user.id).order_by(Bus.id)
    if parsed_bus_ids is not None:
        bus_stmt = bus_stmt.where(Bus.id.in_(parsed_bus_ids))
    buses = list((await db.execute(bus_stmt)).scalars().all())

    # Días en el rango (para sin_registro)
    days_in_range = (hasta - desde).days + 1

    # Records agregados por bus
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
        .where(DailyRecord.user_id == current_user.id)
        .where(DailyRecord.fecha >= desde)
        .where(DailyRecord.fecha <= hasta)
    )
    if parsed_bus_ids is not None:
        records_stmt = records_stmt.where(DailyRecord.bus_id.in_(parsed_bus_ids))
    records_stmt = records_stmt.group_by(DailyRecord.bus_id)
    records_by_bus = {row.bus_id: row for row in (await db.execute(records_stmt)).all()}

    # Ingresos extra por bus (se suman a la ganancia bruta)
    extras_stmt = (
        select(
            ExtraIncome.bus_id,
            func.coalesce(func.sum(ExtraIncome.monto), Decimal("0")).label("total"),
        )
        .where(ExtraIncome.user_id == current_user.id)
        .where(ExtraIncome.fecha >= desde)
        .where(ExtraIncome.fecha <= hasta)
    )
    if parsed_bus_ids is not None:
        extras_stmt = extras_stmt.where(ExtraIncome.bus_id.in_(parsed_bus_ids))
    extras_stmt = extras_stmt.group_by(ExtraIncome.bus_id)
    extras_by_bus = {
        row.bus_id: Decimal(row.total) for row in (await db.execute(extras_stmt)).all()
    }

    # Gastos por bus
    expenses_bus_stmt = (
        select(
            Expense.bus_id,
            func.coalesce(func.sum(Expense.monto), Decimal("0")).label("total"),
        )
        .where(Expense.user_id == current_user.id)
        .where(Expense.fecha >= desde)
        .where(Expense.fecha <= hasta)
        .where(Expense.bus_id.is_not(None))
    )
    if parsed_bus_ids is not None:
        expenses_bus_stmt = expenses_bus_stmt.where(Expense.bus_id.in_(parsed_bus_ids))
    expenses_bus_stmt = expenses_bus_stmt.group_by(Expense.bus_id)
    expenses_by_bus = {
        row.bus_id: Decimal(row.total)
        for row in (await db.execute(expenses_bus_stmt)).all()
    }

    # Sumar la PARTE de cada bus en gastos compartidos (Fase 9).
    shares_bus = await shared_shares_by_bus(
        db, user_id=current_user.id, desde=desde, hasta=hasta, bus_ids=parsed_bus_ids
    )
    for bid, amt in shares_bus.items():
        expenses_by_bus[bid] = expenses_by_bus.get(bid, Decimal("0")) + amt

    # Gastos generales = SOLO extracurriculares (sin bus). Los compartidos ya se
    # distribuyeron por bus arriba. Solo cuenta si no se filtra por bus_ids.
    if parsed_bus_ids is None:
        general_q = await db.execute(
            select(func.coalesce(func.sum(Expense.monto), Decimal("0")))
            .where(Expense.user_id == current_user.id)
            .where(Expense.fecha >= desde)
            .where(Expense.fecha <= hasta)
            .where(Expense.scope == ExpenseScope.EXTRACURRICULAR)
        )
        gastos_generales: Decimal = general_q.scalar_one() or Decimal("0")
    else:
        gastos_generales = Decimal("0")

    # Breakdown por categoría (de gastos en el rango, filtrados por bus_ids si aplica)
    cat_stmt = (
        select(
            Expense.categoria,
            func.coalesce(func.sum(Expense.monto), Decimal("0")).label("total"),
            func.count(Expense.id).label("count"),
        )
        .where(Expense.user_id == current_user.id)
        .where(Expense.fecha >= desde)
        .where(Expense.fecha <= hasta)
    )
    if parsed_bus_ids is not None:
        cat_stmt = cat_stmt.where(Expense.bus_id.in_(parsed_bus_ids))
    cat_stmt = cat_stmt.group_by(Expense.categoria)
    cat_dict: dict = {}
    for row in (await db.execute(cat_stmt)).all():
        cat_dict[row.categoria] = {"total": Decimal(row.total), "count": int(row.count)}
    # Si se filtra por bus, sumar la parte de los gastos compartidos por categoría
    # (sin filtro, el sum de todos los Expense.monto ya los contó una vez).
    if parsed_bus_ids is not None:
        cat_shares = await shared_shares_by_category(
            db,
            user_id=current_user.id,
            desde=desde,
            hasta=hasta,
            bus_ids=parsed_bus_ids,
        )
        for cat, (total, count) in cat_shares.items():
            bucket = cat_dict.setdefault(cat, {"total": Decimal("0"), "count": 0})
            bucket["total"] += total
            bucket["count"] += count
    expenses_by_category = [
        DashboardCategoryBreakdown(categoria=c, total=v["total"], count=v["count"])
        for c, v in sorted(
            cat_dict.items(), key=lambda kv: kv[1]["total"], reverse=True
        )
    ]

    # Armar filas por bus
    bus_rows: list[DashboardBus] = []
    total_ingresos = Decimal("0")
    total_gastos_por_bus = Decimal("0")
    total_dias_trabajados = 0
    total_dias_no_trabajados = 0

    for bus in buses:
        rec = records_by_bus.get(bus.id)
        trabajados = int(rec.trabajados or 0) if rec else 0
        no_trabajados = int(rec.no_trabajados or 0) if rec else 0
        ingresos_tarifa = Decimal(rec.ingresos or 0) if rec else Decimal("0")
        ingresos_extra = extras_by_bus.get(bus.id, Decimal("0"))
        ingresos = ingresos_tarifa + ingresos_extra  # bruto = tarifa + extras
        gastos = expenses_by_bus.get(bus.id, Decimal("0"))
        sin_registro = max(0, days_in_range - trabajados - no_trabajados)

        bus_rows.append(
            DashboardBus(
                bus_id=bus.id,
                alias=bus.alias,
                placa=bus.placa,
                dias_trabajados=trabajados,
                dias_no_trabajados=no_trabajados,
                dias_sin_registro=sin_registro,
                ganancia_bruta=ingresos,
                total_gastos=gastos,
                ganancia_liquida=ingresos - gastos,
            )
        )
        total_ingresos += ingresos
        total_gastos_por_bus += gastos
        total_dias_trabajados += trabajados
        total_dias_no_trabajados += no_trabajados

    total_gastos = total_gastos_por_bus + gastos_generales
    sin_registro_total = max(
        0, days_in_range * len(buses) - total_dias_trabajados - total_dias_no_trabajados
    )

    totals = DashboardTotals(
        ganancia_bruta=total_ingresos,
        gastos_por_bus=total_gastos_por_bus,
        gastos_generales=gastos_generales,
        total_gastos=total_gastos,
        ganancia_liquida=total_ingresos - total_gastos,
        dias_trabajados=total_dias_trabajados,
        dias_no_trabajados=total_dias_no_trabajados,
        dias_sin_registro=sin_registro_total,
    )

    # Ranking
    if bus_rows:
        most_worked = max(bus_rows, key=lambda b: b.dias_trabajados)
        least_worked = min(bus_rows, key=lambda b: b.dias_trabajados)
        most_profit = max(bus_rows, key=lambda b: b.ganancia_liquida)
        least_profit = min(bus_rows, key=lambda b: b.ganancia_liquida)
        ranking = DashboardRanking(
            most_worked_bus_id=most_worked.bus_id,
            least_worked_bus_id=least_worked.bus_id,
            most_profitable_bus_id=most_profit.bus_id,
            least_profitable_bus_id=least_profit.bus_id,
        )
    else:
        ranking = DashboardRanking(
            most_worked_bus_id=None,
            least_worked_bus_id=None,
            most_profitable_bus_id=None,
            least_profitable_bus_id=None,
        )

    return DashboardSummary(
        desde=desde,
        hasta=hasta,
        buses=bus_rows,
        totals=totals,
        expenses_by_category=expenses_by_category,
        ranking=ranking,
    )


@router.get("/trend", response_model=DashboardTrend)
async def get_trend(
    current_user: Annotated[User, Depends(get_current_user)],
    months: int = Query(12, ge=1, le=60),
    bus_ids: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> DashboardTrend:
    """Series mensuales de los últimos `months` meses (contando el actual)."""
    today = today_lima()
    # Inicio: primer día del mes (months-1) atrás
    start_month = today.month - (months - 1)
    start_year = today.year
    while start_month <= 0:
        start_month += 12
        start_year -= 1
    desde = date(start_year, start_month, 1)
    last_day_today = cal.monthrange(today.year, today.month)[1]
    hasta = date(today.year, today.month, last_day_today)

    parsed_bus_ids = _parse_bus_ids(bus_ids)

    # Ingresos y días trabajados por (year, month)
    records_stmt = (
        select(
            extract("year", DailyRecord.fecha).label("y"),
            extract("month", DailyRecord.fecha).label("m"),
            func.sum(case((DailyRecord.trabajado.is_(True), 1), else_=0)).label("trabajados"),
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
        .where(DailyRecord.user_id == current_user.id)
        .where(DailyRecord.fecha >= desde)
        .where(DailyRecord.fecha <= hasta)
    )
    if parsed_bus_ids is not None:
        records_stmt = records_stmt.where(DailyRecord.bus_id.in_(parsed_bus_ids))
    records_stmt = records_stmt.group_by("y", "m")
    rec_map = {
        (int(r.y), int(r.m)): (int(r.trabajados or 0), Decimal(r.ingresos or 0))
        for r in (await db.execute(records_stmt)).all()
    }

    # Gastos por (year, month)
    exp_stmt = (
        select(
            extract("year", Expense.fecha).label("y"),
            extract("month", Expense.fecha).label("m"),
            func.coalesce(func.sum(Expense.monto), Decimal("0")).label("total"),
        )
        .where(Expense.user_id == current_user.id)
        .where(Expense.fecha >= desde)
        .where(Expense.fecha <= hasta)
    )
    if parsed_bus_ids is not None:
        exp_stmt = exp_stmt.where(Expense.bus_id.in_(parsed_bus_ids))
    exp_stmt = exp_stmt.group_by("y", "m")
    exp_map = {
        (int(r.y), int(r.m)): Decimal(r.total) for r in (await db.execute(exp_stmt)).all()
    }
    # Si se filtra por bus, sumar la parte mensual de los gastos compartidos.
    if parsed_bus_ids is not None:
        sh = await shared_shares_by_month(
            db, user_id=current_user.id, desde=desde, hasta=hasta, bus_ids=parsed_bus_ids
        )
        for k, amt in sh.items():
            exp_map[k] = exp_map.get(k, Decimal("0")) + amt

    # Ingresos extra por (year, month) — se suman a la ganancia bruta
    extras_stmt = (
        select(
            extract("year", ExtraIncome.fecha).label("y"),
            extract("month", ExtraIncome.fecha).label("m"),
            func.coalesce(func.sum(ExtraIncome.monto), Decimal("0")).label("total"),
        )
        .where(ExtraIncome.user_id == current_user.id)
        .where(ExtraIncome.fecha >= desde)
        .where(ExtraIncome.fecha <= hasta)
    )
    if parsed_bus_ids is not None:
        extras_stmt = extras_stmt.where(ExtraIncome.bus_id.in_(parsed_bus_ids))
    extras_stmt = extras_stmt.group_by("y", "m")
    extras_map = {
        (int(r.y), int(r.m)): Decimal(r.total) for r in (await db.execute(extras_stmt)).all()
    }

    points: list[TrendPoint] = []
    y, m = start_year, start_month
    for _ in range(months):
        trabajados, ingresos_tarifa = rec_map.get((y, m), (0, Decimal("0")))
        extras = extras_map.get((y, m), Decimal("0"))
        ingresos = ingresos_tarifa + extras
        gastos = exp_map.get((y, m), Decimal("0"))
        points.append(
            TrendPoint(
                year=y,
                month=m,
                ganancia_bruta=ingresos,
                total_gastos=gastos,
                ganancia_liquida=ingresos - gastos,
                dias_trabajados=trabajados,
            )
        )
        m += 1
        if m > 12:
            m = 1
            y += 1

    return DashboardTrend(points=points)


# =========================================================
# Iter 2: proyecciones, caja chica, year-over-year
# =========================================================


def _shift_month(year: int, month: int, delta: int) -> tuple[int, int]:
    """Suma o resta meses a (year, month). Devuelve (year, month) normalizado."""
    total = year * 12 + (month - 1) + delta
    return total // 12, (total % 12) + 1


async def _monthly_totals(
    db: AsyncSession,
    desde: date,
    hasta: date,
    bus_ids: list[int] | None,
    *,
    user_id,
) -> dict[tuple[int, int], tuple[int, Decimal, Decimal]]:
    """Devuelve {(year, month): (dias_trabajados, ingresos_brutos, gastos)} para el rango.

    Los `ingresos_brutos` incluyen tarifa × días trabajados + ingresos extra.
    Filtra por `user_id` (obligatorio) para aislar datos entre usuarios.
    """
    records_stmt = (
        select(
            extract("year", DailyRecord.fecha).label("y"),
            extract("month", DailyRecord.fecha).label("m"),
            func.sum(case((DailyRecord.trabajado.is_(True), 1), else_=0)).label("trabajados"),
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
        .where(DailyRecord.user_id == user_id)
        .where(DailyRecord.fecha >= desde)
        .where(DailyRecord.fecha <= hasta)
    )
    if bus_ids is not None:
        records_stmt = records_stmt.where(DailyRecord.bus_id.in_(bus_ids))
    records_stmt = records_stmt.group_by("y", "m")
    rec_map = {
        (int(r.y), int(r.m)): (int(r.trabajados or 0), Decimal(r.ingresos or 0))
        for r in (await db.execute(records_stmt)).all()
    }

    exp_stmt = (
        select(
            extract("year", Expense.fecha).label("y"),
            extract("month", Expense.fecha).label("m"),
            func.coalesce(func.sum(Expense.monto), Decimal("0")).label("total"),
        )
        .where(Expense.user_id == user_id)
        .where(Expense.fecha >= desde)
        .where(Expense.fecha <= hasta)
    )
    if bus_ids is not None:
        exp_stmt = exp_stmt.where(Expense.bus_id.in_(bus_ids))
    exp_stmt = exp_stmt.group_by("y", "m")
    exp_map = {
        (int(r.y), int(r.m)): Decimal(r.total)
        for r in (await db.execute(exp_stmt)).all()
    }
    # Filtrado por bus: sumar la parte mensual de gastos compartidos (Fase 9).
    if bus_ids is not None:
        sh = await shared_shares_by_month(
            db, user_id=user_id, desde=desde, hasta=hasta, bus_ids=bus_ids
        )
        for k, amt in sh.items():
            exp_map[k] = exp_map.get(k, Decimal("0")) + amt

    extras_stmt = (
        select(
            extract("year", ExtraIncome.fecha).label("y"),
            extract("month", ExtraIncome.fecha).label("m"),
            func.coalesce(func.sum(ExtraIncome.monto), Decimal("0")).label("total"),
        )
        .where(ExtraIncome.user_id == user_id)
        .where(ExtraIncome.fecha >= desde)
        .where(ExtraIncome.fecha <= hasta)
    )
    if bus_ids is not None:
        extras_stmt = extras_stmt.where(ExtraIncome.bus_id.in_(bus_ids))
    extras_stmt = extras_stmt.group_by("y", "m")
    extras_map = {
        (int(r.y), int(r.m)): Decimal(r.total)
        for r in (await db.execute(extras_stmt)).all()
    }

    keys = set(rec_map.keys()) | set(exp_map.keys()) | set(extras_map.keys())
    out: dict[tuple[int, int], tuple[int, Decimal, Decimal]] = {}
    for k in keys:
        trabajados, ingresos_tarifa = rec_map.get(k, (0, Decimal("0")))
        extras = extras_map.get(k, Decimal("0"))
        gastos = exp_map.get(k, Decimal("0"))
        out[k] = (trabajados, ingresos_tarifa + extras, gastos)
    return out


@router.get("/projection", response_model=DashboardProjection)
async def get_projection(
    current_user: Annotated[User, Depends(get_current_user)],
    months_ahead: int = Query(3, ge=1, le=24),
    lookback: int = Query(6, ge=1, le=24),
    bus_ids: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> DashboardProjection:
    """Proyecta ingresos/gastos de los próximos `months_ahead` meses como el
    promedio simple de los últimos `lookback` meses completos (excluye el mes
    actual, que está incompleto y sesgaría el promedio).
    """
    today = today_lima()
    parsed_bus_ids = _parse_bus_ids(bus_ids)

    # Rango de lookback: los `lookback` meses anteriores al actual (sin incluir actual)
    end_y, end_m = _shift_month(today.year, today.month, -1)
    start_y, start_m = _shift_month(end_y, end_m, -(lookback - 1))
    desde = date(start_y, start_m, 1)
    hasta = date(end_y, end_m, cal.monthrange(end_y, end_m)[1])

    monthly = await _monthly_totals(
        db, desde, hasta, parsed_bus_ids, user_id=current_user.id
    )

    # Promedios — divido por lookback (no por meses con datos) para no inflar el promedio
    # cuando hay meses vacíos (representa la realidad: meses sin actividad bajan el promedio)
    total_ingresos = sum((v[1] for v in monthly.values()), Decimal("0"))
    total_gastos = sum((v[2] for v in monthly.values()), Decimal("0"))
    avg_ingresos = (total_ingresos / lookback).quantize(Decimal("0.01"))
    avg_gastos = (total_gastos / lookback).quantize(Decimal("0.01"))
    avg_liquida = avg_ingresos - avg_gastos

    points: list[ProjectionPoint] = []
    y, m = today.year, today.month
    for _ in range(months_ahead):
        points.append(
            ProjectionPoint(
                year=y,
                month=m,
                ganancia_bruta_estimada=avg_ingresos,
                total_gastos_estimado=avg_gastos,
                ganancia_liquida_estimada=avg_liquida,
            )
        )
        y, m = _shift_month(y, m, 1)

    return DashboardProjection(
        lookback_months=lookback,
        months_ahead=months_ahead,
        avg_ganancia_bruta=avg_ingresos,
        avg_total_gastos=avg_gastos,
        avg_ganancia_liquida=avg_liquida,
        points=points,
    )


@router.get("/caja-chica", response_model=DashboardCajaChica)
async def get_caja_chica(
    current_user: Annotated[User, Depends(get_current_user)],
    months_to_cover: int = Query(3, ge=1, le=24),
    lookback: int = Query(6, ge=1, le=24),
    bus_ids: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> DashboardCajaChica:
    """Reserva sugerida = promedio mensual de gastos × meses a cubrir."""
    today = today_lima()
    parsed_bus_ids = _parse_bus_ids(bus_ids)

    end_y, end_m = _shift_month(today.year, today.month, -1)
    start_y, start_m = _shift_month(end_y, end_m, -(lookback - 1))
    desde = date(start_y, start_m, 1)
    hasta = date(end_y, end_m, cal.monthrange(end_y, end_m)[1])

    # Gastos por bus + generales
    bus_stmt = select(Bus).where(Bus.user_id == current_user.id).order_by(Bus.id)
    if parsed_bus_ids is not None:
        bus_stmt = bus_stmt.where(Bus.id.in_(parsed_bus_ids))
    buses = list((await db.execute(bus_stmt)).scalars().all())

    exp_bus_stmt = (
        select(
            Expense.bus_id,
            func.coalesce(func.sum(Expense.monto), Decimal("0")).label("total"),
        )
        .where(Expense.user_id == current_user.id)
        .where(Expense.fecha >= desde)
        .where(Expense.fecha <= hasta)
        .where(Expense.bus_id.is_not(None))
    )
    if parsed_bus_ids is not None:
        exp_bus_stmt = exp_bus_stmt.where(Expense.bus_id.in_(parsed_bus_ids))
    exp_bus_stmt = exp_bus_stmt.group_by(Expense.bus_id)
    by_bus = {
        row.bus_id: Decimal(row.total)
        for row in (await db.execute(exp_bus_stmt)).all()
    }
    # Sumar la parte de cada bus en gastos compartidos (Fase 9).
    shares_bus = await shared_shares_by_bus(
        db, user_id=current_user.id, desde=desde, hasta=hasta, bus_ids=parsed_bus_ids
    )
    for bid, amt in shares_bus.items():
        by_bus[bid] = by_bus.get(bid, Decimal("0")) + amt
    total_por_bus = sum(by_bus.values(), Decimal("0"))

    # Generales = solo extracurriculares (los compartidos ya van por bus).
    if parsed_bus_ids is None:
        general_q = await db.execute(
            select(func.coalesce(func.sum(Expense.monto), Decimal("0")))
            .where(Expense.user_id == current_user.id)
            .where(Expense.fecha >= desde)
            .where(Expense.fecha <= hasta)
            .where(Expense.scope == ExpenseScope.EXTRACURRICULAR)
        )
        total_generales: Decimal = general_q.scalar_one() or Decimal("0")
    else:
        total_generales = Decimal("0")

    total = total_por_bus + total_generales
    avg_mensual = (total / lookback).quantize(Decimal("0.01"))
    avg_por_bus = (total_por_bus / lookback).quantize(Decimal("0.01"))
    avg_generales = (total_generales / lookback).quantize(Decimal("0.01"))
    reserva = avg_mensual * months_to_cover

    breakdown = [
        CajaChicaBusBreakdown(
            bus_id=bus.id,
            alias=bus.alias,
            avg_monthly_expenses=(by_bus.get(bus.id, Decimal("0")) / lookback).quantize(
                Decimal("0.01")
            ),
        )
        for bus in buses
    ]

    return DashboardCajaChica(
        lookback_months=lookback,
        months_to_cover=months_to_cover,
        avg_monthly_expenses=avg_mensual,
        avg_monthly_expenses_por_bus=avg_por_bus,
        avg_monthly_expenses_generales=avg_generales,
        recommended_reserve=reserva.quantize(Decimal("0.01")),
        breakdown=breakdown,
    )


@router.get("/year-over-year", response_model=DashboardYearOverYear)
async def get_yoy(
    current_user: Annotated[User, Depends(get_current_user)],
    year: int | None = Query(None, ge=2000, le=2100),
    bus_ids: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
) -> DashboardYearOverYear:
    """Comparativa mes-a-mes del año actual vs el anterior.
    Solo devuelve meses hasta el actual cuando se pide el año en curso.
    """
    today = today_lima()
    current_year = year if year is not None else today.year
    previous_year = current_year - 1
    last_month = today.month if current_year == today.year else 12

    parsed_bus_ids = _parse_bus_ids(bus_ids)

    desde = date(previous_year, 1, 1)
    hasta = date(current_year, last_month, cal.monthrange(current_year, last_month)[1])
    monthly = await _monthly_totals(
        db, desde, hasta, parsed_bus_ids, user_id=current_user.id
    )

    points: list[YoYMonthPoint] = []
    for m in range(1, last_month + 1):
        cur_t, cur_i, cur_g = monthly.get((current_year, m), (0, Decimal("0"), Decimal("0")))
        prv_t, prv_i, prv_g = monthly.get((previous_year, m), (0, Decimal("0"), Decimal("0")))
        points.append(
            YoYMonthPoint(
                month=m,
                current_ganancia_bruta=cur_i,
                current_total_gastos=cur_g,
                current_ganancia_liquida=cur_i - cur_g,
                current_dias_trabajados=cur_t,
                previous_ganancia_bruta=prv_i,
                previous_total_gastos=prv_g,
                previous_ganancia_liquida=prv_i - prv_g,
                previous_dias_trabajados=prv_t,
            )
        )

    return DashboardYearOverYear(
        current_year=current_year,
        previous_year=previous_year,
        points=points,
    )


# ─────────────────────── Insights con IA (Fase 12) ───────────────────────


def _insight_to_schema(result) -> DashboardInsight:
    """Convierte el dataclass InsightResult del servicio al schema Pydantic."""
    return DashboardInsight(
        kind=result.kind,
        period_desde=result.period_desde,
        period_hasta=result.period_hasta,
        markdown=result.markdown,
        snapshot=result.snapshot,
        generated_at=result.generated_at,
        cached=result.cached,
    )


# Fase 14.A — Cache server-side:
# Los 3 endpoints aceptan `force: bool = False`. Sin force, devuelven el
# último análisis cacheado (si existe). Con `?force=true`, regeneran y
# pisan el cache. El frontend dispara force=true solo en el botón
# "Actualizar" del card; los reloads y cambios de filtros usan cache.


@router.get("/insights/monthly", response_model=DashboardInsight)
async def get_monthly_insight(
    current_user: Annotated[User, Depends(get_current_user)],
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    force: bool = Query(False, description="Si True, regenera ignorando cache."),
    db: AsyncSession = Depends(get_db),
) -> DashboardInsight:
    """Análisis del mes con LLM: explica los movimientos importantes vs el
    mes anterior. Pensado para la card 'Análisis del mes' del dashboard.

    Cache (Fase 14.A): el resultado se persiste por (user, year, month).
    Reloads y cambios de filtros NO disparan al LLM — sólo `?force=true`."""
    from bovapp.services.dashboard_insights import monthly_analysis_cached
    result = await monthly_analysis_cached(
        db, current_user.id, year, month, force=force
    )
    return _insight_to_schema(result)


@router.get("/insights/recommendations", response_model=DashboardInsight)
async def get_recommendations_insight(
    current_user: Annotated[User, Depends(get_current_user)],
    desde: date = Query(...),
    hasta: date = Query(...),
    force: bool = Query(False, description="Si True, regenera ignorando cache."),
    db: AsyncSession = Depends(get_db),
) -> DashboardInsight:
    """3-5 recomendaciones accionables basadas en los datos del período.

    Cache por (user, desde, hasta)."""
    if hasta < desde:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "hasta debe ser >= desde"
        )
    from bovapp.services.dashboard_insights import recommendations_cached
    result = await recommendations_cached(
        db, current_user.id, desde, hasta, force=force
    )
    return _insight_to_schema(result)


@router.get("/insights/forecast", response_model=DashboardInsight)
async def get_forecast_insight(
    current_user: Annotated[User, Depends(get_current_user)],
    months_lookback: int = Query(12, ge=3, le=24),
    force: bool = Query(False, description="Si True, regenera ignorando cache."),
    db: AsyncSession = Depends(get_db),
) -> DashboardInsight:
    """Análisis cualitativo del histórico — tendencia, estacionalidad,
    predicción para próximos 1-3 meses con rango y nivel de confianza.

    Cache por (user, months_lookback)."""
    from bovapp.services.dashboard_insights import forecast_insights_cached
    result = await forecast_insights_cached(
        db, current_user.id, months_lookback, force=force
    )
    return _insight_to_schema(result)
