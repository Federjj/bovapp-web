"""Pruebas de integración de la liquidación semanal del chofer (`GET /api/payroll/week`).

La regla de negocio: por cada día trabajado de lunes a sábado se paga el
sueldo diario del bus (90 por defecto), por cada viaje interno (cada ingreso
extra de la semana) el monto por viaje (15 por defecto), y se restan los
adelantos de sueldo (gastos `adelanto_sueldo` de ese bus en la semana).

Se verifica con datos cargados por la API real:
- los límites de la semana (el domingo cae en la semana que acaba de cerrar
  y no suma días) y el cruce de mes;
- que solo cuentan los días, viajes y adelantos de ESE bus y de ESA semana;
- los valores por defecto 90/15 y que un S/ 0 configurado a propósito se
  respeta (no cae al default);
- que el resultado puede ser negativo si los adelantos superan lo ganado.
"""
from __future__ import annotations

from decimal import Decimal

import pytest
from ayudas_api_integracion import crear_bus, crear_gasto, crear_ingreso, dec, marcar_dia

# Semana de liquidación usada en las pruebas: lunes 2 a sábado 7 de marzo de 2026.
LUNES = "2026-03-02"
SABADO = "2026-03-07"
DOMINGO = "2026-03-08"


async def _liquidacion(sesion, bus_id: int, fecha: str) -> dict:  # noqa: ANN001
    resp = await sesion.get("/api/payroll/week", params={"bus_id": bus_id, "fecha": fecha})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _cargar_semana(sesion, bus_id: int) -> None:  # noqa: ANN001
    """3 días trabajados, 1 no trabajado, 2 viajes y un adelanto de S/ 50 en la
    semana, más datos fuera de la semana que no deben contar."""
    for fecha in ("2026-03-02", "2026-03-03", "2026-03-04"):
        await marcar_dia(sesion, bus_id, fecha, True)
    await marcar_dia(sesion, bus_id, "2026-03-05", False)
    await marcar_dia(sesion, bus_id, "2026-03-01", True)  # domingo de la semana anterior
    await marcar_dia(sesion, bus_id, DOMINGO, True)  # domingo: descanso, no suma
    await marcar_dia(sesion, bus_id, "2026-03-09", True)  # lunes siguiente
    await crear_ingreso(sesion, bus_id=bus_id, fecha="2026-03-03", descripcion="Viaje", monto="70")
    await crear_ingreso(sesion, bus_id=bus_id, fecha=SABADO, descripcion="Viaje", monto="70")
    await crear_ingreso(sesion, bus_id=bus_id, fecha="2026-03-09", descripcion="Viaje", monto="70")
    await crear_gasto(
        sesion,
        bus_id=bus_id,
        fecha="2026-03-04",
        descripcion="Adelanto al chofer",
        monto="50",
        categoria="adelanto_sueldo",
    )
    await crear_gasto(
        sesion,
        bus_id=bus_id,
        fecha="2026-02-28",
        descripcion="Adelanto de la semana anterior",
        monto="40",
        categoria="adelanto_sueldo",
    )
    # Un "sueldo" (p. ej. del contador) no es adelanto del chofer.
    await crear_gasto(
        sesion, bus_id=bus_id, fecha="2026-03-04", descripcion="Sueldo", monto="300",
        categoria="sueldo",
    )


async def test_semana_con_valores_por_defecto(usuario_a):
    bus = await crear_bus(usuario_a, "ABC-123", "k1r")
    await _cargar_semana(usuario_a, bus["id"])

    liq = await _liquidacion(usuario_a, bus["id"], "2026-03-04")

    assert (liq["semana_inicio"], liq["semana_fin"]) == (LUNES, SABADO)
    assert liq["usa_default"] is True
    assert dec(liq["sueldo_diario"]) == Decimal("90")
    assert dec(liq["monto_por_viaje"]) == Decimal("15")
    assert liq["dias_trabajados"] == 3
    assert liq["viajes_internos"] == 2
    assert dec(liq["monto_dias"]) == Decimal("270")
    assert dec(liq["monto_viajes"]) == Decimal("30")
    assert dec(liq["bruto"]) == Decimal("300")
    assert [(a["fecha"], dec(a["monto"])) for a in liq["adelantos"]] == [
        ("2026-03-04", Decimal("50"))
    ]
    assert dec(liq["total_adelantos"]) == Decimal("50")
    assert dec(liq["a_pagar"]) == Decimal("250")


