"""Helpers de timezone. El container corre en UTC; el usuario está en Lima (UTC-5).

Siempre que el LLM o un cálculo necesite "hoy" / "este mes", usar estas funciones
en lugar de `date.today()` o `datetime.now()` sin tz.
"""
from __future__ import annotations

import calendar as cal
from datetime import date, datetime
from zoneinfo import ZoneInfo

LIMA_TZ = ZoneInfo("America/Lima")

_SPANISH_MONTHS = [
    "",
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "setiembre", "octubre", "noviembre", "diciembre",
]
_SPANISH_WEEKDAYS = [
    "lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo",
]


def now_lima() -> datetime:
    return datetime.now(LIMA_TZ)


def today_lima() -> date:
    return now_lima().date()


def date_context(today: date | None = None) -> dict:
    """Devuelve fechas y nombres relevantes para inyectar en prompts del LLM."""
    today = today or today_lima()
    last_day = cal.monthrange(today.year, today.month)[1]
    month_start = date(today.year, today.month, 1)
    month_end = date(today.year, today.month, last_day)
    return {
        "today_iso": today.isoformat(),
        "today_long": (
            f"{_SPANISH_WEEKDAYS[today.weekday()]} "
            f"{today.day} de {_SPANISH_MONTHS[today.month]} de {today.year}"
        ),
        "yesterday_iso": (today.replace(day=today.day - 1) if today.day > 1 else _prev_day(today)).isoformat(),
        "month_name": _SPANISH_MONTHS[today.month],
        "year": today.year,
        "month_start_iso": month_start.isoformat(),
        "month_end_iso": month_end.isoformat(),
    }


def _prev_day(d: date) -> date:
    from datetime import timedelta
    return d - timedelta(days=1)
