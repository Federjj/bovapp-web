"""Pruebas de la semana de liquidación del chofer (services/payroll.py).

Regla de negocio (documentacion/05-modelo-de-datos.md, sección 9.8):
  - La semana de pago va de LUNES a SÁBADO y contiene la fecha de referencia.
  - El domingo es descanso: pertenece a la semana que ACABA de cerrar.
  - La semana puede cruzar de mes y de año; el cálculo va por rango de fechas.

Además se comprueba la aritmética de `compute_week` con una sesión falsa en
memoria (sin base de datos): valores por defecto 90/15 solo si el bus no
tiene nada configurado, un S/ 0 configurado se respeta, los adelantos se
restan y el monto a pagar puede quedar negativo. Como la sesión falsa
devuelve lo que se le pida, también se revisan las consultas: solo el bus y
el usuario liquidados, solo días trabajados y solo gastos de categoría
adelanto_sueldo.
"""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

import pytest

from bovapp.models import Bus, Expense, ExpenseCategory
from bovapp.services.payroll import (
    DEFAULT_MONTO_POR_VIAJE,
    DEFAULT_SUELDO_DIARIO,
    compute_week,
    week_bounds,
)

USUARIO = UUID("00000000-0000-4000-8000-0000000000aa")


# ─────────────────────────── week_bounds ───────────────────────────


def test_lunes_abre_su_propia_semana():
    assert week_bounds(date(2026, 9, 28)) == (date(2026, 9, 28), date(2026, 10, 3))


def test_sabado_cierra_la_semana_que_empezo_el_lunes():
    assert week_bounds(date(2026, 10, 3)) == (date(2026, 9, 28), date(2026, 10, 3))


def test_dia_intermedio_devuelve_lunes_y_sabado_de_su_semana():
    # Miércoles 30 de septiembre de 2026.
    assert week_bounds(date(2026, 9, 30)) == (date(2026, 9, 28), date(2026, 10, 3))


def test_domingo_pertenece_a_la_semana_que_acaba_de_cerrar():
    # Domingo 4 de octubre: descanso después del sábado 3 de liquidación.
    assert week_bounds(date(2026, 10, 4)) == (date(2026, 9, 28), date(2026, 10, 3))


def test_lunes_siguiente_al_domingo_abre_una_semana_nueva():
    assert week_bounds(date(2026, 10, 5)) == (date(2026, 10, 5), date(2026, 10, 10))


def test_semana_que_cruza_de_mes():
    # Lunes 28 de septiembre → sábado 3 de octubre: dos meses distintos.
    lunes, sabado = week_bounds(date(2026, 10, 1))
    assert (lunes.month, sabado.month) == (9, 10)
    assert (lunes, sabado) == (date(2026, 9, 28), date(2026, 10, 3))


def test_semana_que_cruza_de_anio():
    esperado = (date(2025, 12, 29), date(2026, 1, 3))
    assert week_bounds(date(2025, 12, 29)) == esperado  # lunes
    assert week_bounds(date(2025, 12, 31)) == esperado  # miércoles, fin de año
    assert week_bounds(date(2026, 1, 1)) == esperado  # jueves, año nuevo
    assert week_bounds(date(2026, 1, 3)) == esperado  # sábado
    assert week_bounds(date(2026, 1, 4)) == esperado  # domingo de descanso


def test_semana_con_29_de_febrero_en_anio_bisiesto():
    # 2028 es bisiesto: el martes 29 de febrero cae en la semana 28/02–04/03.
    assert week_bounds(date(2028, 2, 29)) == (date(2028, 2, 28), date(2028, 3, 4))


def test_todos_los_dias_de_un_anio_respetan_la_regla_lunes_a_sabado():
    dia = date(2026, 1, 1)
    while dia.year == 2026:
        lunes, sabado = week_bounds(dia)
        assert lunes.weekday() == 0, dia
        assert sabado.weekday() == 5, dia
        assert sabado - lunes == timedelta(days=5), dia
        if dia.weekday() == 6:
            # Domingo: queda justo después del sábado de su semana.
            assert dia == sabado + timedelta(days=1), dia
        else:
            assert lunes <= dia <= sabado, dia
        dia += timedelta(days=1)


