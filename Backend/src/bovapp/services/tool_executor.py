"""Implementación de las tools que el agente puede llamar.

Cada tool es una función async que recibe:
- args: dict con los argumentos del LLM (ya parseados de JSON)
- db: AsyncSession para hablar con Postgres
- user_id: UUID del usuario actual (para filtrar/setear en queries)

Y devuelve un dict serializable a JSON (que se pasa de vuelta al LLM).

Las descripciones de las tools (qué hacen, qué args aceptan) están en
`tool_schemas.py`. Acá solo está la lógica + filtrado por user_id.
"""
from __future__ import annotations

import calendar as cal
import logging
import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Awaitable, Callable
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bovapp.api.dashboard import _monthly_totals
from bovapp.models import (
    Bus,
    DailyRecord,
    Document,
    DocumentBus,
    DocumentScope,
    Expense,
    ExpenseBus,
    ExpenseCategory,
    ExpenseScope,
    ExtraIncome,
    MonthlyNote,
    Tarifa,
)
from bovapp.services.auth import DEFAULT_USER_ID
from bovapp.services.timezone import today_lima

# Se usaba en los fallbacks de Vision (análisis de PDFs/imágenes) sin estar
# definido: cuando una página fallaba, el NameError tumbaba toda la lectura en
# vez de seguir con las demás.
logger = logging.getLogger(__name__)

INFINITY = date(2100, 12, 31)


# ─────────────────────────── helpers ───────────────────────────


def _money(x: Decimal | float | int) -> float:
    return float(x)


def _parse_date(s: str) -> date:
    return date.fromisoformat(s)


async def _user_owns_bus(db: AsyncSession, user_id: UUID, bus_id: int) -> Bus | None:
    """Devuelve el Bus si pertenece al user, None en otro caso."""
    bus = await db.get(Bus, bus_id)
    return bus if bus is not None and bus.user_id == user_id else None


async def _resolve_bus(
    args: dict[str, Any], db: AsyncSession, user_id: UUID
) -> tuple[Bus | None, str | None]:
    """Resuelve el bus a usar desde args. Acepta:
      - args["bus_id"]        (int) — id directo
      - args["bus_alias"]     (str) — alias tipo "k1r"
      - args["alias"]         (str) — alias alternativo
      - args["bus"]           (str|int) — flexible

    El LLM a veces alucina bus_id=1 cuando list_buses devolvió count=1; este helper
    es la red de seguridad. Si nada de lo anterior matchea, devuelve (None, error_msg)
    con la lista de buses disponibles para que el LLM corrija en el próximo turno.
    """
    # Obtener todos los buses del user una sola vez (max 4-5 buses)
    user_buses: list[Bus] = list(
        (
            await db.execute(
                select(Bus).where(Bus.user_id == user_id).order_by(Bus.id)
            )
        )
        .scalars()
        .all()
    )
    if not user_buses:
        return None, "El usuario no tiene buses registrados."

    by_id: dict[int, Bus] = {b.id: b for b in user_buses}
    by_alias: dict[str, Bus] = {b.alias.lower(): b for b in user_buses if b.alias}

    candidates: list[Any] = []
    for key in ("bus_id", "bus_alias", "alias", "bus"):
        if key in args and args[key] is not None and args[key] != "":
            candidates.append(args[key])

    for cand in candidates:
        # Probar como id numérico primero
        try:
            cid = int(cand)
        except (TypeError, ValueError):
            cid = None
        if cid is not None and cid in by_id:
            return by_id[cid], None
        # Probar como alias
        s = str(cand).strip().lower()
        if s in by_alias:
            return by_alias[s], None

    available = ", ".join(f"{b.alias}(id={b.id})" for b in user_buses)
    return None, (
        f"No pude identificar el bus desde {candidates!r}. "
        f"Buses disponibles del usuario: {available}. "
        f"Reintenta con el id real (NO con el 'count' de list_buses) o con el alias."
    )


def _equal_split_cents(
    total: Decimal, bus_ids: list[int]
) -> list[tuple[int, Decimal]]:
    """Reparte `total` entre los buses en centavos exactos (la suma da exactamente
    `total`). Usa la misma lógica que el frontend (`equalSplit`)."""
    n = len(bus_ids)
    if n == 0:
        return []
    cents = int((total * 100).quantize(Decimal("1")))
    base = cents // n
    rem = cents - base * n
    out: list[tuple[int, Decimal]] = []
    for i, bid in enumerate(bus_ids):
        c = base + (1 if i < rem else 0)
        out.append((bid, (Decimal(c) / Decimal("100")).quantize(Decimal("0.01"))))
    return out


async def _resolve_bus_shares(
    args: dict,
    db: AsyncSession,
    user_id: UUID,
    monto: Decimal,
    scope: ExpenseScope,
) -> tuple[list[tuple[int, Decimal]] | None, str | None]:
    """Resuelve la lista de (bus_id, monto_parte) para un gasto compartido.

    Reglas:
      - `todos_los_buses`: si no se pasa `bus_shares`, usa TODOS los buses del
        user con reparto equitativo.
      - `varios_buses`: `bus_shares` es requerido. Si NINGÚN item trae
        `monto_parte` → reparte equitativo entre los listados. Si TODOS lo
        traen → usa esos. Mezcla → error.
      - Acepta `bus_id` o `bus_alias` en cada item de `bus_shares`.
    """
    if scope not in (ExpenseScope.VARIOS_BUSES, ExpenseScope.TODOS_LOS_BUSES):
        return None, None

    raw = args.get("bus_shares") or []

    if scope == ExpenseScope.TODOS_LOS_BUSES and not raw:
        user_buses = list(
            (
                await db.execute(
                    select(Bus).where(Bus.user_id == user_id).order_by(Bus.id)
                )
            )
            .scalars()
            .all()
        )
        if not user_buses:
            return None, "El usuario no tiene buses para repartir."
        return _equal_split_cents(monto, [b.id for b in user_buses]), None

    if not raw:
        return None, (
            "Para scope='varios_buses' tienes que pasar `bus_shares` con la lista de "
            "buses (con o sin monto_parte para reparto equitativo)."
        )

    resolved: list[tuple[int, Decimal | None]] = []
    seen: set[int] = set()
    for item in raw:
        if not isinstance(item, dict):
            return None, "Cada item de bus_shares debe ser un objeto."
        bus, err = await _resolve_bus(item, db, user_id)
        if bus is None:
            return None, f"En bus_shares: {err}"
        if bus.id in seen:
            return None, f"Bus '{bus.alias}' está repetido en bus_shares."
        seen.add(bus.id)
        parte_raw = item.get("monto_parte")
        if parte_raw in (None, ""):
            parte: Decimal | None = None
        else:
            try:
                parte = Decimal(str(parte_raw))
            except Exception:
                return None, f"monto_parte inválido para bus '{bus.alias}'."
            if parte <= 0:
                return None, f"La parte del bus '{bus.alias}' tiene que ser mayor a 0."
        resolved.append((bus.id, parte))

    have_partes = [p is not None for _, p in resolved]
    if all(have_partes):
        return [(b, p) for b, p in resolved if p is not None], None
    if not any(have_partes):
        return _equal_split_cents(monto, [b for b, _ in resolved]), None
    return None, (
        "Pasa `monto_parte` en TODOS los items de bus_shares o en ninguno (para "
        "reparto equitativo). No los mezcles."
    )


def _infer_scope(args: dict) -> ExpenseScope:
    """Infiere el scope cuando el LLM no lo manda explícito."""
    has_bus = any(
        args.get(k) not in (None, "") for k in ("bus_id", "bus_alias", "alias", "bus")
    )
    has_shares = bool(args.get("bus_shares"))
    if has_shares:
        return ExpenseScope.VARIOS_BUSES
    if has_bus:
        return ExpenseScope.UN_BUS
    return ExpenseScope.EXTRACURRICULAR


def _parse_scope(args: dict) -> tuple[ExpenseScope | None, str | None]:
    """Parsea el `scope` que vino del LLM (puede venir vacío → se infiere)."""
    raw = args.get("scope")
    if not raw:
        return _infer_scope(args), None
    try:
        return ExpenseScope(str(raw).strip().lower()), None
    except ValueError:
        valid = ", ".join(s.value for s in ExpenseScope)
        return None, f"scope '{raw}' inválido. Usa uno de: {valid}"


