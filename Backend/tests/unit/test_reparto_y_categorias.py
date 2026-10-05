"""Pruebas de las reglas de negocio de las herramientas de Sia (services/tool_executor.py).

Cubre, sin base de datos:
  - `_equal_split_cents`: reparto equitativo de un gasto compartido en céntimos
    exactos (la suma de las partes es el total y los céntimos sobrantes van a
    los primeros buses de la lista, en orden).
  - `_normalize_expense_category`: categoría tolerante a mayúsculas, tildes,
    plurales y sinónimos; lo desconocido cae a "otro".
  - `_parse_date`, `_infer_scope` y `_parse_scope`.
  - Validación de montos en modo `dry_run` (vista previa del asistente por
    voz): gastos, ingresos extra y tarifas con monto <= 0 se rechazan, y el
    reparto de gastos compartidos se valida (partes mezcladas, repetidas, en
    cero o que no suman el total).
  - `execute_tool` con `dry_run=True` pasa el modo vista previa a las
    herramientas de escritura del flujo de voz.

Para las rutas que resuelven buses se usa una sesión falsa de solo lectura que
devuelve los buses del usuario y FALLA si algo intenta escribir: así se
comprueba además que `dry_run` nunca persiste.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

import pytest

from bovapp.models import Bus, ExpenseCategory, ExpenseScope
from bovapp.services.tool_executor import (
    _equal_split_cents,
    _exec_change_tarifa,
    _exec_register_expense,
    _exec_register_extra_income,
    _infer_scope,
    _normalize_expense_category,
    _parse_date,
    _parse_scope,
    execute_tool,
)

USUARIO = UUID("00000000-0000-4000-8000-0000000000bb")
D = Decimal


# ─────────────────────────── sesión falsa ───────────────────────────


class _Resultado:
    def __init__(self, filas: list) -> None:
        self._filas = filas

    def scalars(self) -> "_Resultado":
        return self

    def all(self) -> list:
        return list(self._filas)


class _SesionSoloLectura:
    """Toda consulta devuelve los buses del usuario; cualquier escritura falla."""

    def __init__(self, buses: list[Bus]) -> None:
        self._buses = buses

    async def execute(self, _stmt):
        return _Resultado(self._buses)

    def add(self, _obj):
        raise AssertionError("dry_run no debe agregar filas")

    async def flush(self):
        raise AssertionError("dry_run no debe hacer flush")

    async def commit(self):
        raise AssertionError("dry_run no debe confirmar la transacción")


def _buses() -> list[Bus]:
    return [
        Bus(id=1, user_id=USUARIO, placa="K1R-101", alias="K1R"),
        Bus(id=2, user_id=USUARIO, placa="P2R-732", alias="P2R"),
        Bus(id=3, user_id=USUARIO, placa="G5S-300", alias="G5S"),
    ]


def _db() -> _SesionSoloLectura:
    return _SesionSoloLectura(_buses())


def _gasto(**extra) -> dict:
    args = {"monto": "100", "fecha": "2026-09-15", "descripcion": "peaje", "categoria": "peaje"}
    args.update(extra)
    return args


# ─────────────────────────── _equal_split_cents ───────────────────────────


def test_reparto_de_100_entre_tres_da_el_centimo_extra_al_primero():
    assert _equal_split_cents(D("100"), [1, 2, 3]) == [
        (1, D("33.34")),
        (2, D("33.33")),
        (3, D("33.33")),
    ]


def test_reparto_exacto_no_genera_sobrantes():
    assert _equal_split_cents(D("90"), [4, 5, 6]) == [(4, D("30.00")), (5, D("30.00")), (6, D("30.00"))]


def test_sobrante_de_varios_centimos_va_a_los_primeros_en_orden_de_lista():
    # 0.05 entre 3: 5 céntimos → 2, 2, 1.
    assert _equal_split_cents(D("0.05"), [9, 2, 7]) == [(9, D("0.02")), (2, D("0.02")), (7, D("0.01"))]
    # 10.00 entre 7: 1000 céntimos → 143 x6 y 142.
    partes = [p for _, p in _equal_split_cents(D("10"), list(range(1, 8)))]
    assert partes == [D("1.43")] * 6 + [D("1.42")]


def test_el_orden_de_los_buses_decide_quien_recibe_el_sobrante():
    assert _equal_split_cents(D("100"), [3, 1, 2])[0] == (3, D("33.34"))


@pytest.mark.parametrize(
    "total, n",
    [("100", 3), ("0.01", 1), ("62.00", 4), ("1234.57", 6), ("999999.99", 7), ("0.10", 3), ("45.5", 2)],
)
def test_la_suma_de_las_partes_es_exactamente_el_total(total, n):
    partes = _equal_split_cents(D(total), list(range(1, n + 1)))
    assert len(partes) == n
    assert sum((p for _, p in partes), D("0")) == D(total)
    # Las partes difieren como mucho en un céntimo y ninguna es mayor que la primera.
    valores = [p for _, p in partes]
    assert max(valores) - min(valores) <= D("0.01")
    assert valores == sorted(valores, reverse=True)


def test_partes_con_dos_decimales_exactos():
    for _, parte in _equal_split_cents(D("100"), [1, 2, 3]):
        assert parte.as_tuple().exponent == -2


def test_un_solo_bus_se_lleva_todo():
    assert _equal_split_cents(D("57.30"), [8]) == [(8, D("57.30"))]


def test_sin_buses_no_hay_reparto():
    assert _equal_split_cents(D("100"), []) == []


def test_reparto_de_un_total_con_centimos_impares_entre_dos():
    # 45.55 entre 2 buses: 4555 céntimos → 2278 y 2277.
    assert _equal_split_cents(D("45.55"), [5, 6]) == [(5, D("22.78")), (6, D("22.77"))]


# ─────────────────────────── categorías ───────────────────────────


@pytest.mark.parametrize(
    "entrada, esperada",
    [
        ("peaje", ExpenseCategory.PEAJE),
        ("Peaje", ExpenseCategory.PEAJE),
        ("  PEAJE  ", ExpenseCategory.PEAJE),
        ("peajes", ExpenseCategory.PEAJE),
        ("Peajes", ExpenseCategory.PEAJE),
        ("combustible", ExpenseCategory.COMBUSTIBLE),
        ("combustibles", ExpenseCategory.COMBUSTIBLE),
        ("llantas", ExpenseCategory.LLANTAS),
        ("llanta", ExpenseCategory.LLANTAS),
        ("repuestos", ExpenseCategory.REPUESTOS),
        ("repuesto", ExpenseCategory.REPUESTOS),
        ("mantenimiento", ExpenseCategory.MANTENIMIENTO),
        ("mantenimientos", ExpenseCategory.MANTENIMIENTO),
        ("sueldo", ExpenseCategory.SUELDO),
        ("sueldos", ExpenseCategory.SUELDO),
        ("SOAT_SEGURO", ExpenseCategory.SOAT_SEGURO),
        ("soat seguro", ExpenseCategory.SOAT_SEGURO),
        ("soat-seguro", ExpenseCategory.SOAT_SEGURO),
        ("adelanto_sueldo", ExpenseCategory.ADELANTO_SUELDO),
        ("adelanto sueldo", ExpenseCategory.ADELANTO_SUELDO),
        ("otro", ExpenseCategory.OTRO),
        ("otros", ExpenseCategory.OTRO),
    ],
)
def test_categorias_del_enum_con_variantes_de_escritura(entrada, esperada):
    assert _normalize_expense_category(entrada) == esperada


@pytest.mark.parametrize(
    "entrada, esperada",
    [
        ("gasolina", ExpenseCategory.COMBUSTIBLE),
        ("Gasolina", ExpenseCategory.COMBUSTIBLE),
        ("petróleo", ExpenseCategory.COMBUSTIBLE),
        ("PETRÓLEO", ExpenseCategory.COMBUSTIBLE),
        ("diésel", ExpenseCategory.COMBUSTIBLE),
        ("grifo", ExpenseCategory.COMBUSTIBLE),
        ("neumático", ExpenseCategory.LLANTAS),
        ("neumáticos", ExpenseCategory.LLANTAS),
        ("soat", ExpenseCategory.SOAT_SEGURO),
        ("SOAT", ExpenseCategory.SOAT_SEGURO),
        ("seguro", ExpenseCategory.SOAT_SEGURO),
        ("seguros", ExpenseCategory.SOAT_SEGURO),
        ("adelanto", ExpenseCategory.ADELANTO_SUELDO),
        ("adelantos", ExpenseCategory.ADELANTO_SUELDO),
        ("adelanto de sueldo", ExpenseCategory.ADELANTO_SUELDO),
        ("Adelanto de sueldos", ExpenseCategory.ADELANTO_SUELDO),
    ],
)
def test_sinonimos_frecuentes_del_stt_y_del_modelo(entrada, esperada):
    assert _normalize_expense_category(entrada) == esperada


@pytest.mark.parametrize("entrada", ["reparto", "lavado", "cochera", "gasolina 90", "", "   ", None, 123])
def test_categoria_desconocida_o_vacia_cae_a_otro_sin_error(entrada):
    assert _normalize_expense_category(entrada) == ExpenseCategory.OTRO


# ─────────────────────────── fechas y alcance ───────────────────────────


def test_parse_date_acepta_iso():
    assert _parse_date("2026-09-28") == date(2026, 9, 28)
    assert _parse_date("2028-02-29") == date(2028, 2, 29)


@pytest.mark.parametrize("texto", ["28/09/2026", "2026-02-29", "2026-13-01", "ayer", ""])
def test_parse_date_rechaza_formatos_o_fechas_invalidas(texto):
    with pytest.raises(ValueError):
        _parse_date(texto)


def test_infer_scope_segun_los_argumentos():
    assert _infer_scope({"bus_shares": [{"bus_alias": "k1r"}]}) == ExpenseScope.VARIOS_BUSES
    assert _infer_scope({"bus_alias": "k1r"}) == ExpenseScope.UN_BUS
    assert _infer_scope({"bus_id": 2}) == ExpenseScope.UN_BUS
    assert _infer_scope({"bus": ""}) == ExpenseScope.EXTRACURRICULAR
    assert _infer_scope({}) == ExpenseScope.EXTRACURRICULAR


def test_parse_scope_normaliza_o_explica_el_error():
    assert _parse_scope({"scope": " Varios_Buses "}) == (ExpenseScope.VARIOS_BUSES, None)
    assert _parse_scope({"scope": "", "bus_alias": "p2r"}) == (ExpenseScope.UN_BUS, None)
    scope, error = _parse_scope({"scope": "medio_bus"})
    assert scope is None
    assert "medio_bus" in error and "un_bus" in error


# ─────────────────────────── gastos: montos (dry_run) ───────────────────────────


@pytest.mark.parametrize("monto", ["0", "0.00", "-5", -20, 0])
async def test_gasto_con_monto_cero_o_negativo_se_rechaza(monto):
    res = await _exec_register_expense(
        _gasto(monto=monto, scope="extracurricular"), None, USUARIO, dry_run=True
    )
    assert "error" in res
    assert "mayor a 0" in res["error"]


@pytest.mark.parametrize("monto", ["cincuenta", "S/ 50", "50,5", None])
async def test_gasto_con_monto_ilegible_se_rechaza(monto):
    res = await _exec_register_expense(
        _gasto(monto=monto, scope="extracurricular"), None, USUARIO, dry_run=True
    )
    assert res == {"error": "monto inválido"}


async def test_gasto_extracurricular_valido_devuelve_vista_previa_sin_persistir():
    res = await _exec_register_expense(
        _gasto(monto="35.50", categoria="Gasolina", scope="extracurricular"), None, USUARIO, dry_run=True
    )
    assert res["ok"] is True and res["preview"] is True
    assert res["monto"] == 35.5
    assert res["categoria"] == "combustible"
    assert res["scope"] == "extracurricular"
    assert res["bus_id"] is None
    assert "id" not in res


async def test_gasto_de_un_bus_resuelve_alias_sin_importar_mayusculas():
    res = await _exec_register_expense(_gasto(bus_alias="p2r"), _db(), USUARIO, dry_run=True)
    assert res["scope"] == "un_bus"
    assert res["bus_id"] == 2
    assert res["bus_alias"] == "P2R"


async def test_bus_id_inventado_se_corrige_con_el_alias():
    # El modelo a veces manda bus_id=99 (inexistente); el alias lo rescata.
    res = await _exec_register_expense(_gasto(bus_id=99, bus_alias="G5S"), _db(), USUARIO, dry_run=True)
    assert res["bus_id"] == 3


async def test_bus_desconocido_devuelve_error_con_los_buses_disponibles():
    res = await _exec_register_expense(_gasto(bus_alias="zzz"), _db(), USUARIO, dry_run=True)
    assert "error" in res
    for alias in ("K1R(id=1)", "P2R(id=2)", "G5S(id=3)"):
        assert alias in res["error"]


async def test_fecha_invalida_via_execute_tool_devuelve_error_y_no_excepcion():
    res = await execute_tool(
        "register_expense",
        _gasto(fecha="15/09/2026", scope="extracurricular"),
        None,
        user_id=USUARIO,
        dry_run=True,
    )
    assert set(res) == {"error"}
    assert "register_expense" in res["error"]


@pytest.mark.parametrize(
    "herramienta, args",
    [
        ("register_expense", {"monto": "40", "fecha": "2026-09-15", "descripcion": "peaje", "bus_alias": "k1r"}),
        (
            "register_extra_income",
            {"bus_alias": "p2r", "fecha": "2026-09-15", "descripcion": "viaje", "monto": "80"},
        ),
        ("change_tarifa", {"bus_alias": "g5s", "fecha_inicio": "2026-10-01", "nuevo_valor": "270"}),
    ],
)
async def test_execute_tool_con_dry_run_devuelve_vista_previa_sin_escribir(herramienta, args):
    # Flujo de voz: execute_tool tiene que pasar dry_run a la herramienta. Si no
    # lo hiciera, la sesión falsa fallaría al primer add/commit y la respuesta
    # sería un error en vez de la vista previa.
    res = await execute_tool(herramienta, args, _db(), user_id=USUARIO, dry_run=True)
    assert res.get("ok") is True, res
    assert res["preview"] is True
    assert "id" not in res


# ─────────────────────────── gastos compartidos (dry_run) ───────────────────────────


async def test_varios_buses_sin_partes_reparte_equitativo():
    res = await _exec_register_expense(
        _gasto(scope="varios_buses", bus_shares=[{"bus_alias": "k1r"}, {"bus_alias": "p2r"}, {"bus_id": 3}]),
        _db(),
        USUARIO,
        dry_run=True,
    )
    assert res["ok"] is True
    assert res["buses"] == [
        {"bus_id": 1, "monto_parte": 33.34},
        {"bus_id": 2, "monto_parte": 33.33},
        {"bus_id": 3, "monto_parte": 33.33},
    ]


async def test_todos_los_buses_sin_lista_usa_toda_la_flota():
    res = await _exec_register_expense(
        _gasto(monto="62", scope="todos_los_buses"), _db(), USUARIO, dry_run=True
    )
    assert res["scope"] == "todos_los_buses"
    assert [b["bus_id"] for b in res["buses"]] == [1, 2, 3]
    assert sum(D(str(b["monto_parte"])) for b in res["buses"]) == D("62")


async def test_partes_explicitas_que_suman_el_total_se_aceptan():
    res = await _exec_register_expense(
        _gasto(
            scope="varios_buses",
            bus_shares=[{"bus_alias": "k1r", "monto_parte": "70"}, {"bus_alias": "p2r", "monto_parte": 30}],
        ),
        _db(),
        USUARIO,
        dry_run=True,
    )
    assert res["buses"] == [{"bus_id": 1, "monto_parte": 70.0}, {"bus_id": 2, "monto_parte": 30.0}]


async def test_partes_que_no_suman_el_total_se_rechazan():
    res = await _exec_register_expense(
        _gasto(
            scope="varios_buses",
            bus_shares=[{"bus_alias": "k1r", "monto_parte": "70"}, {"bus_alias": "p2r", "monto_parte": "20"}],
        ),
        _db(),
        USUARIO,
        dry_run=True,
    )
    assert "error" in res
    assert "suma" in res["error"]


async def test_mezclar_items_con_y_sin_parte_se_rechaza():
    res = await _exec_register_expense(
        _gasto(
            scope="varios_buses",
            bus_shares=[{"bus_alias": "k1r", "monto_parte": "70"}, {"bus_alias": "p2r"}],
        ),
        _db(),
        USUARIO,
        dry_run=True,
    )
    assert "error" in res
    assert "No los mezcles" in res["error"]


@pytest.mark.parametrize("parte", ["0", "-10"])
async def test_parte_cero_o_negativa_se_rechaza(parte):
    res = await _exec_register_expense(
        _gasto(
            scope="varios_buses",
            bus_shares=[{"bus_alias": "k1r", "monto_parte": "100"}, {"bus_alias": "p2r", "monto_parte": parte}],
        ),
        _db(),
        USUARIO,
        dry_run=True,
    )
    assert "error" in res
    assert "P2R" in res["error"]


async def test_bus_repetido_en_el_reparto_se_rechaza():
    res = await _exec_register_expense(
        _gasto(scope="varios_buses", bus_shares=[{"bus_alias": "k1r"}, {"bus_id": 1}]),
        _db(),
        USUARIO,
        dry_run=True,
    )
    assert "error" in res
    assert "repetido" in res["error"]


async def test_varios_buses_sin_lista_pide_bus_shares():
    res = await _exec_register_expense(_gasto(scope="varios_buses"), _db(), USUARIO, dry_run=True)
    assert "error" in res
    assert "bus_shares" in res["error"]


# ─────────────────────────── ingresos extra y tarifas (dry_run) ───────────────────────────


@pytest.mark.parametrize("monto", ["0", "-1", 0])
async def test_ingreso_extra_con_monto_cero_o_negativo_se_rechaza(monto):
    res = await _exec_register_extra_income(
        {"bus_alias": "k1r", "fecha": "2026-09-15", "descripcion": "viaje", "monto": monto},
        _db(),
        USUARIO,
        dry_run=True,
    )
    assert "error" in res
    assert "mayor a 0" in res["error"]


async def test_ingreso_extra_valido_devuelve_vista_previa():
    res = await _exec_register_extra_income(
        {"bus_alias": "P2R", "fecha": "2026-09-15", "descripcion": "viaje interno", "monto": "80"},
        _db(),
        USUARIO,
        dry_run=True,
    )
    assert res == {
        "ok": True,
        "preview": True,
        "fecha": "2026-09-15",
        "monto": 80.0,
        "descripcion": "viaje interno",
        "bus_id": 2,
        "bus_placa": "P2R-732",
        "bus_alias": "P2R",
    }


@pytest.mark.parametrize("valor", ["0", "-150", 0])
async def test_tarifa_con_valor_cero_o_negativo_se_rechaza(valor):
    res = await _exec_change_tarifa(
        {"bus_alias": "k1r", "fecha_inicio": "2026-10-01", "nuevo_valor": valor},
        _db(),
        USUARIO,
        dry_run=True,
    )
    assert "error" in res
    assert "mayor a 0" in res["error"]


async def test_tarifa_con_fin_anterior_al_inicio_se_rechaza():
    res = await _exec_change_tarifa(
        {"bus_alias": "k1r", "fecha_inicio": "2026-10-10", "fecha_fin": "2026-10-01", "nuevo_valor": "270"},
        _db(),
        USUARIO,
        dry_run=True,
    )
    assert res == {"error": "fecha_fin no puede ser anterior a fecha_inicio"}


async def test_tarifa_valida_sin_fin_queda_vigente_indefinidamente():
    res = await _exec_change_tarifa(
        {"bus_alias": "G5S", "fecha_inicio": "2026-10-01", "nuevo_valor": "250.50"},
        _db(),
        USUARIO,
        dry_run=True,
    )
    assert res["ok"] is True and res["preview"] is True
    assert res["bus_id"] == 3
    assert res["nueva_tarifa"] == 250.5
    assert res["vigente_desde"] == "2026-10-01"
    assert res["vigente_hasta"] is None


async def test_tarifa_de_un_solo_dia_es_valida():
    res = await _exec_change_tarifa(
        {"bus_alias": "k1r", "fecha_inicio": "2026-10-01", "fecha_fin": "2026-10-01", "nuevo_valor": "300"},
        _db(),
        USUARIO,
        dry_run=True,
    )
    assert res["vigente_desde"] == res["vigente_hasta"] == "2026-10-01"