def test_los_siete_dias_de_una_semana_comparten_limites():
    lunes = date(2026, 11, 2)
    limites = {week_bounds(lunes + timedelta(days=i)) for i in range(7)}
    assert limites == {(date(2026, 11, 2), date(2026, 11, 7))}


# ─────────────────────────── compute_week (sesión falsa) ───────────────────────────


class _ResultadoConteo:
    def __init__(self, n: int) -> None:
        self._n = n

    def scalar_one(self) -> int:
        return self._n


class _ResultadoFilas:
    def __init__(self, filas: list) -> None:
        self._filas = filas

    def scalars(self) -> "_ResultadoFilas":
        return self

    def all(self) -> list:
        return list(self._filas)


class _SesionPlanilla:
    """Devuelve, en orden, lo que `compute_week` consulta: días trabajados,
    viajes internos (ingresos extra) y adelantos. Guarda las sentencias para
    revisar que filtran por la semana."""

    def __init__(self, dias: int, viajes: int, adelantos: list[Expense]) -> None:
        self._respuestas = [
            _ResultadoConteo(dias),
            _ResultadoConteo(viajes),
            _ResultadoFilas(adelantos),
        ]
        self.sentencias: list = []

    async def execute(self, stmt):
        self.sentencias.append(stmt)
        return self._respuestas.pop(0)


def _bus(sueldo_diario=None, monto_por_viaje=None) -> Bus:
    return Bus(
        id=7,
        user_id=USUARIO,
        placa="K1R-417",
        alias="K1R",
        sueldo_diario=sueldo_diario,
        monto_por_viaje=monto_por_viaje,
    )


def _adelanto(id_: int, fecha: date, monto: str) -> Expense:
    return Expense(id=id_, fecha=fecha, descripcion=f"adelanto {id_}", monto=Decimal(monto))


def test_los_valores_por_defecto_del_chofer_son_90_por_dia_y_15_por_viaje():
    assert DEFAULT_SUELDO_DIARIO == Decimal("90")
    assert DEFAULT_MONTO_POR_VIAJE == Decimal("15")


async def test_bus_sin_configurar_usa_90_y_15_y_resta_adelantos():
    db = _SesionPlanilla(
        dias=5,
        viajes=3,
        adelantos=[
            _adelanto(1, date(2026, 9, 29), "100"),
            _adelanto(2, date(2026, 10, 2), "50.50"),
        ],
    )
    semana = await compute_week(db, USUARIO, _bus(), date(2026, 9, 30))

    assert semana.usa_default is True
    assert semana.sueldo_diario == Decimal("90")
    assert semana.monto_por_viaje == Decimal("15")
    assert semana.dias_trabajados == 5
    assert semana.viajes_internos == 3
    assert semana.monto_dias == Decimal("450")
    assert semana.monto_viajes == Decimal("45")
    assert semana.bruto == Decimal("495")
    assert semana.total_adelantos == Decimal("150.50")
    assert semana.a_pagar == Decimal("344.50")
    assert [a.id for a in semana.adelantos] == [1, 2]
    assert (semana.semana_inicio, semana.semana_fin) == (date(2026, 9, 28), date(2026, 10, 3))


async def test_sueldo_diario_en_cero_configurado_se_respeta():
    # Chofer que cobra solo por viaje: S/ 0 por día NO debe caer al default 90.
    db = _SesionPlanilla(dias=6, viajes=4, adelantos=[])
    semana = await compute_week(
        db, USUARIO, _bus(sueldo_diario=Decimal("0"), monto_por_viaje=Decimal("25")), date(2026, 9, 28)
    )
    assert semana.usa_default is False
    assert semana.sueldo_diario == Decimal("0")
    assert semana.monto_dias == Decimal("0")
    assert semana.monto_viajes == Decimal("100")
    assert semana.a_pagar == Decimal("100")


