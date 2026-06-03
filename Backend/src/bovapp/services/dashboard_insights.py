"""Generación de insights del dashboard con LLM (Fase 12).

Tres tipos de insights:
  - `monthly_analysis`: explica los movimientos importantes del mes vs el
    mes anterior y la media histórica.
  - `recommendations`: 3-5 acciones sugeridas basadas en los datos
    (ahorros posibles, alertas de gastos anormales, etc).
  - `forecast_insights`: análisis cualitativo del histórico (tendencias,
    estacionalidad detectada, proyección a 1-3 meses).

Estrategia: por cada insight armamos un snapshot compacto en JSON (con SQL
directo a Postgres, sin pasar por los endpoints de dashboard) y se lo
mandamos al LLM con un system prompt especializado. La respuesta es
markdown corto pensado para mostrar en una card del dashboard.

Costo aprox por llamada: $0.001-0.003 (gpt-5.4-mini, 800 tokens out).
"""
from __future__ import annotations

import calendar as cal
import json
import logging
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.models import (
    Bus,
    DailyRecord,
    Expense,
    ExpenseBus,
    ExpenseScope,
    ExtraIncome,
    Tarifa,
)
from bovapp.services.llm_clients import LLMError, openai_client

logger = logging.getLogger(__name__)


# ─────────────────────────────────── Snapshot ────────────────────────────────


