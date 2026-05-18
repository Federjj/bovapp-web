"""Implementación real de las 12 tools que el agente DeepSeek puede llamar.

Cada tool es una función async que recibe:
- args: dict con los argumentos del LLM (ya parseados de JSON)
- db: AsyncSession para hablar con Postgres

Y devuelve un dict serializable a JSON (que se pasa de vuelta al LLM).

Las descripciones de las tools (qué hacen, qué args aceptan) están en
`tool_schemas.py`. Acá solo está la lógica.
"""
from __future__ import annotations

import calendar as cal
from datetime import date
from decimal import Decimal
from typing import Any, Awaitable, Callable

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bovapp.api.dashboard import (
    _monthly_totals,  # reutilizo el helper interno
    _parse_bus_ids,
)
from bovapp.api.tarifas import change_tarifa as _change_tarifa_endpoint  # reutilizo
from bovapp.models import (
    Bus,
    DailyRecord,
    Expense,
    ExpenseCategory,
    ExtraIncome,
    MonthlyNote,
    Tarifa,
)
from bovapp.schemas.tarifa import TarifaChangeRequest


# ─────────────────────────── helpers ───────────────────────────


def _money(x: Decimal | float | int) -> float:
    return float(x)


def _parse_date(s: str) -> date:
    return date.fromisoformat(s)