@pytest.mark.parametrize("fecha", [LUNES, "2026-03-05", SABADO, DOMINGO])
async def test_cualquier_dia_de_la_semana_devuelve_la_misma_liquidacion(usuario_a, fecha):
    bus = await crear_bus(usuario_a, "ABC-123", "k1r")
    await _cargar_semana(usuario_a, bus["id"])

    liq = await _liquidacion(usuario_a, bus["id"], fecha)

    # El domingo pertenece a la semana que acaba de cerrar (lunes 2 a sábado 7).
    assert (liq["semana_inicio"], liq["semana_fin"]) == (LUNES, SABADO)
    assert dec(liq["a_pagar"]) == Decimal("250")


async def test_sueldo_y_viaje_configurados_en_el_bus_reemplazan_los_defaults(usuario_a):
    bus = await crear_bus(
        usuario_a, "ABC-123", "k1r", sueldo_diario="150", monto_por_viaje="25"
    )
    await _cargar_semana(usuario_a, bus["id"])

    liq = await _liquidacion(usuario_a, bus["id"], LUNES)

    assert liq["usa_default"] is False
    assert dec(liq["monto_dias"]) == Decimal("450")
    assert dec(liq["monto_viajes"]) == Decimal("50")
    assert dec(liq["a_pagar"]) == Decimal("450")  # 450 + 50 - 50


async def test_sueldo_diario_cero_configurado_se_respeta(usuario_a):
    """Chofer que cobra solo por viaje: S/ 0 por día no debe caer al default de 90."""
    bus = await crear_bus(usuario_a, "ABC-123", "k1r", sueldo_diario="0", monto_por_viaje="30")
    await _cargar_semana(usuario_a, bus["id"])

    liq = await _liquidacion(usuario_a, bus["id"], LUNES)

    assert liq["usa_default"] is False
    assert dec(liq["sueldo_diario"]) == 0
    assert dec(liq["monto_dias"]) == 0
    assert dec(liq["monto_viajes"]) == Decimal("60")
    assert dec(liq["a_pagar"]) == Decimal("10")  # 0 + 60 - 50


async def test_monto_por_viaje_cero_se_respeta_y_el_diario_usa_el_default(usuario_a):
    bus = await crear_bus(usuario_a, "ABC-123", "k1r", monto_por_viaje="0")
    await _cargar_semana(usuario_a, bus["id"])

    liq = await _liquidacion(usuario_a, bus["id"], LUNES)

    assert liq["usa_default"] is False  # uno de los dos está configurado
    assert dec(liq["sueldo_diario"]) == Decimal("90")
    assert dec(liq["monto_viajes"]) == 0
    assert dec(liq["a_pagar"]) == Decimal("220")  # 270 + 0 - 50


async def test_editar_el_sueldo_del_bus_recalcula_la_semana(usuario_a):
    bus = await crear_bus(usuario_a, "ABC-123", "k1r")
    await _cargar_semana(usuario_a, bus["id"])

    resp = await usuario_a.patch(f"/api/buses/{bus['id']}", json={"sueldo_diario": "100"})
    liq = await _liquidacion(usuario_a, bus["id"], LUNES)

    assert resp.status_code == 200
    assert dec(liq["monto_dias"]) == Decimal("300")
    assert dec(liq["monto_viajes"]) == Decimal("30")  # el viaje sigue en el default


async def test_solo_cuentan_dias_viajes_y_adelantos_del_mismo_bus(usuario_a):
    bus = await crear_bus(usuario_a, "ABC-123", "k1r")
    otro = await crear_bus(usuario_a, "XYZ-999", "p2r")
    await _cargar_semana(usuario_a, otro["id"])
    await marcar_dia(usuario_a, bus["id"], "2026-03-03", True)

    liq = await _liquidacion(usuario_a, bus["id"], LUNES)

    assert liq["bus_alias"] == "k1r"
    assert liq["dias_trabajados"] == 1
    assert liq["viajes_internos"] == 0
    assert liq["adelantos"] == []
    assert dec(liq["a_pagar"]) == Decimal("90")


async def test_adelanto_compartido_entre_buses_no_se_descuenta_al_chofer(usuario_a):
    bus = await crear_bus(usuario_a, "ABC-123", "k1r")
    otro = await crear_bus(usuario_a, "XYZ-999", "p2r")
    await marcar_dia(usuario_a, bus["id"], "2026-03-03", True)
    gasto = await crear_gasto(
        usuario_a, fecha="2026-03-03", descripcion="Adelanto", monto="100",
        categoria="adelanto_sueldo",
    )
    compartido = await usuario_a.patch(
        f"/api/expenses/{gasto['id']}",
        json={
            "scope": "varios_buses",
            "buses": [
                {"bus_id": bus["id"], "monto_parte": "50"},
                {"bus_id": otro["id"], "monto_parte": "50"},
            ],
        },
    )
    assert compartido.status_code == 200, compartido.text
    assert compartido.json()["scope"] == "varios_buses"

    liq = await _liquidacion(usuario_a, bus["id"], LUNES)

    assert liq["adelantos"] == []
    assert dec(liq["a_pagar"]) == Decimal("90")