async def _period_snapshot(
    db: AsyncSession, user_id: UUID, desde: date, hasta: date
) -> dict[str, Any]:
    """Saca un snapshot compacto del período: totales globales, breakdown por
    bus, por categoría de gasto. Todo en S/. Pensado para que el LLM lo
    consuma como contexto sin gastar muchos tokens."""
    # Buses del usuario
    buses = (
        await db.execute(select(Bus).where(Bus.user_id == user_id))
    ).scalars().all()
    bus_by_id = {b.id: b for b in buses}

    # Records del período por bus
    records = (
        await db.execute(
            select(DailyRecord)
            .where(
                DailyRecord.user_id == user_id,
                DailyRecord.fecha >= desde,
                DailyRecord.fecha <= hasta,
            )
        )
    ).scalars().all()

    # Map de tarifas para calcular ganancia bruta
    tarifas = (
        await db.execute(select(Tarifa).where(Tarifa.user_id == user_id))
    ).scalars().all()
    tarifa_by_id = {t.id: t for t in tarifas}

    # Por bus: días trabajados / no / sin registro + ganancia bruta tarifa
    days_in_period = (hasta - desde).days + 1
    bus_stats: dict[int, dict[str, Any]] = {
        b.id: {
            "alias": b.alias,
            "placa": b.placa,
            "dias_trabajados": 0,
            "dias_no_trabajados": 0,
            "ganancia_bruta_tarifa": 0.0,
            "extra_incomes": 0.0,
            "gastos": 0.0,
        }
        for b in buses
    }
    for r in records:
        bs = bus_stats.get(r.bus_id)
        if bs is None:
            continue
        if r.trabajado:
            bs["dias_trabajados"] += 1
            t = tarifa_by_id.get(r.tarifa_aplicada_id) if r.tarifa_aplicada_id else None
            if t is not None:
                bs["ganancia_bruta_tarifa"] += float(t.valor)
        else:
            bs["dias_no_trabajados"] += 1
    for bid, bs in bus_stats.items():
        bs["dias_sin_registro"] = max(
            0, days_in_period - bs["dias_trabajados"] - bs["dias_no_trabajados"]
        )

    # Extra incomes del período por bus
    extra_rows = (
        await db.execute(
            select(ExtraIncome.bus_id, func.coalesce(func.sum(ExtraIncome.monto), 0))
            .where(
                ExtraIncome.user_id == user_id,
                ExtraIncome.fecha >= desde,
                ExtraIncome.fecha <= hasta,
            )
            .group_by(ExtraIncome.bus_id)
        )
    ).all()
    for bus_id, total in extra_rows:
        if bus_id in bus_stats:
            bus_stats[bus_id]["extra_incomes"] += float(total or 0)

    # Gastos del período: UN_BUS suma a su bus; compartidos van por reparto
    # con ExpenseBus; extracurricular se aparte.
    extracurricular_total = 0.0
    gastos_generales_compartidos = 0.0  # los varios/todos suman como "no atribuible"
    expenses = (
        await db.execute(
            select(Expense)
            .where(
                Expense.user_id == user_id,
                Expense.fecha >= desde,
                Expense.fecha <= hasta,
            )
        )
    ).scalars().all()

    # Para cada expense, calcular cuánto va a qué bus
    exp_ids = [e.id for e in expenses if e.scope != ExpenseScope.UN_BUS]
    exp_buses: dict[int, list[tuple[int, Decimal]]] = {}
    if exp_ids:
        rows = (
            await db.execute(
                select(ExpenseBus.expense_id, ExpenseBus.bus_id, ExpenseBus.monto_parte)
                .where(ExpenseBus.expense_id.in_(exp_ids))
            )
        ).all()
        for eid, bid, monto in rows:
            exp_buses.setdefault(eid, []).append((bid, monto))

    # Acumular gastos por bus + breakdown por categoría
    by_category: dict[str, dict[str, float]] = {}
    for e in expenses:
        monto = float(e.monto)
        cat = e.categoria.value
        cat_entry = by_category.setdefault(cat, {"total": 0.0, "count": 0})
        cat_entry["total"] += monto
        cat_entry["count"] += 1

        if e.scope == ExpenseScope.UN_BUS and e.bus_id in bus_stats:
            bus_stats[e.bus_id]["gastos"] += monto
        elif e.scope == ExpenseScope.EXTRACURRICULAR:
            extracurricular_total += monto
        else:
            # varios / todos: distribuir según ExpenseBus
            shares = exp_buses.get(e.id, [])
            if not shares:
                gastos_generales_compartidos += monto
            else:
                for bid, parte in shares:
                    if bid in bus_stats:
                        bus_stats[bid]["gastos"] += float(parte)

    # Totales globales
    total_ganancia_bruta_tarifa = sum(bs["ganancia_bruta_tarifa"] for bs in bus_stats.values())
    total_extra_incomes = sum(bs["extra_incomes"] for bs in bus_stats.values())
    total_gastos_por_bus = sum(bs["gastos"] for bs in bus_stats.values())
    total_ingresos = total_ganancia_bruta_tarifa + total_extra_incomes
    total_gastos = total_gastos_por_bus + extracurricular_total + gastos_generales_compartidos
    ganancia_liquida = total_ingresos - total_gastos

    # Ganancia líquida por bus (para que el LLM pueda mencionarlos)
    for bs in bus_stats.values():
        bs["ganancia_liquida"] = round(
            bs["ganancia_bruta_tarifa"] + bs["extra_incomes"] - bs["gastos"], 2
        )
        # redondear todo
        for k in ("ganancia_bruta_tarifa", "extra_incomes", "gastos"):
            bs[k] = round(bs[k], 2)

    # Ordenar categorías por total descendente
    expenses_by_category = sorted(
        [
            {"categoria": c, "total": round(v["total"], 2), "count": v["count"]}
            for c, v in by_category.items()
        ],
        key=lambda x: x["total"],
        reverse=True,
    )

    return {
        "periodo": {"desde": desde.isoformat(), "hasta": hasta.isoformat()},
        "dias": days_in_period,
        "buses": list(bus_stats.values()),
        "totales": {
            "ingresos_tarifa": round(total_ganancia_bruta_tarifa, 2),
            "ingresos_extra": round(total_extra_incomes, 2),
            "ingresos_totales": round(total_ingresos, 2),
            "gastos_por_bus": round(total_gastos_por_bus, 2),
            "gastos_extracurriculares": round(extracurricular_total, 2),
            "gastos_generales_compartidos": round(gastos_generales_compartidos, 2),
            "gastos_totales": round(total_gastos, 2),
            "ganancia_liquida": round(ganancia_liquida, 2),
        },
        "gastos_por_categoria": expenses_by_category,
    }


async def _trend_snapshot(
    db: AsyncSession, user_id: UUID, months_back: int = 12
) -> list[dict[str, Any]]:
    """Trend de últimos N meses (ganancia líquida, ingresos, gastos) — para
    forecast_insights. Mucho más liviano que el endpoint completo."""
    today = date.today()
    points: list[dict[str, Any]] = []
    for i in range(months_back, 0, -1):
        y = today.year
        m = today.month - i
        while m <= 0:
            m += 12
            y -= 1
        last_day = cal.monthrange(y, m)[1]
        desde = date(y, m, 1)
        hasta = date(y, m, last_day)
        snap = await _period_snapshot(db, user_id, desde, hasta)
        points.append(
            {
                "year": y,
                "month": m,
                "ingresos_totales": snap["totales"]["ingresos_totales"],
                "gastos_totales": snap["totales"]["gastos_totales"],
                "ganancia_liquida": snap["totales"]["ganancia_liquida"],
                "dias_trabajados_total": sum(b["dias_trabajados"] for b in snap["buses"]),
            }
        )
    return points