async def test_monto_por_viaje_en_cero_configurado_se_respeta():
    db = _SesionPlanilla(dias=2, viajes=10, adelantos=[])
    semana = await compute_week(
        db, USUARIO, _bus(sueldo_diario=Decimal("130"), monto_por_viaje=Decimal("0")), date(2026, 9, 28)
    )
    assert semana.monto_viajes == Decimal("0")
    assert semana.a_pagar == Decimal("260")


async def test_solo_un_campo_configurado_no_marca_usa_default_y_completa_el_otro():
    db = _SesionPlanilla(dias=1, viajes=1, adelantos=[])
    semana = await compute_week(db, USUARIO, _bus(sueldo_diario=Decimal("100")), date(2026, 9, 28))
    assert semana.usa_default is False
    assert semana.sueldo_diario == Decimal("100")
    assert semana.monto_por_viaje == DEFAULT_MONTO_POR_VIAJE
    assert semana.a_pagar == Decimal("115")


async def test_adelantos_mayores_al_bruto_dejan_saldo_negativo():
    db = _SesionPlanilla(dias=1, viajes=0, adelantos=[_adelanto(9, date(2026, 9, 28), "300")])
    semana = await compute_week(db, USUARIO, _bus(), date(2026, 9, 28))
    assert semana.bruto == Decimal("90")
    assert semana.a_pagar == Decimal("-210")


async def test_semana_sin_actividad_paga_cero():
    db = _SesionPlanilla(dias=0, viajes=0, adelantos=[])
    semana = await compute_week(db, USUARIO, _bus(), date(2026, 9, 28))
    assert semana.bruto == Decimal("0")
    assert semana.total_adelantos == Decimal("0")
    assert semana.a_pagar == Decimal("0")
    assert semana.adelantos == []


async def test_consultas_filtran_de_lunes_a_sabado_aunque_se_pida_un_domingo():
    db = _SesionPlanilla(dias=0, viajes=0, adelantos=[])
    semana = await compute_week(db, USUARIO, _bus(), date(2026, 10, 4))  # domingo
    assert (semana.semana_inicio, semana.semana_fin) == (date(2026, 9, 28), date(2026, 10, 3))
    assert len(db.sentencias) == 3
    for stmt in db.sentencias:
        valores = set(stmt.compile().params.values())
        assert date(2026, 9, 28) in valores
        assert date(2026, 10, 3) in valores
        # El domingo consultado no forma parte del rango.
        assert date(2026, 10, 4) not in valores


async def test_consultas_cuentan_solo_lo_del_usuario_y_el_bus_que_afecta_al_sueldo():
    """La sesión falsa devuelve lo que se le pide, así que aquí se revisa que
    las consultas no mezclen otros buses, otros usuarios, días no trabajados
    ni gastos que no sean adelantos de sueldo (combustible, sueldo del
    contador, etc.)."""
    db = _SesionPlanilla(dias=0, viajes=0, adelantos=[])
    await compute_week(db, USUARIO, _bus(), date(2026, 9, 30))
    dias, viajes, adelantos = db.sentencias

    for stmt in db.sentencias:
        valores = list(stmt.compile().params.values())
        assert USUARIO in valores
        assert 7 in valores  # id del bus liquidado

    sql_dias = str(dias.compile())
    assert "FROM daily_records" in sql_dias
    assert "daily_records.trabajado IS true" in sql_dias

    assert "FROM extra_incomes" in str(viajes.compile())

    sql_adelantos = adelantos.compile()
    assert "FROM expenses" in str(sql_adelantos)
    categorias = [v for v in sql_adelantos.params.values() if isinstance(v, ExpenseCategory)]
    assert categorias == [ExpenseCategory.ADELANTO_SUELDO]
