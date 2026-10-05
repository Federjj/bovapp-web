"""Liquidación semanal del sueldo del chofer (Fase sueldos).

Regla (confirmada con el user):
  - El chofer acumula `sueldo_diario` (default 90) por cada día trabajado.
  - + `monto_por_viaje` (default 15) por cada VIAJE INTERNO, y cada viaje
    interno se registra como un INGRESO EXTRA → contamos los ingresos
    extra de la semana.
  - − los ADELANTOS de sueldo de la semana (gastos categoría
    `adelanto_sueldo` de ese bus).
  - Semana = lunes a sábado (el sábado se hace la liquidación). Puede
    cruzar meses; el cálculo va por rango de fechas, no por mes.
"""
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.models import Bus, DailyRecord, Expense, ExtraIncome
from bovapp.models.expense import ExpenseCategory
from bovapp.schemas.payroll import PayrollAdvance, PayrollWeek

# Defaults si el bus no tiene tarifas fijadas (el user puede cambiarlas
# por bus desde el BusModal).
DEFAULT_SUELDO_DIARIO = Decimal("90")
DEFAULT_MONTO_POR_VIAJE = Decimal("15")


def week_bounds(ref: date) -> tuple[date, date]:
    """Lunes y sábado de la semana lun–sáb que contiene `ref`.

    weekday(): lunes=0 … domingo=6. Un domingo cae en la semana que ACABA
    de cerrar (su lunes está 6 días atrás), lo cual es correcto: el domingo
    es descanso, después del sábado de liquidación.
    """
    monday = ref - timedelta(days=ref.weekday())
    saturday = monday + timedelta(days=5)
    return monday, saturday


async def compute_week(
    db: AsyncSession, user_id: UUID, bus: Bus, ref: date
) -> PayrollWeek:
    monday, saturday = week_bounds(ref)

    usa_default = bus.sueldo_diario is None and bus.monto_por_viaje is None
    # `is None` (no `or`): un S/ 0 configurado a propósito (chofer que cobra
    # solo por viaje, o solo por día) es un valor válido, no "sin configurar".
    # Con `or`, el 0 caía al default y se pagaban S/ 90 por día igual.
    sueldo_diario = (
        bus.sueldo_diario if bus.sueldo_diario is not None else DEFAULT_SUELDO_DIARIO
    )
    monto_por_viaje = (
        bus.monto_por_viaje if bus.monto_por_viaje is not None else DEFAULT_MONTO_POR_VIAJE
    )

    # Días trabajados (trabajado = true) en la semana.
    dias_q = await db.execute(
        select(func.count())
        .select_from(DailyRecord)
        .where(DailyRecord.user_id == user_id)
        .where(DailyRecord.bus_id == bus.id)
        .where(DailyRecord.trabajado.is_(True))
        .where(DailyRecord.fecha >= monday)
        .where(DailyRecord.fecha <= saturday)
    )
    dias_trabajados = int(dias_q.scalar_one())

    # Viajes internos = cantidad de ingresos extra de la semana.
    viajes_q = await db.execute(
        select(func.count())
        .select_from(ExtraIncome)
        .where(ExtraIncome.user_id == user_id)
        .where(ExtraIncome.bus_id == bus.id)
        .where(ExtraIncome.fecha >= monday)
        .where(ExtraIncome.fecha <= saturday)
    )
    viajes_internos = int(viajes_q.scalar_one())

    # Adelantos de sueldo de la semana (solo categoría adelanto_sueldo de
    # ESTE bus — no toca los sueldos del contador ni compartidos).
    adelantos_q = await db.execute(
        select(Expense)
        .where(Expense.user_id == user_id)
        .where(Expense.bus_id == bus.id)
        .where(Expense.categoria == ExpenseCategory.ADELANTO_SUELDO)
        .where(Expense.fecha >= monday)
        .where(Expense.fecha <= saturday)
        .order_by(Expense.fecha, Expense.id)
    )
    adelanto_rows = list(adelantos_q.scalars().all())
    adelantos = [
        PayrollAdvance(id=a.id, fecha=a.fecha, descripcion=a.descripcion, monto=a.monto)
        for a in adelanto_rows
    ]
    total_adelantos = sum((a.monto for a in adelanto_rows), Decimal("0"))

    monto_dias = sueldo_diario * dias_trabajados
    monto_viajes = monto_por_viaje * viajes_internos
    bruto = monto_dias + monto_viajes
    a_pagar = bruto - total_adelantos

    return PayrollWeek(
        bus_id=bus.id,
        bus_alias=bus.alias,
        semana_inicio=monday,
        semana_fin=saturday,
        sueldo_diario=sueldo_diario,
        monto_por_viaje=monto_por_viaje,
        usa_default=usa_default,
        dias_trabajados=dias_trabajados,
        viajes_internos=viajes_internos,
        monto_dias=monto_dias,
        monto_viajes=monto_viajes,
        bruto=bruto,
        adelantos=adelantos,
        total_adelantos=total_adelantos,
        a_pagar=a_pagar,
    )