# ─────────────────────────────────── LLM ─────────────────────────────────────

_INSIGHT_GUIDELINES = """\
Sos un analista financiero conciso. El usuario maneja una pequeña flota de \
buses en Perú. Hablás español peruano informal pero profesional. SIEMPRE en \
markdown (negrita, bullets, tablas si ayuda — el frontend renderiza con \
react-markdown + GFM).

Reglas duras:
- NO incluyas headers tipo "# Análisis del mes" — el frontend ya pone el título.
- NO uses tono robótico ni demasiado formal.
- NO uses palabras como "papá", "loco", "broker", jerga callejera.
- Montos en soles con prefijo `S/`, ej. **S/ 4,200** (con punto y coma como separadores).
- Si los datos están vacíos o son demasiado escasos, decílo amigablemente sin inventar.
- Mantenete CORTO: 3-6 bullets máximo. Cada bullet 1-2 líneas. No agregues párrafos largos.
- Cuando menciones buses, usa el alias en `font-mono lowercase` (ej. `**k1r**` con negrita).
- Para deltas (% vs período anterior), usá ✅ para positivo y ⚠️ para negativo cuando aporta.
"""


async def _generate_with_llm(
    system_extra: str, payload: dict[str, Any], *, max_tokens: int = 800
) -> str:
    """Llama al LLM con un system prompt común + extra y el snapshot de datos."""
    system = _INSIGHT_GUIDELINES + "\n\n" + system_extra
    user_msg = (
        "Acá están los datos. Generá tu respuesta en markdown corto.\n\n"
        f"```json\n{json.dumps(payload, ensure_ascii=False, default=str, indent=2)}\n```"
    )
    try:
        resp = await openai_client().chat(
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user_msg},
            ],
            temperature=0.4,
            max_tokens=max_tokens,
            # Estos insights son texto descriptivo. Reasoning bajo es suficiente
            # y abarata mucho la latencia (gpt-5.x no soporta "minimal" — los
            # valores válidos son none/low/medium/high/xhigh).
            reasoning_effort="low",
        )
        return (resp["choices"][0]["message"].get("content") or "").strip()
    except LLMError as exc:
        logger.warning("Insight LLM falló: %s", exc)
        return ""
    except Exception as exc:  # noqa: BLE001
        logger.warning("Insight LLM error inesperado: %s", exc)
        return ""


# ─────────────────────────── Tipos de insight ────────────────────────────────


@dataclass(slots=True)
class InsightResult:
    kind: str
    period_desde: str | None
    period_hasta: str | None
    markdown: str
    snapshot: dict[str, Any]


async def monthly_analysis(
    db: AsyncSession, user_id: UUID, year: int, month: int
) -> InsightResult:
    """Análisis del mes: explica los movimientos importantes vs mes anterior."""
    last_day = cal.monthrange(year, month)[1]
    desde = date(year, month, 1)
    hasta = date(year, month, last_day)

    # Mes anterior para comparación
    prev_y = year if month > 1 else year - 1
    prev_m = month - 1 if month > 1 else 12
    prev_last = cal.monthrange(prev_y, prev_m)[1]
    prev_desde = date(prev_y, prev_m, 1)
    prev_hasta = date(prev_y, prev_m, prev_last)

    current = await _period_snapshot(db, user_id, desde, hasta)
    previous = await _period_snapshot(db, user_id, prev_desde, prev_hasta)

    payload = {
        "mes_actual": current,
        "mes_anterior": previous,
    }
    system = """\
Analizá el MES ACTUAL y comparalo con el mes ANTERIOR. Estructura sugerida \
en bullets:
- 1 bullet de RESUMEN: ganancia líquida + delta vs mes anterior.
- 1-2 bullets de INGRESOS: qué bus rindió más, días trabajados, ingresos extra.
- 1-2 bullets de GASTOS: principales categorías, qué subió/bajó vs el mes pasado.
- 1 bullet opcional de NOTA: algo importante a tener en cuenta (si aplica).

NO repitas todos los números — destacá los que importan. Si el mes anterior \
tenía datos en cero (recién empezando), enfocate solo en el mes actual.
"""
    md = await _generate_with_llm(system, payload, max_tokens=600)
    return InsightResult(
        kind="monthly_analysis",
        period_desde=desde.isoformat(),
        period_hasta=hasta.isoformat(),
        markdown=md,
        snapshot=current,
    )


