"""Helpers de agregación de gastos compartidos (Fase 9.1).

Un gasto compartido (`scope` VARIOS_BUSES / TODOS_LOS_BUSES) tiene `bus_id` null
y reparte su monto entre varios buses vía la tabla `expense_buses` (una fila por
bus con `monto_parte`). La suma de las partes = `expense.monto`.

Para que la contabilidad por bus sea correcta:
  - gastos POR BUS = gastos UN_BUS de ese bus (monto entero) + suma de sus partes
    en gastos compartidos.
  - gastos GENERALES (del negocio, no atribuibles a un bus) = solo EXTRACURRICULAR.
  - total del negocio = suma de todo (cada gasto una vez) = por_bus + extracurricular.

Estos helpers devuelven las PARTES por bus para sumarlas a los totales por bus en
calendario / dashboard / tools.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.models import Expense, ExpenseBus, ExpenseCategory


async def shared_shares_by_bus(
    db: AsyncSession,
    *,
    user_id,
    desde: date,
    hasta: date,
    bus_ids: list[int] | None = None,
) -> dict[int, Decimal]:
    """{bus_id: suma de monto_parte} de gastos compartidos en el rango."""
    stmt = (
        select(
            ExpenseBus.bus_id,
            func.coalesce(func.sum(ExpenseBus.monto_parte), Decimal("0")).label("total"),
        )
        .select_from(ExpenseBus)
        .join(Expense, Expense.id == ExpenseBus.expense_id)
        .where(Expense.user_id == user_id)
        .where(Expense.fecha >= desde)
        .where(Expense.fecha <= hasta)
    )
    if bus_ids is not None:
        stmt = stmt.where(ExpenseBus.bus_id.in_(bus_ids))
    stmt = stmt.group_by(ExpenseBus.bus_id)
    return {row.bus_id: Decimal(row.total) for row in (await db.execute(stmt)).all()}


async def shared_shares_by_month(
    db: AsyncSession,
    *,
    user_id,
    desde: date,
    hasta: date,
    bus_ids: list[int],
) -> dict[tuple[int, int], Decimal]:
    """{(year, month): suma de monto_parte} de los buses indicados.

    Solo se usa cuando se filtra por `bus_ids`: sin filtro, sumar `Expense.monto`
    de todos los gastos ya cuenta el compartido una vez (no hace falta esto)."""
    stmt = (
        select(
            extract("year", Expense.fecha).label("y"),
            extract("month", Expense.fecha).label("m"),
            func.coalesce(func.sum(ExpenseBus.monto_parte), Decimal("0")).label("total"),
        )
        .select_from(ExpenseBus)
        .join(Expense, Expense.id == ExpenseBus.expense_id)
        .where(Expense.user_id == user_id)
        .where(Expense.fecha >= desde)
        .where(Expense.fecha <= hasta)
        .where(ExpenseBus.bus_id.in_(bus_ids))
        .group_by("y", "m")
    )
    return {
        (int(r.y), int(r.m)): Decimal(r.total) for r in (await db.execute(stmt)).all()
    }


async def shared_shares_by_category(
    db: AsyncSession,
    *,
    user_id,
    desde: date,
    hasta: date,
    bus_ids: list[int],
) -> dict[ExpenseCategory, tuple[Decimal, int]]:
    """{categoria: (suma de partes, cantidad)} para los buses indicados.

    Se usa para incluir la parte de los gastos compartidos en el breakdown por
    categoría cuando el dashboard está filtrado por bus(es)."""
    stmt = (
        select(
            Expense.categoria,
            func.coalesce(func.sum(ExpenseBus.monto_parte), Decimal("0")).label("total"),
            # DISTINCT: un gasto compartido entre 2+ buses filtrados tiene una
            # fila por bus; contar filas mostraba "2 gastos" para UNO solo.
            func.count(func.distinct(ExpenseBus.expense_id)).label("count"),
        )
        .select_from(ExpenseBus)
        .join(Expense, Expense.id == ExpenseBus.expense_id)
        .where(Expense.user_id == user_id)
        .where(Expense.fecha >= desde)
        .where(Expense.fecha <= hasta)
        .where(ExpenseBus.bus_id.in_(bus_ids))
        .group_by(Expense.categoria)
    )
    return {
        row.categoria: (Decimal(row.total), int(row.count))
        for row in (await db.execute(stmt)).all()
    }