async def test_mover_el_adelanto_a_otro_bus_lo_saca_de_la_liquidacion(usuario_a):
    """El adelanto se descuenta al chofer del bus donde está registrado: si se
    corrige el bus del gasto, la liquidación de ambos buses se recalcula."""
    bus = await crear_bus(usuario_a, "ABC-123", "k1r")
    otro = await crear_bus(usuario_a, "XYZ-999", "p2r")
    for bus_id in (bus["id"], otro["id"]):
        await marcar_dia(usuario_a, bus_id, "2026-03-03", True)
    adelanto = await crear_gasto(
        usuario_a, bus_id=bus["id"], fecha="2026-03-04", descripcion="Adelanto", monto="70",
        categoria="adelanto_sueldo",
    )
    antes = await _liquidacion(usuario_a, bus["id"], LUNES)

    movido = await usuario_a.patch(
        f"/api/expenses/{adelanto['id']}", json={"bus_id": otro["id"]}
    )
    despues = await _liquidacion(usuario_a, bus["id"], LUNES)
    del_otro = await _liquidacion(usuario_a, otro["id"], LUNES)

    assert dec(antes["a_pagar"]) == Decimal("20")  # 90 - 70
    assert movido.status_code == 200
    assert despues["adelantos"] == []
    assert dec(despues["a_pagar"]) == Decimal("90")
    assert [a["id"] for a in del_otro["adelantos"]] == [adelanto["id"]]
    assert dec(del_otro["a_pagar"]) == Decimal("20")


async def test_semana_que_cruza_de_mes(usuario_a):
    bus = await crear_bus(usuario_a, "ABC-123", "k1r")
    await marcar_dia(usuario_a, bus["id"], "2026-03-30", True)  # lunes
    await marcar_dia(usuario_a, bus["id"], "2026-03-31", True)
    await marcar_dia(usuario_a, bus["id"], "2026-04-02", True)
    await crear_ingreso(usuario_a, bus_id=bus["id"], fecha="2026-04-04", descripcion="v", monto="9")

    liq = await _liquidacion(usuario_a, bus["id"], "2026-04-01")

    assert (liq["semana_inicio"], liq["semana_fin"]) == ("2026-03-30", "2026-04-04")
    assert liq["dias_trabajados"] == 3
    assert liq["viajes_internos"] == 1
    assert dec(liq["a_pagar"]) == Decimal("285")


async def test_adelantos_mayores_a_lo_ganado_dejan_saldo_negativo(usuario_a):
    bus = await crear_bus(usuario_a, "ABC-123", "k1r")
    await marcar_dia(usuario_a, bus["id"], "2026-03-02", True)
    for fecha in ("2026-03-02", "2026-03-06"):
        await crear_gasto(
            usuario_a, bus_id=bus["id"], fecha=fecha, descripcion="Adelanto", monto="100",
            categoria="adelanto_sueldo",
        )

    liq = await _liquidacion(usuario_a, bus["id"], LUNES)

    assert [a["fecha"] for a in liq["adelantos"]] == ["2026-03-02", "2026-03-06"]
    assert dec(liq["total_adelantos"]) == Decimal("200")
    assert dec(liq["a_pagar"]) == Decimal("-110")


async def test_semana_sin_movimientos_paga_cero(usuario_a):
    bus = await crear_bus(usuario_a, "ABC-123", "k1r")

    liq = await _liquidacion(usuario_a, bus["id"], LUNES)

    assert liq["dias_trabajados"] == 0
    assert liq["viajes_internos"] == 0
    assert dec(liq["bruto"]) == 0
    assert dec(liq["a_pagar"]) == 0


@pytest.mark.parametrize(
    ("params", "esperado"),
    [
        ({"bus_id": 999, "fecha": LUNES}, 404),
        ({"bus_id": 0, "fecha": LUNES}, 422),
        ({"bus_id": 1, "fecha": "no-es-fecha"}, 422),
        ({"bus_id": 1}, 422),
    ],
)
async def test_parametros_invalidos_o_bus_inexistente(usuario_a, params, esperado):
    await crear_bus(usuario_a, "ABC-123", "k1r")

    resp = await usuario_a.get("/api/payroll/week", params=params)

    assert resp.status_code == esperado


async def test_liquidacion_exige_sesion(cliente_anonimo):
    resp = await cliente_anonimo.get("/api/payroll/week", params={"bus_id": 1, "fecha": LUNES})

    assert resp.status_code == 401