async def _tarifa_vigente_de(
    db: AsyncSession, bus_id: int, dia: date
) -> Tarifa | None:
    """Tarifa vigente del bus en ese día."""
    stmt = (
        select(Tarifa)
        .where(Tarifa.bus_id == bus_id)
        .where(Tarifa.fecha_inicio <= dia)
        .where(or_(Tarifa.fecha_fin.is_(None), Tarifa.fecha_fin >= dia))
        .order_by(Tarifa.fecha_inicio.desc())
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


# ─────────────────────────── tools: lectura ───────────────────────────


async def _exec_list_buses(args: dict, db: AsyncSession) -> dict:
    result = await db.execute(select(Bus).order_by(Bus.id))
    buses = [
        {"id": b.id, "alias": b.alias, "placa": b.placa, "modelo": b.modelo}
        for b in result.scalars().all()
    ]
    return {"buses": buses, "count": len(buses)}


async def _exec_query_calendar(args: dict, db: AsyncSession) -> dict:
    bus_id = int(args["bus_id"])
    year = int(args["year"])
    month = int(args["month"])
    bus = await db.get(Bus, bus_id)
    if bus is None:
        return {"error": f"Bus id={bus_id} no existe"}

    last_day = cal.monthrange(year, month)[1]
    desde = date(year, month, 1)
    hasta = date(year, month, last_day)

    records = list(
        (
            await db.execute(
                select(DailyRecord)
                .options(selectinload(DailyRecord.tarifa_aplicada))
                .where(DailyRecord.bus_id == bus_id)
                .where(DailyRecord.fecha >= desde)
                .where(DailyRecord.fecha <= hasta)
            )
        )
        .scalars()
        .all()
    )
    expenses = list(
        (
            await db.execute(
                select(Expense)
                .where(Expense.bus_id == bus_id)
                .where(Expense.fecha >= desde)
                .where(Expense.fecha <= hasta)
            )
        )
        .scalars()
        .all()
    )
    extras = list(
        (
            await db.execute(
                select(ExtraIncome)
                .where(ExtraIncome.bus_id == bus_id)
                .where(ExtraIncome.fecha >= desde)
                .where(ExtraIncome.fecha <= hasta)
            )
        )
        .scalars()
        .all()
    )
    note = (
        await db.execute(
            select(MonthlyNote)
            .where(MonthlyNote.bus_id == bus_id)
            .where(MonthlyNote.year == year)
            .where(MonthlyNote.month == month)
        )
    ).scalar_one_or_none()

    dias_trab = sum(1 for r in records if r.trabajado)
    dias_no = sum(1 for r in records if not r.trabajado)
    bruta_tarifa = sum(
        (r.tarifa_aplicada.valor for r in records if r.trabajado and r.tarifa_aplicada),
        Decimal("0"),
    )
    total_extras = sum((ei.monto for ei in extras), Decimal("0"))
    total_gastos = sum((e.monto for e in expenses), Decimal("0"))
    bruta_total = bruta_tarifa + total_extras
    liquida = bruta_total - total_gastos

    return {
        "bus": {"id": bus.id, "alias": bus.alias, "placa": bus.placa},
        "year": year,
        "month": month,
        "dias_trabajados": dias_trab,
        "dias_no_trabajados": dias_no,
        "dias_sin_registro": last_day - dias_trab - dias_no,
        "ganancia_bruta_tarifa": _money(bruta_tarifa),
        "ingresos_extra_total": _money(total_extras),
        "ganancia_bruta_total": _money(bruta_total),
        "total_gastos": _money(total_gastos),
        "ganancia_liquida": _money(liquida),
        "expenses": [
            {
                "id": e.id,
                "fecha": e.fecha.isoformat(),
                "descripcion": e.descripcion,
                "monto": _money(e.monto),
                "categoria": e.categoria.value,
            }
            for e in expenses
        ],
        "extra_incomes": [
            {
                "id": ei.id,
                "fecha": ei.fecha.isoformat(),
                "descripcion": ei.descripcion,
                "monto": _money(ei.monto),
            }
            for ei in extras
        ],
        "monthly_note": note.contenido if note else None,
    }


async def _exec_query_dashboard(args: dict, db: AsyncSession) -> dict:
    desde = _parse_date(args["desde"])
    hasta = _parse_date(args["hasta"])
    bus_ids_raw = args.get("bus_ids")
    bus_ids = (
        [int(x) for x in bus_ids_raw]
        if isinstance(bus_ids_raw, list) and bus_ids_raw
        else None
    )

    monthly = await _monthly_totals(db, desde, hasta, bus_ids)
    total_trabajados = sum(v[0] for v in monthly.values())
    total_ingresos = sum((v[1] for v in monthly.values()), Decimal("0"))
    total_gastos = sum((v[2] for v in monthly.values()), Decimal("0"))

    # Per-bus breakdown
    bus_stmt = select(Bus).order_by(Bus.id)
    if bus_ids:
        bus_stmt = bus_stmt.where(Bus.id.in_(bus_ids))
    buses = list((await db.execute(bus_stmt)).scalars().all())

    return {
        "desde": desde.isoformat(),
        "hasta": hasta.isoformat(),
        "buses_incluidos": [{"id": b.id, "alias": b.alias} for b in buses],
        "ganancia_bruta_total": _money(total_ingresos),
        "total_gastos": _money(total_gastos),
        "ganancia_liquida": _money(total_ingresos - total_gastos),
        "dias_trabajados_total": total_trabajados,
    }


async def _exec_query_projection(args: dict, db: AsyncSession) -> dict:
    from bovapp.api.dashboard import get_projection

    months_ahead = int(args.get("months_ahead", 3))
    lookback = int(args.get("lookback", 6))
    bus_ids_raw = args.get("bus_ids")
    bus_ids = (
        ",".join(str(x) for x in bus_ids_raw)
        if isinstance(bus_ids_raw, list) and bus_ids_raw
        else None
    )

    proj = await get_projection(months_ahead=months_ahead, lookback=lookback, bus_ids=bus_ids, db=db)
    return {
        "lookback_months": proj.lookback_months,
        "months_ahead": proj.months_ahead,
        "promedio_mensual_ingresos": _money(proj.avg_ganancia_bruta),
        "promedio_mensual_gastos": _money(proj.avg_total_gastos),
        "promedio_mensual_ganancia": _money(proj.avg_ganancia_liquida),
        "puntos": [
            {
                "year": p.year,
                "month": p.month,
                "ingresos_estimados": _money(p.ganancia_bruta_estimada),
                "gastos_estimados": _money(p.total_gastos_estimado),
                "ganancia_estimada": _money(p.ganancia_liquida_estimada),
            }
            for p in proj.points
        ],
    }


# ─────────────────────────── tools: escritura ───────────────────────────


async def _exec_register_expense(args: dict, db: AsyncSession) -> dict:
    bus_id = args.get("bus_id")
    if bus_id is not None:
        bus = await db.get(Bus, int(bus_id))
        if bus is None:
            return {"error": f"Bus id={bus_id} no existe"}

    try:
        categoria = ExpenseCategory(args["categoria"])
    except ValueError:
        return {"error": f"Categoría '{args['categoria']}' inválida"}

    expense = Expense(
        bus_id=int(bus_id) if bus_id is not None else None,
        fecha=_parse_date(args["fecha"]),
        descripcion=str(args["descripcion"]),
        monto=Decimal(str(args["monto"])),
        categoria=categoria,
        created_by="chat",
    )
    db.add(expense)
    await db.commit()
    await db.refresh(expense)
    return {
        "ok": True,
        "id": expense.id,
        "fecha": expense.fecha.isoformat(),
        "monto": _money(expense.monto),
        "categoria": expense.categoria.value,
        "descripcion": expense.descripcion,
    }


async def _exec_register_extra_income(args: dict, db: AsyncSession) -> dict:
    bus_id = int(args["bus_id"])
    bus = await db.get(Bus, bus_id)
    if bus is None:
        return {"error": f"Bus id={bus_id} no existe"}

    ei = ExtraIncome(
        bus_id=bus_id,
        fecha=_parse_date(args["fecha"]),
        descripcion=str(args["descripcion"]),
        monto=Decimal(str(args["monto"])),
        created_by="chat",
    )
    db.add(ei)
    await db.commit()
    await db.refresh(ei)
    return {
        "ok": True,
        "id": ei.id,
        "fecha": ei.fecha.isoformat(),
        "monto": _money(ei.monto),
        "descripcion": ei.descripcion,
    }


async def _exec_mark_day(args: dict, db: AsyncSession) -> dict:
    bus_id = int(args["bus_id"])
    fecha = _parse_date(args["fecha"])
    trabajado = bool(args["trabajado"])

    bus = await db.get(Bus, bus_id)
    if bus is None:
        return {"error": f"Bus id={bus_id} no existe"}

    existing = (
        await db.execute(
            select(DailyRecord)
            .where(DailyRecord.bus_id == bus_id)
            .where(DailyRecord.fecha == fecha)
        )
    ).scalar_one_or_none()

    tarifa = await _tarifa_vigente_de(db, bus_id, fecha)
    tarifa_id = tarifa.id if tarifa else None

    if existing is not None:
        existing.trabajado = trabajado
        if existing.tarifa_aplicada_id is None and tarifa_id:
            existing.tarifa_aplicada_id = tarifa_id
        await db.commit()
        return {
            "ok": True,
            "action": "updated",
            "record_id": existing.id,
            "trabajado": trabajado,
        }

    record = DailyRecord(
        bus_id=bus_id,
        fecha=fecha,
        trabajado=trabajado,
        tarifa_aplicada_id=tarifa_id,
        created_by="chat",
    )
    db.add(record)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        return {"error": f"Conflicto al crear registro: {exc}"}
    await db.refresh(record)
    return {
        "ok": True,
        "action": "created",
        "record_id": record.id,
        "trabajado": trabajado,
        "tarifa_aplicada": _money(tarifa.valor) if tarifa else None,
    }


async def _exec_set_day_note(args: dict, db: AsyncSession) -> dict:
    bus_id = int(args["bus_id"])
    fecha = _parse_date(args["fecha"])
    notas = args.get("notas")

    record = (
        await db.execute(
            select(DailyRecord)
            .where(DailyRecord.bus_id == bus_id)
            .where(DailyRecord.fecha == fecha)
        )
    ).scalar_one_or_none()
    if record is None:
        return {
            "error": (
                "Ese día no tiene registro todavía. Marcalo primero como "
                "trabajado/no trabajado (mark_day) y después agregá la nota."
            )
        }
    record.notas = notas.strip() if isinstance(notas, str) and notas.strip() else None
    await db.commit()
    return {"ok": True, "record_id": record.id, "notas": record.notas}


async def _exec_set_month_note(args: dict, db: AsyncSession) -> dict:
    bus_id = int(args["bus_id"])
    year = int(args["year"])
    month = int(args["month"])
    contenido = str(args["contenido"])

    bus = await db.get(Bus, bus_id)
    if bus is None:
        return {"error": f"Bus id={bus_id} no existe"}

    existing = (
        await db.execute(
            select(MonthlyNote)
            .where(MonthlyNote.bus_id == bus_id)
            .where(MonthlyNote.year == year)
            .where(MonthlyNote.month == month)
        )
    ).scalar_one_or_none()
    if existing:
        existing.contenido = contenido
        await db.commit()
        return {"ok": True, "action": "updated", "id": existing.id}
    note = MonthlyNote(bus_id=bus_id, year=year, month=month, contenido=contenido)
    db.add(note)
    await db.commit()
    await db.refresh(note)
    return {"ok": True, "action": "created", "id": note.id}


# ─────────────────────────── tools: tarifa ───────────────────────────


async def _exec_change_tarifa(args: dict, db: AsyncSession) -> dict:
    payload = TarifaChangeRequest(
        bus_id=int(args["bus_id"]),
        fecha_inicio=_parse_date(args["fecha_inicio"]),
        fecha_fin=_parse_date(args["fecha_fin"]) if args.get("fecha_fin") else None,
        nuevo_valor=Decimal(str(args["nuevo_valor"])),
    )
    try:
        res = await _change_tarifa_endpoint(payload=payload, db=db)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"No se pudo cambiar la tarifa: {exc}"}
    return {
        "ok": True,
        "tarifa_id": res.tarifa.id,
        "nuevo_valor": _money(res.tarifa.valor),
        "registros_reasignados": res.affected_records,
        "tarifas_modificadas": res.modified_tarifas,
        "tarifas_eliminadas": res.deleted_tarifas,
    }


