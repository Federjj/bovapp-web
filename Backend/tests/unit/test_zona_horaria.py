"""Pruebas unitarias de `bovapp.services.timezone`.

El servidor corre en UTC y el usuario está en Lima (UTC-5, sin horario de
verano). Cubre:
- `now_lima` / `today_lima` con el reloj congelado: de noche en Lima, UTC ya
  está en el día siguiente, y "hoy" debe seguir siendo el día de Lima
  (incluido el cambio de mes y de año).
- `date_context` con fechas fijas: nombres de días y meses en español
  ("setiembre", "miércoles", "sábado"), ayer, inicio y fin de mes, años
  bisiestos y bordes de mes/año.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from bovapp.services import timezone as tz_lima
from bovapp.services.timezone import LIMA_TZ, date_context, now_lima, today_lima


def _congelar_reloj(monkeypatch, instante_utc: datetime) -> None:
    """Sustituye `datetime` dentro del módulo para que `now()` devuelva un instante fijo."""

    class _RelojFijo(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return instante_utc.replace(tzinfo=None)
            return instante_utc.astimezone(tz)

    monkeypatch.setattr(tz_lima, "datetime", _RelojFijo)


# ─────────────────────────── now_lima / today_lima ───────────────────────────


def test_a_las_20_en_lima_utc_ya_es_el_dia_siguiente_pero_hoy_sigue_siendo_28(monkeypatch):
    # 29/09 01:00 UTC == 28/09 20:00 en Lima.
    _congelar_reloj(monkeypatch, datetime(2026, 9, 29, 1, 0, tzinfo=timezone.utc))

    ahora = now_lima()
    assert (ahora.year, ahora.month, ahora.day, ahora.hour, ahora.minute) == (2026, 9, 28, 20, 0)
    assert ahora.utcoffset() == timedelta(hours=-5)
    assert today_lima() == date(2026, 9, 28)


def test_now_lima_devuelve_fecha_consciente_de_zona_lima(monkeypatch):
    _congelar_reloj(monkeypatch, datetime(2026, 9, 29, 1, 0, tzinfo=timezone.utc))

    ahora = now_lima()
    assert ahora.tzinfo is not None
    assert ahora.tzinfo == LIMA_TZ
    # Representa el mismo instante absoluto que el reloj UTC.
    assert ahora == datetime(2026, 9, 29, 1, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "instante_utc, hoy_esperado",
    [
        # Un minuto antes de la medianoche de Lima: todavía es 28.
        (datetime(2026, 9, 29, 4, 59, tzinfo=timezone.utc), date(2026, 9, 28)),
        # Medianoche exacta en Lima: ya es 29.
        (datetime(2026, 9, 29, 5, 0, tzinfo=timezone.utc), date(2026, 9, 29)),
        # Mediodía UTC: mismo día en ambos lados.
        (datetime(2026, 9, 28, 12, 0, tzinfo=timezone.utc), date(2026, 9, 28)),
        # Cambio de mes: 1 de octubre en UTC, 30 de setiembre en Lima.
        (datetime(2026, 10, 1, 2, 30, tzinfo=timezone.utc), date(2026, 9, 30)),
        # Cambio de año: Año Nuevo en UTC, 31 de diciembre en Lima.
        (datetime(2027, 1, 1, 3, 0, tzinfo=timezone.utc), date(2026, 12, 31)),
    ],
)
def test_today_lima_en_los_bordes_del_dia(monkeypatch, instante_utc, hoy_esperado):
    _congelar_reloj(monkeypatch, instante_utc)
    assert today_lima() == hoy_esperado


def test_lima_no_tiene_horario_de_verano(monkeypatch):
    """En enero (verano austral) el desfase sigue siendo UTC-5."""
    _congelar_reloj(monkeypatch, datetime(2027, 1, 15, 12, 0, tzinfo=timezone.utc))
    assert now_lima().utcoffset() == timedelta(hours=-5)
    assert now_lima().hour == 7


# ─────────────────────────── date_context ───────────────────────────


def test_date_context_de_un_lunes_de_setiembre():
    ctx = date_context(date(2026, 9, 28))

    assert ctx == {
        "today_iso": "2026-09-28",
        "today_long": "lunes 28 de setiembre de 2026",
        "yesterday_iso": "2026-09-27",
        "month_name": "setiembre",
        "year": 2026,
        "month_start_iso": "2026-09-01",
        "month_end_iso": "2026-09-30",
    }


@pytest.mark.parametrize(
    "fecha, texto_largo",
    [
        (date(2026, 9, 28), "lunes 28 de setiembre de 2026"),
        (date(2026, 2, 10), "martes 10 de febrero de 2026"),
        (date(2026, 9, 30), "miércoles 30 de setiembre de 2026"),
        (date(2026, 12, 31), "jueves 31 de diciembre de 2026"),
        (date(2027, 1, 1), "viernes 1 de enero de 2027"),
        (date(2026, 9, 26), "sábado 26 de setiembre de 2026"),
        (date(2026, 3, 1), "domingo 1 de marzo de 2026"),
    ],
)
def test_date_context_nombres_de_dias_en_espanol(fecha, texto_largo):
    assert date_context(fecha)["today_long"] == texto_largo


@pytest.mark.parametrize(
    "mes, nombre",
    [
        (1, "enero"), (2, "febrero"), (3, "marzo"), (4, "abril"),
        (5, "mayo"), (6, "junio"), (7, "julio"), (8, "agosto"),
        (9, "setiembre"), (10, "octubre"), (11, "noviembre"), (12, "diciembre"),
    ],
)
def test_date_context_nombres_de_meses_en_espanol_peruano(mes, nombre):
    assert date_context(date(2026, mes, 15))["month_name"] == nombre


def test_ayer_del_primero_de_marzo_en_anio_comun_es_28_de_febrero():
    ctx = date_context(date(2026, 3, 1))
    assert ctx["yesterday_iso"] == "2026-02-28"
    assert ctx["month_start_iso"] == "2026-03-01"
    assert ctx["month_end_iso"] == "2026-03-31"


def test_ayer_del_primero_de_marzo_en_anio_bisiesto_es_29_de_febrero():
    assert date_context(date(2024, 3, 1))["yesterday_iso"] == "2024-02-29"


def test_ayer_del_primero_de_enero_es_31_de_diciembre_del_anio_anterior():
    ctx = date_context(date(2027, 1, 1))
    assert ctx["yesterday_iso"] == "2026-12-31"
    assert ctx["year"] == 2027
    assert ctx["month_start_iso"] == "2027-01-01"
    assert ctx["month_end_iso"] == "2027-01-31"


@pytest.mark.parametrize(
    "fecha, fin_de_mes",
    [
        (date(2024, 2, 15), "2024-02-29"),
        (date(2026, 2, 10), "2026-02-28"),
        (date(2100, 2, 1), "2100-02-28"),  # divisible por 100 y no por 400: no bisiesto
        (date(2000, 2, 1), "2000-02-29"),  # divisible por 400: bisiesto
        (date(2026, 4, 30), "2026-04-30"),
        (date(2026, 12, 1), "2026-12-31"),
    ],
)
def test_fin_de_mes(fecha, fin_de_mes):
    assert date_context(fecha)["month_end_iso"] == fin_de_mes


def test_ultimo_dia_del_mes_es_a_la_vez_hoy_y_fin_de_mes():
    ctx = date_context(date(2026, 12, 31))
    assert ctx["today_iso"] == ctx["month_end_iso"] == "2026-12-31"
    assert ctx["yesterday_iso"] == "2026-12-30"


def test_sin_fecha_usa_el_dia_de_lima_y_no_el_de_utc(monkeypatch):
    # 28/09 20:00 en Lima; en UTC ya es 29.
    _congelar_reloj(monkeypatch, datetime(2026, 9, 29, 1, 0, tzinfo=timezone.utc))

    ctx = date_context()
    assert ctx["today_iso"] == "2026-09-28"
    assert ctx["yesterday_iso"] == "2026-09-27"
    assert ctx["today_long"] == "lunes 28 de setiembre de 2026"


def test_sin_fecha_en_la_noche_del_ultimo_dia_del_anio(monkeypatch):
    # 31/12 22:00 en Lima; en UTC ya es 2027.
    _congelar_reloj(monkeypatch, datetime(2027, 1, 1, 3, 0, tzinfo=timezone.utc))

    ctx = date_context()
    assert ctx["year"] == 2026
    assert ctx["month_name"] == "diciembre"
    assert ctx["month_end_iso"] == "2026-12-31"
