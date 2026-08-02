import calendar as cal
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bovapp.db import get_db
from bovapp.models import (
    Bus,
    DailyRecord,
    Expense,
    ExpenseBus,
    ExtraIncome,
    MonthlyNote,
    MonthlyRate,
    Tarifa,
    User,
)
from bovapp.models.expense import ExpenseCategory
from bovapp.schemas.calendar import (
    CalendarDay,
    CalendarExpenseGroup,
    CalendarMonth,
    CalendarOverflowDay,
    CalendarTotals,
)
from bovapp.schemas.expense import ExpenseRead
from bovapp.schemas.extra_income import ExtraIncomeRead
from bovapp.services.auth import get_current_user

router = APIRouter()


def _tarifa_vigente(tarifas: list[Tarifa], dia: date) -> Tarifa | None:
    for t in tarifas:
        if t.fecha_inicio <= dia and (t.fecha_fin is None or t.fecha_fin >= dia):
            return t
    return None


@router.get("", response_model=CalendarMonth)
async def get_calendar(
    current_user: Annotated[User, Depends(get_current_user)],
    bus_id: int = Query(..., gt=0),
    year: int = Query(..., ge=2000, le=2100),
    month: int = Query(..., ge=1, le=12),
    db: AsyncSession = Depends(get_db),
) -> CalendarMonth:
    bus = await db.get(Bus, bus_id)
    if bus is None or bus.user_id != current_user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bus no encontrado")

    last_day = cal.monthrange(year, month)[1]
    inicio = date(year, month, 1)
    fin = date(year, month, last_day)

    records_q = await db.execute(
        select(DailyRecord)
        .options(selectinload(DailyRecord.tarifa_aplicada))
        .where(DailyRecord.user_id == current_user.id)
        .where(DailyRecord.bus_id == bus_id)
        .where(DailyRecord.fecha >= inicio)
        .where(DailyRecord.fecha <= fin)
    )
    records_by_date = {r.fecha: r for r in records_q.scalars().all()}

    tarifas_q = await db.execute(
        select(Tarifa)
        .where(Tarifa.user_id == current_user.id)
        .where(Tarifa.bus_id == bus_id)
        .where(Tarifa.fecha_inicio <= fin)
        .where(or_(Tarifa.fecha_fin.is_(None), Tarifa.fecha_fin >= inicio))
        .order_by(Tarifa.fecha_inicio.desc())
    )
    tarifas = list(tarifas_q.scalars().all())

    # Gastos UN_BUS de este bus (monto entero). Los compartidos tienen bus_id null,
    # así que este filtro ya los excluye.
    expenses_q = await db.execute(
        select(Expense)
        .where(Expense.user_id == current_user.id)
        .where(Expense.bus_id == bus_id)
        .where(Expense.fecha >= inicio)
        .where(Expense.fecha <= fin)
        .order_by(Expense.fecha, Expense.id)
    )
    expenses = list(expenses_q.scalars().all())

    # Gastos COMPARTIDOS que tocan a este bus: traemos el gasto + la parte que le
    # corresponde (monto_parte) vía la tabla puente.
    shared_q = await db.execute(
        select(Expense, ExpenseBus.monto_parte)
        .join(ExpenseBus, ExpenseBus.expense_id == Expense.id)
        .where(Expense.user_id == current_user.id)
        .where(ExpenseBus.bus_id == bus_id)
        .where(Expense.fecha >= inicio)
        .where(Expense.fecha <= fin)
        .order_by(Expense.fecha, Expense.id)
    )
    shared_rows = shared_q.all()  # list[(Expense, Decimal monto_parte)]

    extras_q = await db.execute(
        select(ExtraIncome)
        .where(ExtraIncome.user_id == current_user.id)
        .where(ExtraIncome.bus_id == bus_id)
        .where(ExtraIncome.fecha >= inicio)
        .where(ExtraIncome.fecha <= fin)
        .order_by(ExtraIncome.fecha, ExtraIncome.id)
    )
    extra_incomes = list(extras_q.scalars().all())

    monthly_note_q = await db.execute(
        select(MonthlyNote)
        .where(MonthlyNote.user_id == current_user.id)
        .where(MonthlyNote.bus_id == bus_id)
        .where(MonthlyNote.year == year)
        .where(MonthlyNote.month == month)
    )
    monthly_note = monthly_note_q.scalar_one_or_none()

    monthly_rate_q = await db.execute(
        select(MonthlyRate)
        .where(MonthlyRate.user_id == current_user.id)
        .where(MonthlyRate.bus_id == bus_id)
        .where(MonthlyRate.year == year)
        .where(MonthlyRate.month == month)
    )
    monthly_rate = monthly_rate_q.scalar_one_or_none()

    days: list[CalendarDay] = []
    ingresos = Decimal("0")
    perdida_potencial = Decimal("0")
    dias_trabajados = 0
    dias_no_trabajados = 0
    dias_sin_registro = 0

    for d in range(1, last_day + 1):
        dia = date(year, month, d)
        record = records_by_date.get(dia)

        if record is not None and record.tarifa_aplicada is not None:
            tarifa = record.tarifa_aplicada
        else:
            tarifa = _tarifa_vigente(tarifas, dia)

        trabajado = record.trabajado if record else None
        days.append(
            CalendarDay(
                fecha=dia,
                trabajado=trabajado,
                tarifa_id=tarifa.id if tarifa else None,
                tarifa_valor=tarifa.valor if tarifa else None,
                notas=record.notas if record else None,
                record_id=record.id if record else None,
            )
        )

        if trabajado is True:
            dias_trabajados += 1
            if tarifa:
                ingresos += tarifa.valor
        elif trabajado is False:
            dias_no_trabajados += 1
            if tarifa:
                perdida_potencial += tarifa.valor
        else:
            dias_sin_registro += 1

    by_cat: dict = {}
    total_gastos = Decimal("0")
    for e in expenses:
        total_gastos += e.monto
        bucket = by_cat.setdefault(
            e.categoria, {"categoria": e.categoria, "total": Decimal("0"), "count": 0}
        )
        bucket["total"] += e.monto
        bucket["count"] += 1
    # Gastos compartidos: cuenta SOLO la parte de este bus (monto_parte).
    for e, parte in shared_rows:
        total_gastos += parte
        bucket = by_cat.setdefault(
            e.categoria, {"categoria": e.categoria, "total": Decimal("0"), "count": 0}
        )
        bucket["total"] += parte
        bucket["count"] += 1

    expenses_by_category = [
        CalendarExpenseGroup(**v)
        for v in sorted(by_cat.values(), key=lambda x: x["total"], reverse=True)
    ]

    # Lista de gastos para la respuesta: UN_BUS (monto entero) + compartidos
    # (mostramos la PARTE de este bus + el total original de la factura).
    expense_reads: list[ExpenseRead] = [
        ExpenseRead.model_validate(e) for e in expenses
    ]
    for e, parte in shared_rows:
        expense_reads.append(
            ExpenseRead(
                id=e.id,
                bus_id=None,
                fecha=e.fecha,
                descripcion=e.descripcion,
                monto=parte,
                categoria=e.categoria,
                created_by=e.created_by,
                scope=e.scope,
                monto_total_compartido=e.monto,
            )
        )
    expense_reads.sort(key=lambda x: (x.fecha, x.id))

    extra_incomes_total = sum((ei.monto for ei in extra_incomes), Decimal("0"))
    ganancia_bruta_total = ingresos + extra_incomes_total

    # ── Días de relleno (overflow) — semanas completas lun–dom del grid ──
    # El grid del calendario arranca en lunes y muestra semanas completas.
    # Los días de los meses vecinos que completan la primera/última semana
    # se devuelven acá (traslúcidos y editables en la UI). NO tocan los
    # totales del mes. weekday(): lunes=0 … domingo=6.
    grid_start = inicio - timedelta(days=inicio.weekday())
    grid_end = fin + timedelta(days=(6 - fin.weekday()))
    overflow_days: list[CalendarOverflowDay] = []
    if grid_start < inicio or grid_end > fin:
        of_records_q = await db.execute(
            select(DailyRecord)
            .options(selectinload(DailyRecord.tarifa_aplicada))
            .where(DailyRecord.user_id == current_user.id)
            .where(DailyRecord.bus_id == bus_id)
            .where(DailyRecord.fecha >= grid_start)
            .where(DailyRecord.fecha <= grid_end)
        )
        of_records = {r.fecha: r for r in of_records_q.scalars().all()}

        of_tarifas_q = await db.execute(
            select(Tarifa)
            .where(Tarifa.user_id == current_user.id)
            .where(Tarifa.bus_id == bus_id)
            .where(Tarifa.fecha_inicio <= grid_end)
            .where(or_(Tarifa.fecha_fin.is_(None), Tarifa.fecha_fin >= grid_start))
            .order_by(Tarifa.fecha_inicio.desc())
        )
        of_tarifas = list(of_tarifas_q.scalars().all())

        # Gastos (UN_BUS + compartidos que tocan este bus) del grid.
        of_exp_q = await db.execute(
            select(Expense.fecha, Expense.categoria)
            .where(Expense.user_id == current_user.id)
            .where(Expense.bus_id == bus_id)
            .where(Expense.fecha >= grid_start)
            .where(Expense.fecha <= grid_end)
        )
        of_shared_q = await db.execute(
            select(Expense.fecha, Expense.categoria)
            .join(ExpenseBus, ExpenseBus.expense_id == Expense.id)
            .where(Expense.user_id == current_user.id)
            .where(ExpenseBus.bus_id == bus_id)
            .where(Expense.fecha >= grid_start)
            .where(Expense.fecha <= grid_end)
        )
        of_extras_q = await db.execute(
            select(ExtraIncome.fecha)
            .where(ExtraIncome.user_id == current_user.id)
            .where(ExtraIncome.bus_id == bus_id)
            .where(ExtraIncome.fecha >= grid_start)
            .where(ExtraIncome.fecha <= grid_end)
        )

        exp_count: dict[date, int] = {}
        has_fuel: dict[date, bool] = {}
        has_salary: dict[date, bool] = {}
        for f, categoria in list(of_exp_q.all()) + list(of_shared_q.all()):
            exp_count[f] = exp_count.get(f, 0) + 1
            if categoria == ExpenseCategory.COMBUSTIBLE:
                has_fuel[f] = True
            if categoria in (ExpenseCategory.SUELDO, ExpenseCategory.ADELANTO_SUELDO):
                has_salary[f] = True
        extra_count: dict[date, int] = {}
        for (f,) in of_extras_q.all():
            extra_count[f] = extra_count.get(f, 0) + 1

        d = grid_start
        while d <= grid_end:
            if d < inicio or d > fin:
                rec = of_records.get(d)
                if rec is not None and rec.tarifa_aplicada is not None:
                    tar = rec.tarifa_aplicada
                else:
                    tar = _tarifa_vigente(of_tarifas, d)
                overflow_days.append(
                    CalendarOverflowDay(
                        fecha=d,
                        trabajado=rec.trabajado if rec else None,
                        tarifa_valor=tar.valor if tar else None,
                        record_id=rec.id if rec else None,
                        expenses_count=exp_count.get(d, 0),
                        extras_count=extra_count.get(d, 0),
                        has_fuel=has_fuel.get(d, False),
                        has_salary=has_salary.get(d, False),
                    )
                )
            d += timedelta(days=1)

    totals = CalendarTotals(
        dias_trabajados=dias_trabajados,
        dias_no_trabajados=dias_no_trabajados,
        dias_sin_registro=dias_sin_registro,
        ganancia_bruta_tarifa=ingresos,
        extra_incomes_total=extra_incomes_total,
        ganancia_bruta_total=ganancia_bruta_total,
        perdida_potencial=perdida_potencial,
        total_gastos=total_gastos,
        ganancia_liquida=ganancia_bruta_total - total_gastos,
    )

    return CalendarMonth(
        bus_id=bus.id,
        bus_alias=bus.alias,
        year=year,
        month=month,
        days=days,
        overflow_days=overflow_days,
        expenses=expense_reads,
        expenses_by_category=expenses_by_category,
        extra_incomes=[ExtraIncomeRead.model_validate(ei) for ei in extra_incomes],
        totals=totals,
        monthly_note=monthly_note.contenido if monthly_note else None,
        monthly_rate=monthly_rate.valor if monthly_rate else None,
    )