# ─────────────────────────── tools: borrado ───────────────────────────


async def _exec_delete_expense(args: dict, db: AsyncSession) -> dict:
    expense_id = int(args["expense_id"])
    expense = await db.get(Expense, expense_id)
    if expense is None:
        return {"error": f"Gasto id={expense_id} no existe"}
    snap = {
        "id": expense.id,
        "descripcion": expense.descripcion,
        "monto": _money(expense.monto),
    }
    await db.delete(expense)
    await db.commit()
    return {"ok": True, "deleted": snap}


async def _exec_delete_extra_income(args: dict, db: AsyncSession) -> dict:
    eid = int(args["extra_income_id"])
    ei = await db.get(ExtraIncome, eid)
    if ei is None:
        return {"error": f"Ingreso extra id={eid} no existe"}
    snap = {"id": ei.id, "descripcion": ei.descripcion, "monto": _money(ei.monto)}
    await db.delete(ei)
    await db.commit()
    return {"ok": True, "deleted": snap}


# ─────────────────────────── registry ───────────────────────────


TOOL_EXECUTORS: dict[str, Callable[[dict, AsyncSession], Awaitable[dict]]] = {
    "list_buses": _exec_list_buses,
    "query_calendar": _exec_query_calendar,
    "query_dashboard": _exec_query_dashboard,
    "query_projection": _exec_query_projection,
    "register_expense": _exec_register_expense,
    "register_extra_income": _exec_register_extra_income,
    "mark_day": _exec_mark_day,
    "set_day_note": _exec_set_day_note,
    "set_month_note": _exec_set_month_note,
    "change_tarifa": _exec_change_tarifa,
    "delete_expense": _exec_delete_expense,
    "delete_extra_income": _exec_delete_extra_income,
}


async def execute_tool(name: str, args: dict[str, Any], db: AsyncSession) -> dict[str, Any]:
    """Ejecuta una tool por nombre. Si falla, devuelve {'error': str}."""
    fn = TOOL_EXECUTORS.get(name)
    if fn is None:
        return {"error": f"Tool '{name}' desconocida"}
    try:
        return await fn(args, db)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"Error ejecutando '{name}': {exc}"}