async def recommendations(
    db: AsyncSession, user_id: UUID, desde: date, hasta: date
) -> InsightResult:
    """3-5 acciones sugeridas según los datos del período."""
    current = await _period_snapshot(db, user_id, desde, hasta)
    # Para comparar y detectar anomalías, también sacamos los 3 meses previos
    prev_months: list[dict[str, Any]] = []
    today = date.today()
    for i in range(3, 0, -1):
        ref = date(today.year, today.month, 1)
        # Restar i meses
        y = ref.year
        m = ref.month - i
        while m <= 0:
            m += 12
            y -= 1
        last_day = cal.monthrange(y, m)[1]
        snap = await _period_snapshot(db, user_id, date(y, m, 1), date(y, m, last_day))
        prev_months.append(
            {
                "year": y,
                "month": m,
                "ingresos_totales": snap["totales"]["ingresos_totales"],
                "gastos_totales": snap["totales"]["gastos_totales"],
                "ganancia_liquida": snap["totales"]["ganancia_liquida"],
            }
        )

    payload = {
        "periodo_actual": current,
        "historial_ultimos_3_meses": prev_months,
    }
    system = """\
Generá entre 3 y 5 RECOMENDACIONES ACCIONABLES, no genéricas. Cada \
recomendación es UN bullet (1-2 líneas). Enfocate en:
- Anomalías de gasto vs el histórico (ej. categoría que subió mucho).
- Buses con bajo rendimiento o muchos días sin trabajar.
- Oportunidades de optimización (ajuste de tarifa, balance entre buses).
- Riesgos a vigilar (reserva insuficiente, gastos concentrados).
- Cosas concretas que el dueño puede hacer ESTA semana.

NO generes recomendaciones genéricas tipo "lleva un control" o \
"revisa tus gastos". Tienen que apoyarse en los NÚMEROS reales del payload.
"""
    md = await _generate_with_llm(system, payload, max_tokens=700)
    return InsightResult(
        kind="recommendations",
        period_desde=desde.isoformat(),
        period_hasta=hasta.isoformat(),
        markdown=md,
        snapshot=current,
    )


async def forecast_insights(
    db: AsyncSession, user_id: UUID, months_lookback: int = 12
) -> InsightResult:
    """Análisis cualitativo del histórico — tendencia, estacionalidad, proyección."""
    trend = await _trend_snapshot(db, user_id, months_back=months_lookback)
    if not trend:
        return InsightResult(
            kind="forecast",
            period_desde=None,
            period_hasta=None,
            markdown="",
            snapshot={},
        )

    payload = {
        "ultimos_meses": trend,
        "moneda": "PEN (S/)",
    }
    system = """\
Analizá el HISTÓRICO de ganancia líquida de los últimos meses y armá:
- 1 bullet de TENDENCIA general (subiendo / bajando / estable).
- 1 bullet de ESTACIONALIDAD si detectás algún patrón mensual.
- 1 bullet de PREDICCIÓN para los próximos 1-3 meses con un rango estimado \
  (ej. "entre S/ X y S/ Y"). Aclará nivel de confianza (alto / medio / bajo) \
  basado en cuántos meses tenés y qué tan estable es la serie.
- 1 bullet opcional de ALERTA si hay riesgo (caída brusca, estacionalidad \
  desfavorable que viene, etc.).

Si tenés menos de 6 meses de datos, decí que la confianza es BAJA y enfocate \
en lo que SÍ se puede decir.
"""
    md = await _generate_with_llm(system, payload, max_tokens=600)
    first = trend[0]
    last = trend[-1]
    last_day = cal.monthrange(last["year"], last["month"])[1]
    return InsightResult(
        kind="forecast",
        period_desde=f"{first['year']}-{first['month']:02d}-01",
        period_hasta=f"{last['year']}-{last['month']:02d}-{last_day:02d}",
        markdown=md,
        snapshot={"trend": trend},
    )