async def _tarifa_vigente_de(
    db: AsyncSession, user_id: UUID, bus_id: int, dia: date
) -> Tarifa | None:
    """Tarifa vigente del bus en ese día, filtrada por user."""
    stmt = (
        select(Tarifa)
        .where(Tarifa.user_id == user_id)
        .where(Tarifa.bus_id == bus_id)
        .where(Tarifa.fecha_inicio <= dia)
        .where(or_(Tarifa.fecha_fin.is_(None), Tarifa.fecha_fin >= dia))
        .order_by(Tarifa.fecha_inicio.desc())
        .limit(1)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


# ─────────────────────────── tools: lectura ───────────────────────────


async def _exec_list_buses(args: dict, db: AsyncSession, user_id: UUID) -> dict:
    result = await db.execute(
        select(Bus).where(Bus.user_id == user_id).order_by(Bus.id)
    )
    buses = [
        {"id": b.id, "alias": b.alias, "placa": b.placa, "modelo": b.modelo}
        for b in result.scalars().all()
    ]
    return {"buses": buses, "count": len(buses)}


async def _exec_query_calendar(args: dict, db: AsyncSession, user_id: UUID) -> dict:
    year = int(args["year"])
    month = int(args["month"])
    bus, err = await _resolve_bus(args, db, user_id)
    if bus is None:
        return {"error": err}
    bus_id = bus.id

    last_day = cal.monthrange(year, month)[1]
    desde = date(year, month, 1)
    hasta = date(year, month, last_day)

    records = list(
        (
            await db.execute(
                select(DailyRecord)
                .options(selectinload(DailyRecord.tarifa_aplicada))
                .where(DailyRecord.user_id == user_id)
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
                .where(Expense.user_id == user_id)
                .where(Expense.bus_id == bus_id)
                .where(Expense.fecha >= desde)
                .where(Expense.fecha <= hasta)
            )
        )
        .scalars()
        .all()
    )
    # Gastos compartidos que tocan a este bus: la PARTE (monto_parte) que le toca.
    shared_rows = (
        await db.execute(
            select(Expense, ExpenseBus.monto_parte)
            .join(ExpenseBus, ExpenseBus.expense_id == Expense.id)
            .where(Expense.user_id == user_id)
            .where(ExpenseBus.bus_id == bus_id)
            .where(Expense.fecha >= desde)
            .where(Expense.fecha <= hasta)
        )
    ).all()
    extras = list(
        (
            await db.execute(
                select(ExtraIncome)
                .where(ExtraIncome.user_id == user_id)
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
            .where(MonthlyNote.user_id == user_id)
            .where(MonthlyNote.bus_id == bus_id)
            .where(MonthlyNote.year == year)
            .where(MonthlyNote.month == month)
        )
    ).scalar_one_or_none()

    # Cargar Tarifas del bus que solapan con el mes. Sirven de fallback
    # para calcular la tarifa vigente de días SIN DailyRecord (ej. días
    # futuros que aún no marcaste). Los días con record ya tienen
    # `tarifa_aplicada` cargada arriba.
    tarifas = list(
        (
            await db.execute(
                select(Tarifa)
                .where(Tarifa.user_id == user_id)
                .where(Tarifa.bus_id == bus_id)
                .where(Tarifa.fecha_inicio <= hasta)
                .where(or_(Tarifa.fecha_fin.is_(None), Tarifa.fecha_fin >= desde))
                .order_by(Tarifa.fecha_inicio.desc())
            )
        )
        .scalars()
        .all()
    )

    def _tarifa_vigente_dia(dia: date) -> Decimal | None:
        for t in tarifas:
            if t.fecha_inicio <= dia and (
                t.fecha_fin is None or t.fecha_fin >= dia
            ):
                return t.valor
        return None

    records_by_date = {r.fecha: r for r in records}

    dias_trab = sum(1 for r in records if r.trabajado)
    dias_no = sum(1 for r in records if not r.trabajado)
    bruta_tarifa = sum(
        (r.tarifa_aplicada.valor for r in records if r.trabajado and r.tarifa_aplicada),
        Decimal("0"),
    )
    total_extras = sum((ei.monto for ei in extras), Decimal("0"))
    total_gastos = sum((e.monto for e in expenses), Decimal("0")) + sum(
        (parte for _, parte in shared_rows), Decimal("0")
    )
    bruta_total = bruta_tarifa + total_extras
    liquida = bruta_total - total_gastos

    # Tarifa del mes: primero la MonthlyRate explícita fijada por el
    # user (ese es su "voto oficial"). Si no hay, fallback a la vigente
    # al último día del mes. Sia responde con este valor cuando el user
    # pregunta "¿cuál es la tarifa?" — sin cálculos, sin promedios.
    from bovapp.models import MonthlyRate  # local import para evitar ciclos

    mr_row = (
        await db.execute(
            select(MonthlyRate)
            .where(MonthlyRate.user_id == user_id)
            .where(MonthlyRate.bus_id == bus_id)
            .where(MonthlyRate.year == year)
            .where(MonthlyRate.month == month)
        )
    ).scalar_one_or_none()
    if mr_row is not None:
        tarifa_mes_valor: Decimal | None = mr_row.valor
    else:
        t_fallback = await _tarifa_vigente_de(db, user_id, bus_id, hasta)
        tarifa_mes_valor = t_fallback.valor if t_fallback else None

    # Array por día — tarifa REALMENTE aplicada + estado trabajado.
    # Crítico para que Sia pueda responder preguntas del tipo
    # "¿cuál fue la tarifa del 12 de julio?" con el valor de ese día
    # específico (posiblemente un override), no con la del mes.
    days_out: list[dict] = []
    for d in range(1, last_day + 1):
        dia = date(year, month, d)
        r = records_by_date.get(dia)
        if r is not None and r.tarifa_aplicada is not None:
            tarifa_dia = r.tarifa_aplicada.valor
        else:
            tarifa_dia = _tarifa_vigente_dia(dia)
        days_out.append({
            "fecha": dia.isoformat(),
            "trabajado": r.trabajado if r is not None else None,
            "tarifa_valor": _money(tarifa_dia) if tarifa_dia is not None else None,
            "notas": r.notas if r is not None else None,
        })

    return {
        "bus": {"id": bus.id, "alias": bus.alias, "placa": bus.placa},
        "year": year,
        "month": month,
        "dias_trabajados": dias_trab,
        "dias_no_trabajados": dias_no,
        "dias_sin_registro": last_day - dias_trab - dias_no,
        "tarifa_mes_vigente": _money(tarifa_mes_valor) if tarifa_mes_valor else None,
        # `days` tiene la tarifa aplicada por día individual. Si el user
        # pregunta por un día específico (o rango), usar ESTA info, no
        # `tarifa_mes_vigente` (que es el valor "oficial" del mes y no
        # refleja overrides puntuales de tarifa por día).
        "days": days_out,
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
        ]
        + [
            {
                "id": e.id,
                "fecha": e.fecha.isoformat(),
                "descripcion": e.descripcion,
                "monto": _money(parte),
                "categoria": e.categoria.value,
                "compartido": True,
                "monto_total_factura": _money(e.monto),
            }
            for e, parte in shared_rows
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


async def _exec_query_dashboard(args: dict, db: AsyncSession, user_id: UUID) -> dict:
    desde = _parse_date(args["desde"])
    hasta = _parse_date(args["hasta"])
    bus_ids_raw = args.get("bus_ids")
    bus_ids = (
        [int(x) for x in bus_ids_raw]
        if isinstance(bus_ids_raw, list) and bus_ids_raw
        else None
    )

    monthly = await _monthly_totals(db, desde, hasta, bus_ids, user_id=user_id)
    total_trabajados = sum(v[0] for v in monthly.values())
    total_ingresos = sum((v[1] for v in monthly.values()), Decimal("0"))
    total_gastos = sum((v[2] for v in monthly.values()), Decimal("0"))

    bus_stmt = select(Bus).where(Bus.user_id == user_id).order_by(Bus.id)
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


async def _exec_query_projection(args: dict, db: AsyncSession, user_id: UUID) -> dict:
    """Proyecta promedio mensual basado en lookback meses."""

    months_ahead = int(args.get("months_ahead", 3))
    lookback = int(args.get("lookback", 6))
    bus_ids_raw = args.get("bus_ids")
    bus_ids = (
        [int(x) for x in bus_ids_raw]
        if isinstance(bus_ids_raw, list) and bus_ids_raw
        else None
    )

    today = today_lima()
    # Lookback termina el mes anterior al actual
    end_y = today.year if today.month > 1 else today.year - 1
    end_m = today.month - 1 if today.month > 1 else 12
    total = end_y * 12 + (end_m - 1) - (lookback - 1)
    start_y, start_m = total // 12, (total % 12) + 1
    desde = date(start_y, start_m, 1)
    hasta = date(end_y, end_m, cal.monthrange(end_y, end_m)[1])

    monthly = await _monthly_totals(db, desde, hasta, bus_ids, user_id=user_id)
    total_ingresos = sum((v[1] for v in monthly.values()), Decimal("0"))
    total_gastos = sum((v[2] for v in monthly.values()), Decimal("0"))
    avg_ingresos = (total_ingresos / lookback).quantize(Decimal("0.01"))
    avg_gastos = (total_gastos / lookback).quantize(Decimal("0.01"))

    puntos = []
    y, m = today.year, today.month
    for _ in range(months_ahead):
        puntos.append({
            "year": y,
            "month": m,
            "ingresos_estimados": _money(avg_ingresos),
            "gastos_estimados": _money(avg_gastos),
            "ganancia_estimada": _money(avg_ingresos - avg_gastos),
        })
        m += 1
        if m > 12:
            m = 1
            y += 1

    return {
        "lookback_months": lookback,
        "months_ahead": months_ahead,
        "promedio_mensual_ingresos": _money(avg_ingresos),
        "promedio_mensual_gastos": _money(avg_gastos),
        "promedio_mensual_ganancia": _money(avg_ingresos - avg_gastos),
        "puntos": puntos,
    }


# ─────────────────────────── tools: escritura ───────────────────────────


_CATEGORY_ACCENTS = str.maketrans("áéíóúü", "aeiouu")
# Sinónimos claros que el modelo/STT suele mandar fuera del enum.
_CATEGORY_SYNONYMS = {
    "gasolina": "combustible",
    "petroleo": "combustible",
    "diesel": "combustible",
    "grifo": "combustible",
    "llanta": "llantas",
    "neumatico": "llantas",
    "neumaticos": "llantas",
    "repuesto": "repuestos",
    "soat": "soat_seguro",
    "seguro": "soat_seguro",
    "adelanto": "adelanto_sueldo",
    "adelanto_de_sueldo": "adelanto_sueldo",
}


def _normalize_expense_category(raw: Any) -> ExpenseCategory:
    """Categoría tolerante a mayúsculas, tildes, plural y sinónimos obvios.

    Antes "peajes" o "Peaje" no matcheaban el enum ("peaje") y caían a
    "otro": la card salía con la categoría equivocada. Lo que de verdad no se
    reconoce sigue cayendo a OTRO (sin error, ver comentario en el caller).
    """
    s = str(raw or "").strip().lower().translate(_CATEGORY_ACCENTS)
    s = re.sub(r"[\s\-]+", "_", s)
    candidates = [s, _CATEGORY_SYNONYMS.get(s)]
    if s.endswith("es"):
        candidates.append(s[:-2])
    if s.endswith("s"):
        candidates.append(s[:-1])
    for cand in candidates:
        if not cand:
            continue
        cand = _CATEGORY_SYNONYMS.get(cand, cand)
        try:
            return ExpenseCategory(cand)
        except ValueError:
            continue
    return ExpenseCategory.OTRO


async def _exec_register_expense(
    args: dict, db: AsyncSession, user_id: UUID, *, dry_run: bool = False
) -> dict:
    """Registra un gasto. Si `dry_run=True`, NO persiste — solo valida y devuelve
    cómo se vería el result. Pensado para el asistente rápido por voz: Sia
    interpreta y muestra preview, el user confirma con un click separado que
    llama al endpoint /api/voice/confirm para hacer el guardado real."""
    # Determinar alcance (explícito o inferido).
    scope, err = _parse_scope(args)
    if scope is None:
        return {"error": err}

    # Categoría TOLERANTE: si el modelo manda una que no está en el enum (ej.
    # el STT entendió "reparto" en vez de "reparación" y el modelo la copió),
    # NO erroramos → caemos a "otro". Errorear hacía que el agente por voz
    # reintentara la tool en otra ronda (round-trips extra = spikes de latencia
    # de +10s). Con "otro" el dry_run sale al toque y la card muestra la
    # categoría para que el usuario la corrija si hace falta. Coincide con la
    # regla del prompt ("categoría fuera del enum → otro").
    categoria = _normalize_expense_category(args.get("categoria"))

    try:
        monto = Decimal(str(args["monto"]))
    except Exception:
        return {"error": "monto inválido"}
    # Un gasto de S/ 0 no tiene sentido y era un bug real: si el usuario no dio
    # el monto, el modelo "asumía" 0 y se registraba una card de S/ 0. Lo
    # rechazamos → el agente tiene que PREGUNTAR el monto en vez de inventar 0.
    if monto <= 0:
        return {
            "error": (
                "Falta el monto del gasto (tiene que ser mayor a 0). "
                "Pregúntale al usuario cuánto fue en vez de registrar S/ 0."
            )
        }
    fecha = _parse_date(args["fecha"])
    descripcion = str(args["descripcion"])

    # ─── un_bus / extracurricular: gasto directo ───
    if scope == ExpenseScope.UN_BUS:
        bus, err = await _resolve_bus(args, db, user_id)
        if bus is None:
            return {"error": err}
        if dry_run:
            return _expense_preview(
                scope=ExpenseScope.UN_BUS,
                fecha=fecha,
                monto=monto,
                categoria=categoria,
                descripcion=descripcion,
                bus=bus,
                shares=[],
            )
        expense = Expense(
            user_id=user_id,
            bus_id=bus.id,
            fecha=fecha,
            descripcion=descripcion,
            monto=monto,
            categoria=categoria,
            scope=ExpenseScope.UN_BUS,
            created_by="chat",
        )
        db.add(expense)
        await db.commit()
        await db.refresh(expense)
        return _expense_result(expense, [], bus=bus)

    if scope == ExpenseScope.EXTRACURRICULAR:
        if dry_run:
            return _expense_preview(
                scope=ExpenseScope.EXTRACURRICULAR,
                fecha=fecha,
                monto=monto,
                categoria=categoria,
                descripcion=descripcion,
                bus=None,
                shares=[],
            )
        expense = Expense(
            user_id=user_id,
            bus_id=None,
            fecha=fecha,
            descripcion=descripcion,
            monto=monto,
            categoria=categoria,
            scope=ExpenseScope.EXTRACURRICULAR,
            created_by="chat",
        )
        db.add(expense)
        await db.commit()
        await db.refresh(expense)
        return _expense_result(expense, [])

    # ─── varios_buses / todos_los_buses: con reparto ───
    shares, err = await _resolve_bus_shares(args, db, user_id, monto, scope)
    if shares is None:
        return {"error": err or "no se pudo resolver el reparto"}
    suma = sum((p for _, p in shares), Decimal("0"))
    if suma != monto:
        return {
            "error": (
                f"El reparto suma S/ {suma} pero el monto del gasto es S/ {monto}. "
                "Ajusta las partes (o pasa los items sin monto_parte para reparto "
                "equitativo)."
            )
        }

    if dry_run:
        return _expense_preview(
            scope=scope,
            fecha=fecha,
            monto=monto,
            categoria=categoria,
            descripcion=descripcion,
            bus=None,
            shares=shares,
        )

    expense = Expense(
        user_id=user_id,
        bus_id=None,
        fecha=fecha,
        descripcion=descripcion,
        monto=monto,
        categoria=categoria,
        scope=scope,
        created_by="chat",
    )
    db.add(expense)
    await db.flush()  # asigna expense.id
    for bid, parte in shares:
        db.add(ExpenseBus(expense_id=expense.id, bus_id=bid, monto_parte=parte))
    await db.commit()
    await db.refresh(expense)
    return _expense_result(expense, shares)


def _expense_preview(
    *,
    scope: ExpenseScope,
    fecha: date,
    monto: Decimal,
    categoria: ExpenseCategory,
    descripcion: str,
    bus: Bus | None,
    shares: list[tuple[int, Decimal]],
) -> dict:
    """Resultado JSON del MODO PREVIEW (dry_run) — mismo shape que el resultado
    final pero con `preview: True` y sin `id`. El cliente lo usa para mostrar
    la card y luego mandar los `args` originales a /api/voice/confirm para
    persistir.

    Nota: importamos `date` localmente porque está en module scope arriba.
    """
    out: dict[str, Any] = {
        "ok": True,
        "preview": True,
        "scope": scope.value,
        "fecha": fecha.isoformat(),
        "monto": _money(monto),
        "categoria": categoria.value,
        "descripcion": descripcion,
        "bus_id": bus.id if bus else None,
    }
    if bus is not None:
        out["bus_placa"] = bus.placa
        out["bus_alias"] = bus.alias
    if shares:
        out["buses"] = [
            {"bus_id": bid, "monto_parte": _money(parte)} for bid, parte in shares
        ]
    return out


def _expense_result(
    expense: Expense,
    shares: list[tuple[int, Decimal]],
    bus: Bus | None = None,
) -> dict:
    """Resultado JSON estándar para devolverle al LLM tras registrar un gasto.

    `bus` opcional: cuando el scope es UN_BUS y tenemos el objeto cargado,
    incluimos `bus_placa` y `bus_alias` para que la app móvil pueda mostrar
    la card sin tener que hacer otra request al backend.
    """
    out: dict[str, Any] = {
        "ok": True,
        "id": expense.id,
        "scope": expense.scope.value,
        "fecha": expense.fecha.isoformat(),
        "monto": _money(expense.monto),
        "categoria": expense.categoria.value,
        "descripcion": expense.descripcion,
        "bus_id": expense.bus_id,
    }
    if bus is not None:
        out["bus_placa"] = bus.placa
        out["bus_alias"] = bus.alias
    if shares:
        out["buses"] = [
            {"bus_id": bid, "monto_parte": _money(parte)} for bid, parte in shares
        ]
    return out


async def _exec_register_extra_income(
    args: dict, db: AsyncSession, user_id: UUID, *, dry_run: bool = False
) -> dict:
    """Registra ingreso extra. dry_run=True solo valida y devuelve preview."""
    bus, err = await _resolve_bus(args, db, user_id)
    if bus is None:
        return {"error": err}
    bus_id = bus.id

    fecha = _parse_date(args["fecha"])
    descripcion = str(args["descripcion"])
    try:
        monto = Decimal(str(args["monto"]))
    except Exception:
        return {"error": "monto inválido"}
    # Igual que en gastos (y que la API web, gt=0): sin monto no se inventa 0.
    if monto <= 0:
        return {
            "error": (
                "Falta el monto del ingreso (tiene que ser mayor a 0). "
                "Pregúntale al usuario cuánto fue en vez de registrar S/ 0."
            )
        }

    if dry_run:
        return {
            "ok": True,
            "preview": True,
            "fecha": fecha.isoformat(),
            "monto": _money(monto),
            "descripcion": descripcion,
            "bus_id": bus.id,
            "bus_placa": bus.placa,
            "bus_alias": bus.alias,
        }

    ei = ExtraIncome(
        user_id=user_id,
        bus_id=bus_id,
        fecha=fecha,
        descripcion=descripcion,
        monto=monto,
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
        "bus_id": bus.id,
        "bus_placa": bus.placa,
        "bus_alias": bus.alias,
    }


async def _exec_mark_day(
    args: dict, db: AsyncSession, user_id: UUID, *, dry_run: bool = False
) -> dict:
    """Marca día trabajado/no trabajado. dry_run=True solo valida y preview."""
    fecha = _parse_date(args["fecha"])
    trabajado = bool(args["trabajado"])

    bus, err = await _resolve_bus(args, db, user_id)
    if bus is None:
        return {"error": err}
    bus_id = bus.id

    existing = (
        await db.execute(
            select(DailyRecord)
            .where(DailyRecord.user_id == user_id)
            .where(DailyRecord.bus_id == bus_id)
            .where(DailyRecord.fecha == fecha)
        )
    ).scalar_one_or_none()

    tarifa = await _tarifa_vigente_de(db, user_id, bus_id, fecha)
    tarifa_id = tarifa.id if tarifa else None

    if dry_run:
        return {
            "ok": True,
            "preview": True,
            "action": "would_update" if existing is not None else "would_create",
            "trabajado": trabajado,
            "fecha": fecha.isoformat(),
            "status": "worked" if trabajado else "not_worked",
            "bus_id": bus.id,
            "bus_placa": bus.placa,
            "bus_alias": bus.alias,
            "monto": _money(tarifa.valor) if (trabajado and tarifa) else None,
        }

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
            "fecha": fecha.isoformat(),
            "status": "worked" if trabajado else "not_worked",
            "bus_id": bus.id,
            "bus_placa": bus.placa,
            "bus_alias": bus.alias,
            "monto": _money(tarifa.valor) if (trabajado and tarifa) else None,
        }

    record = DailyRecord(
        user_id=user_id,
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
        "fecha": fecha.isoformat(),
        "status": "worked" if trabajado else "not_worked",
        "bus_id": bus.id,
        "bus_placa": bus.placa,
        "bus_alias": bus.alias,
        "monto": _money(tarifa.valor) if (trabajado and tarifa) else None,
    }


async def _exec_set_day_note(args: dict, db: AsyncSession, user_id: UUID) -> dict:
    fecha = _parse_date(args["fecha"])
    notas = args.get("notas")
    bus, err = await _resolve_bus(args, db, user_id)
    if bus is None:
        return {"error": err}
    bus_id = bus.id

    record = (
        await db.execute(
            select(DailyRecord)
            .where(DailyRecord.user_id == user_id)
            .where(DailyRecord.bus_id == bus_id)
            .where(DailyRecord.fecha == fecha)
        )
    ).scalar_one_or_none()
    if record is None:
        return {
            "error": (
                "Ese día no tiene registro todavía. Márcalo primero como "
                "trabajado/no trabajado (mark_day) y después agrega la nota."
            )
        }
    record.notas = notas.strip() if isinstance(notas, str) and notas.strip() else None
    await db.commit()
    return {"ok": True, "record_id": record.id, "notas": record.notas}


async def _exec_set_month_note(args: dict, db: AsyncSession, user_id: UUID) -> dict:
    year = int(args["year"])
    month = int(args["month"])
    contenido = str(args["contenido"])

    bus, err = await _resolve_bus(args, db, user_id)
    if bus is None:
        return {"error": err}
    bus_id = bus.id

    existing = (
        await db.execute(
            select(MonthlyNote)
            .where(MonthlyNote.user_id == user_id)
            .where(MonthlyNote.bus_id == bus_id)
            .where(MonthlyNote.year == year)
            .where(MonthlyNote.month == month)
        )
    ).scalar_one_or_none()
    if existing:
        existing.contenido = contenido
        await db.commit()
        return {"ok": True, "action": "updated", "id": existing.id}
    note = MonthlyNote(
        user_id=user_id, bus_id=bus_id, year=year, month=month, contenido=contenido
    )
    db.add(note)
    await db.commit()
    await db.refresh(note)
    return {"ok": True, "action": "created", "id": note.id}


# ─────────────────────────── tools: tarifa ───────────────────────────


async def _exec_change_tarifa(
    args: dict, db: AsyncSession, user_id: UUID, *, dry_run: bool = False
) -> dict:
    """Aplica nueva tarifa al rango [fecha_inicio, fecha_fin]. Reasigna records.

    Implementa la lógica inline (sin reusar el endpoint HTTP) para no depender
    de Depends de auth en este context.

    `dry_run=True`: NO modifica nada. Solo valida los datos y devuelve un
    preview con la nueva tarifa propuesta. El cálculo de cuáles records
    cambiarían NO se hace (sería caro y el usuario ya entendió el cambio).
    """
    bus, err = await _resolve_bus(args, db, user_id)
    if bus is None:
        return {"error": err}
    bus_id = bus.id

    n_inicio = _parse_date(args["fecha_inicio"])
    n_fin = _parse_date(args["fecha_fin"]) if args.get("fecha_fin") else None
    try:
        nuevo_valor = Decimal(str(args["nuevo_valor"]))
    except Exception:
        return {"error": "nuevo_valor inválido"}
    if nuevo_valor <= 0:
        return {"error": "La tarifa tiene que ser mayor a 0. Pregúntale al usuario cuánto es."}
    if n_fin is not None and n_fin < n_inicio:
        return {"error": "fecha_fin no puede ser anterior a fecha_inicio"}
    # Default = preservar, igual que el endpoint HTTP. Sia puede pasarlo
    # en args si el user pide explícitamente sobrescribir los overrides.
    preserve_day_overrides = bool(args.get("preserve_day_overrides", True))

    if dry_run:
        return {
            "ok": True,
            "preview": True,
            "bus_id": bus.id,
            "bus_placa": bus.placa,
            "bus_alias": bus.alias,
            "nueva_tarifa": _money(nuevo_valor),
            "vigente_desde": n_inicio.isoformat(),
            "vigente_hasta": n_fin.isoformat() if n_fin else None,
        }

    n_fin_eff = n_fin if n_fin is not None else INFINITY

    stmt = (
        select(Tarifa)
        .where(Tarifa.user_id == user_id)
        .where(Tarifa.bus_id == bus_id)
        .where(or_(Tarifa.fecha_fin.is_(None), Tarifa.fecha_fin >= n_inicio))
    )
    if n_fin is not None:
        stmt = stmt.where(Tarifa.fecha_inicio <= n_fin)
    overlapping = list((await db.execute(stmt)).scalars().all())

    modified = 0
    deleted = 0
    to_add: list[Tarifa] = []
    preserved_dates: set[date] = set()

    for t in overlapping:
        if (
            preserve_day_overrides
            and t.fecha_fin is not None
            and t.fecha_inicio == t.fecha_fin
        ):
            preserved_dates.add(t.fecha_inicio)
            continue
        t_inicio = t.fecha_inicio
        t_fin_eff = t.fecha_fin if t.fecha_fin is not None else INFINITY
        starts_inside = t_inicio >= n_inicio
        ends_inside = t_fin_eff <= n_fin_eff
        if starts_inside and ends_inside:
            await db.delete(t)
            deleted += 1
        elif not starts_inside and ends_inside:
            t.fecha_fin = n_inicio - timedelta(days=1)
            modified += 1
        elif starts_inside and not ends_inside:
            assert n_fin is not None
            t.fecha_inicio = n_fin + timedelta(days=1)
            modified += 1
        else:
            assert n_fin is not None
            original_fin = t.fecha_fin
            t.fecha_fin = n_inicio - timedelta(days=1)
            modified += 1
            to_add.append(
                Tarifa(
                    user_id=user_id,
                    bus_id=t.bus_id,
                    valor=t.valor,
                    fecha_inicio=n_fin + timedelta(days=1),
                    fecha_fin=original_fin,
                )
            )

    new_t = Tarifa(
        user_id=user_id,
        bus_id=bus_id,
        valor=nuevo_valor,
        fecha_inicio=n_inicio,
        fecha_fin=n_fin,
    )
    db.add(new_t)
    for t in to_add:
        db.add(t)
    await db.flush()

    rec_stmt = (
        select(DailyRecord)
        .where(DailyRecord.user_id == user_id)
        .where(DailyRecord.bus_id == bus_id)
        .where(DailyRecord.fecha >= n_inicio)
    )
    if n_fin is not None:
        rec_stmt = rec_stmt.where(DailyRecord.fecha <= n_fin)
    records = list((await db.execute(rec_stmt)).scalars().all())
    affected = 0
    for r in records:
        if r.fecha in preserved_dates:
            continue
        r.tarifa_aplicada_id = new_t.id
        affected += 1

    # Propagar a MonthlyRate para meses completos (misma semántica que
    # el endpoint HTTP `/api/tarifas/change`). Import local para evitar
    # ciclo entre tool_executor ↔ api.tarifas.
    from bovapp.api.tarifas import (
        _months_fully_covered,
        _upsert_monthly_rates_for_covered_months,
    )
    covered_months = _months_fully_covered(n_inicio, n_fin_eff)
    await _upsert_monthly_rates_for_covered_months(
        db,
        user_id=user_id,
        bus_id=bus_id,
        covered_months=covered_months,
        valor=nuevo_valor,
    )

    await db.commit()
    await db.refresh(new_t)
    return {
        "ok": True,
        "tarifa_id": new_t.id,
        "nuevo_valor": _money(new_t.valor),
        "registros_reasignados": affected,
        "tarifas_modificadas": modified,
        "tarifas_eliminadas": deleted,
        "meses_actualizados": len(covered_months),
    }


# ─────────────────────────── tools: borrado ───────────────────────────


async def _exec_delete_expense(args: dict, db: AsyncSession, user_id: UUID) -> dict:
    expense_id = int(args["expense_id"])
    expense = await db.get(Expense, expense_id)
    if expense is None or expense.user_id != user_id:
        return {"error": f"Gasto id={expense_id} no existe"}
    snap = {
        "id": expense.id,
        "descripcion": expense.descripcion,
        "monto": _money(expense.monto),
    }
    await db.delete(expense)
    await db.commit()
    return {"ok": True, "deleted": snap}


async def _exec_delete_extra_income(args: dict, db: AsyncSession, user_id: UUID) -> dict:
    eid = int(args["extra_income_id"])
    ei = await db.get(ExtraIncome, eid)
    if ei is None or ei.user_id != user_id:
        return {"error": f"Ingreso extra id={eid} no existe"}
    snap = {"id": ei.id, "descripcion": ei.descripcion, "monto": _money(ei.monto)}
    await db.delete(ei)
    await db.commit()
    return {"ok": True, "deleted": snap}


# ─────────────────────── tools: documentos / PDFs ───────────────────────


async def _exec_generate_document(args: dict, db: AsyncSession, user_id: UUID) -> dict:
    """Genera PDF/PPTX y devuelve el download_url."""
    from bovapp.services.documents import (
        DocumentRenderError,
        generate_document,
        make_filename,
    )
    from bovapp.services.generated_docs import save_generated

    fmt = args.get("format", "pdf")
    if fmt not in ("pdf", "pptx"):
        return {"error": f"format inválido: {fmt}"}
    base_name = args.get("base_name") or "reporte"
    pptx_mode = args.get("pptx_mode", "editable")
    slides = args.get("slides") or []
    if not slides:
        return {"error": "Lista de slides vacía"}

    try:
        data, _ct = await generate_document(slides, format=fmt, pptx_mode=pptx_mode)
    except DocumentRenderError as exc:
        return {"error": f"No se pudo generar el documento: {exc}"}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"Error inesperado generando documento: {exc}"}

    filename = make_filename(fmt, base_name)
    meta = save_generated(data, filename=filename, format=fmt)
    return {
        "ok": True,
        "download_id": meta.download_id,
        "download_url": f"/api/documents/{meta.download_id}/download",
        "filename": meta.filename,
        "format": meta.format,
        "size_bytes": meta.size_bytes,
        "expires_at": meta.expires_at,
        "slides_generated": len(slides),
    }


async def _exec_generate_business_document(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Genera un documento de negocio (contrato/cotización/carta) en DOCX y/o
    PDF a partir del contenido Markdown que el LLM escribió. Aplica la hoja
    membretada del usuario si la tiene en su BusinessProfile.

    Devuelve una lista de descargas (uno por formato pedido), cada una con su
    propio `download_id` para que el frontend muestre la tarjeta de descarga.
    """
    from bovapp.models import BusinessProfile
    from bovapp.services.business_docs import (
        BusinessDocError,
        generate_business_document,
        make_business_doc_filename,
    )
    from bovapp.services.generated_docs import save_generated

    content_md = str(args.get("content_markdown") or "").strip()
    base_name = str(args.get("base_name") or "documento").strip() or "documento"
    doc_type = str(args.get("doc_type") or "documento").strip() or "documento"
    formats_raw = args.get("formats") or ["docx", "pdf"]
    if not isinstance(formats_raw, list):
        formats_raw = ["docx", "pdf"]
    formats = [f for f in formats_raw if f in ("docx", "pdf")]
    if not formats:
        formats = ["docx", "pdf"]

    if not content_md:
        return {"error": "content_markdown vacío — necesito el contenido del documento"}

    # Cargar el BusinessProfile del user (puede no existir o estar incompleto)
    bp = (
        await db.execute(
            select(BusinessProfile).where(BusinessProfile.user_id == user_id)
        )
    ).scalar_one_or_none()

    try:
        result = await generate_business_document(
            content_markdown=content_md,
            business_profile=bp,
            formats=formats,  # type: ignore[arg-type]
        )
    except BusinessDocError as exc:
        return {"error": f"No se pudo generar el documento: {exc}"}
    except Exception as exc:  # noqa: BLE001
        return {"error": f"Error inesperado generando documento: {exc}"}

    downloads: list[dict[str, Any]] = []
    if result.docx_bytes is not None:
        filename = make_business_doc_filename("docx", base_name)
        meta = save_generated(result.docx_bytes, filename=filename, format="docx")
        downloads.append({
            "format": "docx",
            "download_id": meta.download_id,
            "download_url": f"/api/documents/{meta.download_id}/download",
            "filename": meta.filename,
            "size_bytes": meta.size_bytes,
            "expires_at": meta.expires_at,
        })
    if result.pdf_bytes is not None:
        filename = make_business_doc_filename("pdf", base_name)
        meta = save_generated(result.pdf_bytes, filename=filename, format="pdf")
        downloads.append({
            "format": "pdf",
            "download_id": meta.download_id,
            "download_url": f"/api/documents/{meta.download_id}/download",
            "filename": meta.filename,
            "size_bytes": meta.size_bytes,
            "expires_at": meta.expires_at,
        })

    if not downloads:
        return {"error": "No se generó ningún archivo"}

    out: dict[str, Any] = {
        "ok": True,
        "doc_type": doc_type,
        "base_name": base_name,
        "downloads": downloads,
        "used_letterhead": bool(bp and bp.letterhead_path),
    }
    # Si el PDF falló pero el DOCX salió OK, informamos al LLM para que
    # avise al usuario que solo está el DOCX disponible.
    if result.pdf_error and "pdf" in formats:
        out["pdf_warning"] = (
            f"El PDF no se pudo generar (LibreOffice falló: {result.pdf_error[:200]}). "
            "Solo el DOCX está disponible. Avísale al usuario que descargue el DOCX y "
            "lo exporte a PDF desde Word si necesita el formato PDF."
        )
    return out


async def _exec_generate_slide_preview(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Renderiza cada slide a HTML embebido y guarda el conjunto como preview.

    El frontend usa el `preview_id` devuelto para mostrar el carrusel inline
    en el chat. Cuando el usuario aprieta el botón de descarga, llama al
    endpoint REST que toma este preview y genera el PDF/PPTX final.

    Aplica el logo del usuario (si lo tiene en BusinessProfile.logo_path) a
    cada slide del preview — como background semi-transparente en la portada
    y como mini-watermark en la esquina superior derecha del resto.
    """
    from bovapp.models import BusinessProfile
    from bovapp.services.documents import (
        DocumentRenderError,
        load_logo_data_url,
        render_slide_html,
    )
    from bovapp.services.slide_previews import SlidePreviewItem, save_preview

    slides = args.get("slides") or []
    if not isinstance(slides, list) or not slides:
        return {"error": "Lista de slides vacía"}

    base_name = str(args.get("base_name") or "presentacion").strip() or "presentacion"

    # Cargar el logo del user UNA VEZ (compartido entre todos los slides).
    bp = (
        await db.execute(
            select(BusinessProfile).where(BusinessProfile.user_id == user_id)
        )
    ).scalar_one_or_none()
    logo_data_url = await load_logo_data_url(bp)

    rendered: list[SlidePreviewItem] = []
    for i, slide in enumerate(slides):
        if not isinstance(slide, dict):
            return {"error": f"Slide #{i} no es un objeto válido"}
        template_id = slide.get("template")
        data = slide.get("data") or {}
        if not template_id or not isinstance(template_id, str):
            return {"error": f"Slide #{i} sin 'template' válido"}
        if not isinstance(data, dict):
            return {"error": f"Slide #{i} con 'data' inválido (debe ser objeto)"}
        try:
            # embed_assets=True para que el iframe del frontend muestre el HTML
            # sin depender de paths file:// que el browser rechazaría por CORS.
            html = render_slide_html(
                template_id, data, embed_assets=True, logo_data_url=logo_data_url
            )
        except DocumentRenderError as exc:
            return {
                "error": f"No se pudo renderizar el slide #{i}: {exc}",
                "slide_index": i,
                "template": template_id,
            }
        rendered.append(
            SlidePreviewItem(
                index=i,
                template=template_id,
                data=data,
                html=html,
            )
        )

    preview = save_preview(
        user_id=str(user_id),
        slides=rendered,
        base_name=base_name,
    )
    return {
        "ok": True,
        "preview_id": preview.preview_id,
        "slides_count": preview.slides_count,
        "base_name": preview.base_name,
        "expires_at": preview.expires_at,
        # El frontend usa esto como hint visual del menú de descarga
        "available_formats": ["pdf", "pptx"],
    }


async def _exec_generar_preliminar_factura(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Genera la PRELIMINAR de una factura con el monto del calendario.

    La lógica vive en `services/preliminares_bovapp.py` (integración) y en el
    núcleo `services/preliminares/` (cálculo y PDF). Devuelve `downloads` con
    la misma forma que `generate_business_document`.
    """
    from bovapp.services.preliminares_bovapp import herramienta_generar_preliminar

    return await herramienta_generar_preliminar(args, db, user_id)


async def _exec_confirm_data_for_document(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Declarativa: devuelve el summary para que el LLM lo presente al usuario."""
    summary = str(args.get("summary") or "").strip()
    fmt = args.get("format_pending", "pdf")
    if not summary:
        return {"error": "summary vacío"}
    return {
        "ok": True,
        "awaiting_confirmation": True,
        "summary": summary,
        "format_pending": fmt,
        "render_as_user_question": True,
    }


async def _exec_get_business_profile(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Devuelve los datos del BusinessProfile del usuario actual."""
    from bovapp.models import BusinessProfile

    bp = (
        await db.execute(
            select(BusinessProfile).where(BusinessProfile.user_id == user_id)
        )
    ).scalar_one_or_none()
    if bp is None:
        return {
            "warning": (
                "El usuario todavía no completó su perfil de negocio. Pídele que "
                "lo llene desde la sección 'Mi empresa' antes de generar documentos."
            ),
            "exists": False,
        }
    return {
        "exists": True,
        "razon_social": bp.razon_social,
        "ruc": bp.ruc,
        "giro_negocio": bp.giro_negocio,
        "regimen_tributario": bp.regimen_tributario,
        "direccion": bp.direccion,
        "ciudad": bp.ciudad,
        "provincia": bp.provincia,
        "telefono": bp.telefono,
        "email": bp.email,
        "representante": {
            "primer_nombre": bp.rep_primer_nombre,
            "segundo_nombre": bp.rep_segundo_nombre,
            "tercer_nombre": bp.rep_tercer_nombre,
            "apellido_paterno": bp.rep_apellido_paterno,
            "apellido_materno": bp.rep_apellido_materno,
            "nombre_completo": bp.nombre_completo_representante,
            "dni": bp.rep_dni,
            "cargo": bp.rep_cargo,
        },
        "bancario": {
            "cuenta": bp.cuenta_bancaria,
            "cci": bp.cci,
        },
        "assets": {
            "tiene_logo": bool(bp.logo_path),
            "tiene_hoja_membretada": bool(bp.letterhead_path),
            "hoja_membretada_tipo": bp.letterhead_mime,
        },
    }


async def _describe_image_with_vision(
    content: bytes, mime: str, query: str | None = None
) -> str:
    """Pasa una imagen a GPT-4o Vision y devuelve una descripción detallada de
    lo que ve. Si `query` viene, se usa como prompt; sino una descripción
    genérica. Devuelve string vacío si Vision falla."""
    import base64

    from bovapp.config import get_settings
    from bovapp.services.llm_clients import LLMError, openai_client

    settings = get_settings()
    model = getattr(settings, "openai_vision_model", None) or "gpt-4o"

    user_prompt = (query or "").strip() or (
        "Describe en detalle lo que ves en la imagen. Si hay texto, transcríbelo "
        "literalmente. Si es un gráfico, tabla o documento, extrae sus datos "
        "principales. Sé preciso y conciso."
    )
    b64 = base64.b64encode(content).decode("ascii")
    try:
        response = await openai_client().chat(
            model=model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:{mime};base64,{b64}",
                                "detail": "high",
                            },
                        },
                    ],
                }
            ],
            temperature=0.2,
            max_tokens=4000,  # ↑ era 1500 (análisis de imagen Vision).
        )
    except LLMError as exc:
        return f"[No pude analizar la imagen con Vision: {exc}]"
    return (response["choices"][0]["message"].get("content") or "").strip()


_IMAGE_MIME_BY_EXT = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "heic": "image/heic",
    "heif": "image/heif",
    "gif": "image/gif",
    "bmp": "image/bmp",
}

# Si un PDF tiene <50 chars de texto total tras la extracción de PyMuPDF, lo
# consideramos "escaneado" (imagen) y caemos a Vision página por página.
_PDF_TEXT_VISION_THRESHOLD = 50
# Tope de páginas a procesar con Vision por PDF (acota el costo).
_PDF_VISION_MAX_PAGES = 5
# Safety cap para imágenes embebidas únicas (deduplicadas) en DOCX/PPTX/XLSX.
# 50 es generoso — solo aplica si el archivo tiene más imágenes ÚNICAS.
_EMBEDDED_IMAGES_SAFETY_CAP = 50


def _guess_image_mime(blob: bytes) -> str:
    """Detección MIME por magic bytes (suficiente para los formatos comunes)."""
    if blob.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if blob.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if blob.startswith(b"GIF8"):
        return "image/gif"
    if blob[:4] == b"RIFF" and blob[8:12] == b"WEBP":
        return "image/webp"
    if blob[:2] == b"BM":
        return "image/bmp"
    return "image/png"


def _location_label(file_type: str, page_idx: int) -> str:
    if file_type == "pptx":
        return f"slide {page_idx + 1}"
    if file_type == "xlsx":
        return f"hoja #{page_idx + 1}"
    return "documento"


async def _describe_embedded_images(
    file_type: str, file_bytes: bytes, query: str | None
) -> dict[int, list[str]]:
    """Extrae imágenes embebidas de un DOCX/PPTX/XLSX y las describe con Vision.

    Aplica dedup por hash (skip de logos repetidos en cada slide) y un safety
    cap muy alto (50 únicas). Las llamadas a Vision se hacen EN PARALELO con
    asyncio.gather para que un PPTX con 20 imágenes no tarde 20 × tiempo.
    Devuelve un mapa {page_idx: [descripciones]}."""
    import asyncio
    import hashlib

    from bovapp.services.pdf_uploads import (
        extract_embedded_images_docx,
        extract_embedded_images_pptx,
        extract_embedded_images_xlsx,
    )

    extractor = {
        "docx": extract_embedded_images_docx,
        "pptx": extract_embedded_images_pptx,
        "xlsx": extract_embedded_images_xlsx,
    }.get(file_type)
    if extractor is None:
        return {}
    try:
        items = extractor(file_bytes)
    except Exception as exc:  # noqa: BLE001
        logger.warning("No pude extraer imágenes embebidas de %s: %s", file_type, exc)
        return {}
    if not items:
        return {}

    # 1) Dedup por hash y armar la lista de las únicas (con su page_idx).
    seen_hashes: set[str] = set()
    unique_items: list[tuple[int, bytes]] = []
    for page_idx, blob in items:
        sha = hashlib.sha256(blob).hexdigest()
        if sha in seen_hashes:
            continue
        seen_hashes.add(sha)
        unique_items.append((page_idx, blob))
        if len(unique_items) >= _EMBEDDED_IMAGES_SAFETY_CAP:
            break

    # 2) Lanzar TODAS las llamadas a Vision en paralelo.
    async def describe_one(blob: bytes) -> str:
        try:
            return await _describe_image_with_vision(
                blob, _guess_image_mime(blob), query=query
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Vision falló para una imagen embebida: %s", exc)
            return ""

    results = await asyncio.gather(*(describe_one(b) for _, b in unique_items))

    # 3) Agrupar por page_idx, conservando solo descripciones no vacías.
    descriptions: dict[int, list[str]] = {}
    for (page_idx, _), desc in zip(unique_items, results):
        if desc:
            descriptions.setdefault(page_idx, []).append(desc)
    return descriptions


async def _describe_pdf_pages_with_vision(
    content: bytes, query: str | None = None
) -> list[str]:
    """Rasteriza un PDF escaneado y pasa cada página a GPT-4o Vision EN PARALELO.
    Limita a las primeras `_PDF_VISION_MAX_PAGES` para acotar costo."""
    import asyncio

    import fitz  # PyMuPDF

    try:
        pdf = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:  # noqa: BLE001
        return [f"[No pude abrir el PDF para Vision: {exc}]"]

    try:
        total = len(pdf)
        # 1) Rasterizar todas las páginas a procesar (CPU local, rápido).
        page_images: list[bytes] = []
        for i in range(min(total, _PDF_VISION_MAX_PAGES)):
            page = pdf.load_page(i)
            pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0), alpha=False)
            page_images.append(pix.tobytes("png"))

        # 2) Llamar a Vision en paralelo para las páginas.
        async def describe_page(img_bytes: bytes) -> str:
            try:
                return await _describe_image_with_vision(
                    img_bytes, "image/png", query=query
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("Vision falló para una página del PDF: %s", exc)
                return "[No se pudo describir esta página]"

        page_descs = await asyncio.gather(
            *(describe_page(b) for b in page_images)
        )

        descriptions: list[str] = [
            f"=== Página {i + 1} ===\n{d}" for i, d in enumerate(page_descs)
        ]
        if total > _PDF_VISION_MAX_PAGES:
            descriptions.append(
                f"[Omití las páginas {_PDF_VISION_MAX_PAGES + 1}–{total} para "
                "acotar costos. Si necesitas analizar páginas específicas, pídele "
                "al usuario que las indique y vuelve a llamar la tool con `page=N`.]"
            )
        return descriptions
    finally:
        pdf.close()


async def _exec_analyze_uploaded_pdf(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Devuelve el contenido del archivo que el usuario adjuntó.

    Acepta PDF, DOCX, PPTX, XLSX/XLSM, XML o IMAGEN. Para imágenes (JPG/PNG/
    WebP/HEIC/...) pasa los bytes a GPT-4o Vision y devuelve una descripción
    visual en `full_text`. Opcional `query`: prompt específico de visión (solo
    aplica a imágenes; ej. "extrae el RUC y el monto").
    """
    from bovapp.services.pdf_uploads import get_file_bytes, get_metadata

    file_id = str(args.get("file_id") or "").strip()
    if not file_id:
        return {"error": "file_id requerido"}
    meta = get_metadata(file_id)
    if meta is None:
        return {
            "error": (
                f"No se encontró el archivo con id={file_id} (puede haber expirado, "
                "TTL 1h). Pídele al usuario que vuelva a adjuntarlo."
            )
        }

    # Imágenes: vision en vez de texto pre-extraído.
    if meta.file_type == "image":
        result = get_file_bytes(file_id)
        if result is None:
            return {"error": "No pude leer los bytes de la imagen."}
        content, _ = result
        ext = (meta.original_name.rsplit(".", 1)[-1] or "").lower()
        mime = _IMAGE_MIME_BY_EXT.get(ext, "image/jpeg")
        query = args.get("query")
        description = await _describe_image_with_vision(
            content, mime, query=str(query) if query else None
        )
        return {
            "ok": True,
            "file_id": meta.file_id,
            "file_type": "image",
            "original_name": meta.original_name,
            "total_pages": 1,
            "full_text": description
            or "[No se pudo analizar la imagen.]",
        }

    # DOCX/PPTX/XLSX: si tienen imágenes embebidas, las describimos con Vision
    # y las anexamos al texto del slide/hoja correspondiente. Esto cubre los
    # casos de "logos con info", screenshots dentro de un Word, charts visuales
    # en una hoja, etc. — sin importar si hay texto digital también.
    if meta.file_type in ("docx", "pptx", "xlsx"):
        result = get_file_bytes(file_id)
        if result is not None:
            file_bytes, _ = result
            query = args.get("query")
            try:
                img_descs = await _describe_embedded_images(
                    meta.file_type, file_bytes, str(query) if query else None
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Falla describiendo imágenes embebidas de %s: %s",
                    meta.file_type,
                    exc,
                )
                img_descs = {}
            if img_descs:
                # Anexar las descripciones al texto del slide/hoja correspondiente.
                for page_idx in sorted(img_descs.keys()):
                    location = _location_label(meta.file_type, page_idx)
                    blob_section = "\n\n".join(
                        f"[Imagen embebida en {location}]\n{d}"
                        for d in img_descs[page_idx]
                    )
                    if 0 <= page_idx < len(meta.pages_text):
                        meta.pages_text[page_idx] = (
                            (meta.pages_text[page_idx] or "") + "\n\n" + blob_section
                        ).strip()
                    else:
                        # DOCX tiene 1 entry; si page_idx escapa, lo metemos al final
                        if meta.pages_text:
                            meta.pages_text[-1] = (
                                (meta.pages_text[-1] or "") + "\n\n" + blob_section
                            ).strip()

    # PDFs escaneados: si PyMuPDF no extrajo texto utilizable, rasterizamos
    # las páginas y las pasamos a GPT-4o Vision.
    if meta.file_type == "pdf":
        total_text = sum(len((p or "").strip()) for p in meta.pages_text)
        if total_text < _PDF_TEXT_VISION_THRESHOLD:
            result = get_file_bytes(file_id)
            if result is None:
                return {"error": "No pude leer los bytes del PDF."}
            content, _ = result
            query = args.get("query")
            descriptions = await _describe_pdf_pages_with_vision(
                content, query=str(query) if query else None
            )
            return {
                "ok": True,
                "file_id": meta.file_id,
                "file_type": "pdf",
                "original_name": meta.original_name,
                "total_pages": meta.pages,
                "full_text": "\n\n".join(descriptions),
                "used_vision": True,
            }

    page = args.get("page")
    if page is not None:
        try:
            p = int(page)
        except (TypeError, ValueError):
            return {"error": f"page inválida: {page}"}
        if p < 1 or p > meta.pages:
            return {"error": f"page fuera de rango (1..{meta.pages})"}
        return {
            "ok": True,
            "file_id": meta.file_id,
            "file_type": meta.file_type,
            "original_name": meta.original_name,
            "total_pages": meta.pages,
            "page": p,
            "text": meta.pages_text[p - 1],
        }
    return {
        "ok": True,
        "file_id": meta.file_id,
        "file_type": meta.file_type,
        "original_name": meta.original_name,
        "total_pages": meta.pages,
        "full_text": meta.full_text,
    }


async def _exec_ask_report_format(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Tool de "side effect cero" cuyo único propósito es DISPARAR la tarjeta
    de elección de formato en el frontend. El agente la llama cuando el usuario
    pidió un "reporte/informe" sin especificar formato. La tarjeta muestra 3
    botones (slides / documento formal / ambos) que envían un mensaje
    automáticamente para que Sia proceda con el formato elegido.

    El agente DEBE cerrar el turno con un texto breve (ej. "¿Cómo lo quieres?")
    después de llamar esta tool — la tarjeta misma es la pregunta visual."""
    _ = db, user_id  # no toca BD
    topic = str(args.get("topic") or "").strip() or "el reporte"
    return {
        "ok": True,
        "kind": "format_choice",
        "topic": topic[:200],
    }


# ─────────────────────── tools: facturas (OCR) ───────────────────────


async def _exec_process_invoice(args: dict, db: AsyncSession, user_id: UUID) -> dict:
    """Lee una factura YA SUBIDA (el frontend la subió a POST /api/invoices y
    corrió el OCR al crearla) y devuelve sus datos extraídos + flags para que
    Sia los presente con los botones de acción.

    El `invoice_id` viene en el contexto de la instrucción cuando el usuario
    adjunta una factura al chat (ej: '[factura:42]').
    """
    from bovapp.models import Invoice

    raw_id = args.get("invoice_id")
    try:
        invoice_id = int(raw_id)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return {"error": f"invoice_id inválido: {raw_id!r}"}

    invoice = await db.get(Invoice, invoice_id)
    if invoice is None or invoice.user_id != user_id:
        return {
            "error": (
                f"No encontré la factura id={invoice_id}. Pídele al usuario que "
                "la vuelva a adjuntar."
            )
        }

    raw = invoice.raw_extracted or {}
    return {
        "ok": True,
        "invoice_id": invoice.id,
        "file_kind": invoice.file_kind.value,
        "kind": invoice.kind.value,
        "emisor_razon_social": invoice.emisor_razon_social,
        "emisor_ruc": invoice.emisor_ruc,
        "serie": invoice.serie,
        "numero": invoice.numero,
        "fecha_factura": (
            invoice.fecha_factura.isoformat() if invoice.fecha_factura else None
        ),
        "monto_total": (
            _money(invoice.monto_total) if invoice.monto_total is not None else None
        ),
        "moneda": invoice.moneda,
        "descripcion": invoice.descripcion,
        "confidence": invoice.confidence_score,
        "sugerencia_categoria": raw.get("sugerencia_categoria"),
        "notas_ocr": raw.get("notas_ocr"),
        "items": raw.get("items") or [],
        "needs_date": invoice.fecha_factura is None,
        "needs_bus": invoice.bus_id is None,
        "already_registered_as_expense_id": invoice.expense_id,
        "already_registered_as_income_id": invoice.extra_income_id,
    }


async def _exec_register_invoice_expense(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Registra una factura como GASTO: crea un Expense y lo vincula a la factura."""
    from bovapp.models import Invoice
    from bovapp.services.invoices import register_invoice_as_expense

    try:
        invoice_id = int(args["invoice_id"])
    except (KeyError, TypeError, ValueError):
        return {"error": "invoice_id requerido (entero)"}

    invoice = await db.get(Invoice, invoice_id)
    if invoice is None or invoice.user_id != user_id:
        return {"error": f"Factura id={invoice_id} no encontrada"}

    # Resolver alcance (explícito o inferido).
    scope, err = _parse_scope(args)
    if scope is None:
        return {"error": err}

    fecha = _parse_date(args["fecha"]) if args.get("fecha") else None
    monto = Decimal(str(args["monto"])) if args.get("monto") not in (None, "") else None
    # Para validar el reparto necesitamos saber el monto final (override o factura).
    monto_final = monto if monto is not None else invoice.monto_total

    categoria = None
    if args.get("categoria"):
        try:
            categoria = ExpenseCategory(args["categoria"])
        except ValueError:
            return {"error": f"Categoría '{args['categoria']}' inválida"}

    bus_id: int | None = None
    bus_shares_list: list[tuple[int, Decimal]] | None = None

    if scope == ExpenseScope.UN_BUS:
        bus, err = await _resolve_bus(args, db, user_id)
        if bus is None:
            return {"error": err}
        bus_id = bus.id
    elif scope in (ExpenseScope.VARIOS_BUSES, ExpenseScope.TODOS_LOS_BUSES):
        if monto_final is None:
            return {"error": "No puedo repartir: no hay monto (ni en la factura ni override)."}
        shares, err = await _resolve_bus_shares(
            args, db, user_id, Decimal(str(monto_final)), scope
        )
        if shares is None:
            return {"error": err or "no se pudo resolver el reparto"}
        bus_shares_list = shares
    # extracurricular: ni bus_id ni bus_shares

    try:
        expense = await register_invoice_as_expense(
            db,
            invoice=invoice,
            bus_id=bus_id,
            fecha=fecha,
            descripcion=args.get("descripcion"),
            monto=monto,
            categoria=categoria,
            scope=scope,
            bus_shares=bus_shares_list,
            created_by="chat",
        )
    except ValueError as exc:
        return {"error": str(exc)}

    out: dict[str, Any] = {
        "ok": True,
        "invoice_id": invoice.id,
        "expense_id": expense.id,
        "scope": expense.scope.value,
        "fecha": expense.fecha.isoformat(),
        "monto": _money(expense.monto),
        "categoria": expense.categoria.value,
        "descripcion": expense.descripcion,
        "bus_id": expense.bus_id,
    }
    if bus_shares_list:
        out["buses"] = [
            {"bus_id": bid, "monto_parte": _money(parte)}
            for bid, parte in bus_shares_list
        ]
    return out


async def _exec_register_invoice_income(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Registra una factura como INGRESO: crea un ExtraIncome y lo vincula.

    Bus es OBLIGATORIO. Si el usuario no lo dio, pregúntale antes de llamar."""
    from bovapp.models import Invoice
    from bovapp.services.invoices import register_invoice_as_income

    try:
        invoice_id = int(args["invoice_id"])
    except (KeyError, TypeError, ValueError):
        return {"error": "invoice_id requerido (entero)"}

    invoice = await db.get(Invoice, invoice_id)
    if invoice is None or invoice.user_id != user_id:
        return {"error": f"Factura id={invoice_id} no encontrada"}

    bus, err = await _resolve_bus(args, db, user_id)
    if bus is None:
        return {"error": err}

    fecha = _parse_date(args["fecha"]) if args.get("fecha") else None
    monto = Decimal(str(args["monto"])) if args.get("monto") not in (None, "") else None

    try:
        ei = await register_invoice_as_income(
            db,
            invoice=invoice,
            bus_id=bus.id,
            fecha=fecha,
            descripcion=args.get("descripcion"),
            monto=monto,
            created_by="chat",
        )
    except ValueError as exc:
        return {"error": str(exc)}

    return {
        "ok": True,
        "invoice_id": invoice.id,
        "extra_income_id": ei.id,
        "fecha": ei.fecha.isoformat(),
        "monto": _money(ei.monto),
        "descripcion": ei.descripcion,
        "bus_id": ei.bus_id,
    }


# ─────────────────────────── registry ───────────────────────────


# ─────────────────────────── Documentos (Fase 10.3) ───────────────────────────


async def _resolve_bus_id_from_alias(
    alias: str, db: AsyncSession, user_id: UUID
) -> int | None:
    """Resuelve un alias de bus ('k1r') al id numérico. None si no existe."""
    if not alias:
        return None
    bus = (
        await db.execute(
            select(Bus).where(
                Bus.user_id == user_id,
                func.lower(Bus.alias) == alias.lower().strip(),
            )
        )
    ).scalar_one_or_none()
    return bus.id if bus else None


def _doc_to_dict(
    doc: Document,
    *,
    user_buses: dict[int, str],
    include_text: bool = False,
) -> dict:
    """Serializa un Document a dict para devolver al LLM. `user_buses` es un
    map id→alias para enriquecer los links."""
    buses: list[dict] = []
    if doc.scope == DocumentScope.UN_BUS and doc.bus_id is not None:
        buses = [
            {"bus_id": doc.bus_id, "alias": user_buses.get(doc.bus_id, f"#{doc.bus_id}")}
        ]
    elif doc.scope == DocumentScope.TODOS_LOS_BUSES:
        buses = [
            {"bus_id": bid, "alias": alias} for bid, alias in user_buses.items()
        ]
    elif doc.bus_links:
        buses = [
            {
                "bus_id": bl.bus_id,
                "alias": user_buses.get(bl.bus_id, f"#{bl.bus_id}"),
            }
            for bl in doc.bus_links
        ]

    out: dict = {
        "id": doc.id,
        "name": doc.name,
        "description": doc.description,
        "fecha_subida": doc.fecha_subida.isoformat() if doc.fecha_subida else None,
        "fecha_vencimiento": (
            doc.fecha_vencimiento.isoformat() if doc.fecha_vencimiento else None
        ),
        "file_extension": doc.file_extension,
        "scope": doc.scope.value,
        "buses": buses,
        "has_extracted_text": bool(doc.extracted_text),
    }
    if include_text:
        out["text"] = doc.extracted_text
    return out


async def _user_buses_map(db: AsyncSession, user_id: UUID) -> dict[int, str]:
    """Map id→alias de TODOS los buses del usuario. Cacheable a nivel request,
    pero por simplicidad lo recomputamos cada vez."""
    rows = (
        await db.execute(select(Bus).where(Bus.user_id == user_id))
    ).scalars().all()
    return {b.id: b.alias for b in rows}


async def _exec_list_documents(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Lista documentos de la biblioteca con filtros opcionales."""
    conditions = [Document.user_id == user_id]

    q = (args.get("q") or "").strip()
    if q:
        like = f"%{q.lower()}%"
        conditions.append(
            or_(
                func.lower(Document.name).like(like),
                func.lower(func.coalesce(Document.description, "")).like(like),
            )
        )

    ext = (args.get("extension") or "").lower().lstrip(".")
    if ext:
        conditions.append(Document.file_extension == ext)

    scope_raw = args.get("scope")
    if scope_raw:
        try:
            scope_enum = DocumentScope(scope_raw)
            conditions.append(Document.scope == scope_enum)
        except ValueError:
            return {"error": f"scope inválido: {scope_raw!r}"}

    if args.get("vencidos"):
        conditions.append(Document.fecha_vencimiento.is_not(None))
        conditions.append(Document.fecha_vencimiento < today_lima())

    if (va := args.get("vence_antes")):
        try:
            conditions.append(Document.fecha_vencimiento < _parse_date(va))
        except Exception:  # noqa: BLE001
            return {"error": f"vence_antes inválido: {va!r}"}
    if (vd := args.get("vence_despues")):
        try:
            conditions.append(Document.fecha_vencimiento > _parse_date(vd))
        except Exception:  # noqa: BLE001
            return {"error": f"vence_despues inválido: {vd!r}"}

    # Filtro por bus(es). Trae docs que toquen alguno de los buses pedidos
    # (scope=un_bus con bus_id en bus_ids, scope=varios_buses linkeado, o
    # scope=todos_los_buses).
    bus_ids: list[int] = list(args.get("bus_ids") or [])
    alias = args.get("bus_alias")
    if alias:
        bid = await _resolve_bus_id_from_alias(alias, db, user_id)
        if bid is None:
            return {"error": f"No encontré un bus con alias {alias!r}"}
        if bid not in bus_ids:
            bus_ids.append(bid)

    if bus_ids:
        doc_ids_linked = (
            await db.execute(
                select(DocumentBus.document_id).where(
                    DocumentBus.bus_id.in_(bus_ids)
                )
            )
        ).scalars().all()
        conditions.append(
            or_(
                Document.bus_id.in_(bus_ids),
                Document.id.in_(doc_ids_linked) if doc_ids_linked else False,
                Document.scope == DocumentScope.TODOS_LOS_BUSES,
            )
        )

    limit = min(int(args.get("limit") or 50), 100)

    docs = (
        await db.execute(
            select(Document)
            .where(*conditions)
            .options(selectinload(Document.bus_links))
            # Vencen primero los más próximos; los sin vencimiento al final
            .order_by(
                Document.fecha_vencimiento.asc().nullslast(),
                Document.id.desc(),
            )
            .limit(limit)
        )
    ).scalars().all()

    buses_map = await _user_buses_map(db, user_id)
    return {
        "count": len(docs),
        "documents": [_doc_to_dict(d, user_buses=buses_map) for d in docs],
        "filter_applied": {
            "q": q or None,
            "extension": ext or None,
            "scope": scope_raw,
            "bus_ids": bus_ids or None,
            "vencidos": bool(args.get("vencidos")),
            "vence_antes": args.get("vence_antes"),
            "vence_despues": args.get("vence_despues"),
        },
    }


async def _exec_read_document(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Devuelve el texto extraído del documento (cacheado al subir)."""
    doc_id = args.get("document_id")
    if doc_id is None:
        return {"error": "Falta document_id"}

    doc = (
        await db.execute(
            select(Document)
            .where(Document.id == doc_id, Document.user_id == user_id)
            .options(selectinload(Document.bus_links))
        )
    ).scalar_one_or_none()
    if doc is None:
        return {"error": f"No encontré documento con id={doc_id}"}

    max_chars = min(int(args.get("max_chars") or 20000), 50000)
    text = doc.extracted_text
    truncated = False
    if text and len(text) > max_chars:
        text = text[:max_chars]
        truncated = True

    buses_map = await _user_buses_map(db, user_id)
    meta = _doc_to_dict(doc, user_buses=buses_map)
    return {
        **meta,
        "text": text,
        "truncated": truncated,
        "extraction_supported": text is not None or doc.file_extension.lower()
        not in {"jpg", "jpeg", "png", "webp", "heic", "heif", "gif", "bmp"},
        "note": (
            "Las imágenes (jpg, png, etc.) no tienen texto extraído. Si "
            "necesitas leer el contenido visual, dile al usuario que abra "
            "el documento — Sia todavía no tiene Vision sobre documentos "
            "persistentes."
            if doc.extracted_text is None
            and doc.file_extension.lower()
            in {"jpg", "jpeg", "png", "webp", "heic", "heif", "gif", "bmp"}
            else None
        ),
    }


async def _exec_update_document_expiry(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Guarda/actualiza la fecha de vencimiento de un documento.

    Pensado para que Sia cachee la fecha cuando la encuentra dentro del PDF
    (ej. póliza SOAT: el contenido dice "Vigencia hasta 15/10/2026" pero el
    campo oficial estaba null). Después de este call, `list_documents` y
    `find_expiring_documents` van a devolver la fecha sin necesidad de
    re-leer el texto.
    """
    doc_id = args.get("document_id")
    if doc_id is None:
        return {"error": "Falta document_id"}

    fecha_raw = args.get("fecha_vencimiento")
    new_fecha = None
    if fecha_raw is not None:
        try:
            new_fecha = _parse_date(fecha_raw)
        except Exception:  # noqa: BLE001
            return {
                "error": (
                    f"Fecha inválida: {fecha_raw!r}. Esperaba YYYY-MM-DD."
                )
            }

    doc = await db.get(Document, doc_id)
    if doc is None or doc.user_id != user_id:
        return {"error": f"No encontré documento con id={doc_id}"}

    previous = doc.fecha_vencimiento.isoformat() if doc.fecha_vencimiento else None
    doc.fecha_vencimiento = new_fecha
    await db.commit()

    return {
        "ok": True,
        "document_id": doc.id,
        "name": doc.name,
        "previous_fecha_vencimiento": previous,
        "fecha_vencimiento": new_fecha.isoformat() if new_fecha else None,
    }


async def _exec_find_expiring_documents(
    args: dict, db: AsyncSession, user_id: UUID
) -> dict:
    """Atajo: documentos próximos a vencer dentro de `days_ahead` días."""
    # Default = la misma ventana de los avisos (45 días). `is None` y no `or`:
    # days_ahead=0 ("¿tengo algo vencido?") es válido y antes se volvía 30.
    from bovapp.services.notifications_scheduler import EXPIRING_SOON_WINDOW_DAYS

    raw_days = args.get("days_ahead")
    days_ahead = (
        EXPIRING_SOON_WINDOW_DAYS if raw_days in (None, "") else int(raw_days)
    )
    if days_ahead < 0 or days_ahead > 365:
        return {"error": "days_ahead debe estar entre 0 y 365"}

    include_expired = bool(args.get("include_expired"))
    today = today_lima()
    until = today + timedelta(days=days_ahead)

    conditions = [
        Document.user_id == user_id,
        Document.fecha_vencimiento.is_not(None),
        Document.fecha_vencimiento <= until,
    ]
    if not include_expired:
        conditions.append(Document.fecha_vencimiento >= today)

    # Bus filter
    bus_id = args.get("bus_id")
    if not bus_id and (alias := args.get("bus_alias")):
        bus_id = await _resolve_bus_id_from_alias(alias, db, user_id)
        if bus_id is None:
            return {"error": f"No encontré un bus con alias {alias!r}"}

    if bus_id:
        doc_ids_linked = (
            await db.execute(
                select(DocumentBus.document_id).where(
                    DocumentBus.bus_id == bus_id
                )
            )
        ).scalars().all()
        conditions.append(
            or_(
                Document.bus_id == bus_id,
                Document.id.in_(doc_ids_linked) if doc_ids_linked else False,
                Document.scope == DocumentScope.TODOS_LOS_BUSES,
            )
        )

    docs = (
        await db.execute(
            select(Document)
            .where(*conditions)
            .options(selectinload(Document.bus_links))
            .order_by(Document.fecha_vencimiento.asc())
        )
    ).scalars().all()

    buses_map = await _user_buses_map(db, user_id)
    enriched = []
    for d in docs:
        item = _doc_to_dict(d, user_buses=buses_map)
        delta = (d.fecha_vencimiento - today).days
        item["days_until_expiry"] = delta
        item["is_expired"] = delta < 0
        enriched.append(item)

    return {
        "today": today.isoformat(),
        "window_until": until.isoformat(),
        "days_ahead": days_ahead,
        "include_expired": include_expired,
        "bus_id": bus_id,
        "count": len(enriched),
        "documents": enriched,
    }


ToolFn = Callable[[dict, AsyncSession, UUID], Awaitable[dict]]

TOOL_EXECUTORS: dict[str, ToolFn] = {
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
    # NOTA: generate_document y confirm_data_for_document quedaron deprecados como
    # tools del LLM (Fase 8.1 — unificación del flujo). El único flujo de generación
    # ahora es `generate_slide_preview` → preview inline → el usuario descarga PDF/PPTX
    # desde el menú con un click. La función _exec_generate_document sigue existiendo
    # porque la usa internamente el endpoint POST /api/slide-previews/{id}/export.
    "generate_slide_preview": _exec_generate_slide_preview,
    "generate_business_document": _exec_generate_business_document,
    # Preliminares de factura (solo chat completo; no está en el modo voz)
    "generar_preliminar_factura": _exec_generar_preliminar_factura,
    "ask_report_format": _exec_ask_report_format,
    "analyze_uploaded_pdf": _exec_analyze_uploaded_pdf,
    "get_business_profile": _exec_get_business_profile,
    # Facturas (OCR — Fase 6)
    "process_invoice": _exec_process_invoice,
    "register_invoice_expense": _exec_register_invoice_expense,
    "register_invoice_income": _exec_register_invoice_income,
    # Documentos / biblioteca (Fase 10.3)
    "list_documents": _exec_list_documents,
    "read_document": _exec_read_document,
    "update_document_expiry": _exec_update_document_expiry,
    "find_expiring_documents": _exec_find_expiring_documents,
}


# Set de tools que SABEN manejar el modo `dry_run`. Solo las tools mutating
# que el asistente rápido por voz puede mostrar como preview. Las demás
# ignoran el flag (lo cual es seguro: queries son no-mutating de igual modo).
_DRY_RUN_AWARE_TOOLS: set[str] = {
    "register_expense",
    "register_extra_income",
    "mark_day",
    "change_tarifa",
}


async def execute_tool(
    name: str,
    args: dict[str, Any],
    db: AsyncSession,
    *,
    user_id: UUID | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Ejecuta una tool por nombre, filtrando por user_id.

    Si `user_id` no se pasa explícitamente, cae al user default (transición).

    `dry_run=True`: las tools mutating del asistente rápido NO persisten,
    solo validan y devuelven preview. Pensado para el flujo de voz: Sia
    interpreta, muestra preview, user confirma con un click separado.
    """
    fn = TOOL_EXECUTORS.get(name)
    if fn is None:
        return {"error": f"Tool '{name}' desconocida"}
    effective_user_id = user_id or DEFAULT_USER_ID
    try:
        if dry_run and name in _DRY_RUN_AWARE_TOOLS:
            return await fn(args, db, effective_user_id, dry_run=True)
        return await fn(args, db, effective_user_id)
    except Exception as exc:  # noqa: BLE001
        return {"error": f"Error ejecutando '{name}': {exc}"}
