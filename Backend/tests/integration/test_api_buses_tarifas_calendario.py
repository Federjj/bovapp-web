"""Pruebas de integración de buses, tarifas, días trabajados y calendario.

Recorre el flujo real por la API: crear un bus, fijar su tarifa, marcar días
trabajados y no trabajados, cambiar la tarifa por rango
(`POST /api/tarifas/change`) y leer el calendario del mes. Verifica:
- colores automáticos, unicidad y validaciones de buses;
- que un cambio de tarifa desde una fecha no altera los días anteriores y que
  un rango intermedio parte la tarifa vigente en dos;
- que los overrides de un solo día se preservan (o se reemplazan al editar
  ese mismo día) y que la tarifa oficial del mes se propaga a los meses
  cubiertos por completo;
- los totales del calendario: ingresos por tarifa, pérdida potencial por días
  no trabajados, ingresos extra, gastos, ganancia líquida y días de relleno
  que no cuentan en el mes.

"Hoy" se congela en 2026-03-15 para que la propagación de la tarifa oficial
(limitada a hoy + 12 meses) sea determinista.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from ayudas_api_integracion import (
    calendario,
    cambiar_tarifa,
    crear_bus,
    crear_gasto,
    crear_ingreso,
    crear_tarifa,
    dashboard,
    dec,
    dia,
    marcar_dia,
)
from sqlalchemy import func, select

from bovapp.models import DailyRecord, Expense, ExpenseScope, ExtraIncome, Tarifa

HOY = date(2026, 3, 15)


@pytest.fixture(autouse=True)
def hoy_congelado(monkeypatch):  # noqa: ANN001
    monkeypatch.setattr("bovapp.api.tarifas.today_lima", lambda: HOY)


@pytest.fixture
async def bus(usuario_a) -> dict:  # noqa: ANN001
    return await crear_bus(usuario_a, "ABC-123", "k1r")


async def _tarifas(sesion, bus_id: int) -> list[tuple[Decimal, str, str | None]]:  # noqa: ANN001
    resp = await sesion.get("/api/tarifas", params={"bus_id": bus_id})
    assert resp.status_code == 200
    return [(dec(t["valor"]), t["fecha_inicio"], t["fecha_fin"]) for t in resp.json()]


# ─────────────────────────────── Buses ───────────────────────────────


async def test_crear_bus_asigna_colores_de_la_paleta_en_orden(usuario_a):
    primero = await crear_bus(usuario_a, "AAA-001", "a1")
    segundo = await crear_bus(usuario_a, "AAA-002", "a2")
    elegido = await crear_bus(usuario_a, "AAA-003", "a3", color="#123ABC")

    assert primero["color"] == "#EF4444"
    assert segundo["color"] == "#F97316"
    assert elegido["color"] == "#123ABC"
    assert primero["sueldo_diario"] is None and primero["monto_por_viaje"] is None


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"placa": "", "alias": "a1"},
        {"placa": "AAA-001", "alias": "x" * 21},
        {"placa": "AAA-001", "alias": "a1", "color": "rojo"},
        {"placa": "AAA-001", "alias": "a1", "sueldo_diario": "-1"},
    ],
)
async def test_crear_bus_con_datos_invalidos_responde_422(usuario_a, cuerpo):
    resp = await usuario_a.post("/api/buses", json=cuerpo)

    assert resp.status_code == 422
    assert (await usuario_a.get("/api/buses")).json() == []


async def test_placa_o_alias_repetido_responde_409(usuario_a, bus):
    misma_placa = await usuario_a.post("/api/buses", json={"placa": "ABC-123", "alias": "otro"})
    mismo_alias = await usuario_a.post("/api/buses", json={"placa": "XYZ-999", "alias": "k1r"})

    assert misma_placa.status_code == 409
    assert mismo_alias.status_code == 409
    assert len((await usuario_a.get("/api/buses")).json()) == 1


async def test_editar_bus_cambia_solo_los_campos_enviados(usuario_a, bus):
    resp = await usuario_a.patch(
        f"/api/buses/{bus['id']}", json={"modelo": "Volvo B7R", "sueldo_diario": "130"}
    )

    assert resp.status_code == 200
    cuerpo = resp.json()
    assert cuerpo["modelo"] == "Volvo B7R"
    assert dec(cuerpo["sueldo_diario"]) == Decimal("130")
    assert cuerpo["placa"] == "ABC-123"
    assert cuerpo["alias"] == "k1r"


async def test_borrar_bus_elimina_sus_tarifas_dias_e_ingresos(usuario_a, bus, db):
    tarifa = await crear_tarifa(usuario_a, bus["id"], "500", "2026-03-01")
    await marcar_dia(usuario_a, bus["id"], "2026-03-02", True, tarifa["id"])
    await crear_ingreso(
        usuario_a, bus_id=bus["id"], fecha="2026-03-02", descripcion="Viaje", monto="50"
    )
    gasto = await crear_gasto(
        usuario_a, bus_id=bus["id"], fecha="2026-03-02", descripcion="Aceite", monto="40"
    )

    resp = await usuario_a.delete(f"/api/buses/{bus['id']}")

    assert resp.status_code == 204
    assert (await usuario_a.get(f"/api/buses/{bus['id']}")).status_code == 404
    for modelo in (Tarifa, DailyRecord, ExtraIncome):
        assert (await db.execute(select(func.count()).select_from(modelo))).scalar_one() == 0
    # El gasto se conserva, sin bus (comportamiento documentado de ON DELETE SET NULL).
    restante = await db.get(Expense, gasto["id"])
    assert restante is not None
    assert restante.bus_id is None
    assert restante.scope == ExpenseScope.UN_BUS


# ─────────────────────────────── Tarifas ───────────────────────────────


@pytest.mark.parametrize("valor", ["0", "-10"])
async def test_tarifa_con_valor_no_positivo_responde_422(usuario_a, bus, valor):
    resp = await usuario_a.post(
        "/api/tarifas",
        json={"bus_id": bus["id"], "valor": valor, "fecha_inicio": "2026-03-01"},
    )
    por_rango = await usuario_a.post(
        "/api/tarifas/change",
        json={
            "bus_id": bus["id"],
            "nuevo_valor": valor,
            "fecha_inicio": "2026-03-01",
            "fecha_fin": None,
        },
    )

    assert resp.status_code == 422
    assert por_rango.status_code == 422
    assert await _tarifas(usuario_a, bus["id"]) == []


async def test_tarifa_con_fin_anterior_al_inicio_responde_422(usuario_a, bus):
    directa = await usuario_a.post(
        "/api/tarifas",
        json={
            "bus_id": bus["id"],
            "valor": "500",
            "fecha_inicio": "2026-03-10",
            "fecha_fin": "2026-03-01",
        },
    )
    por_rango = await usuario_a.post(
        "/api/tarifas/change",
        json={
            "bus_id": bus["id"],
            "nuevo_valor": "500",
            "fecha_inicio": "2026-03-10",
            "fecha_fin": "2026-03-01",
        },
    )

    assert directa.status_code == 422
    assert por_rango.status_code == 422
    assert await _tarifas(usuario_a, bus["id"]) == []


async def test_editar_tarifa_con_fin_anterior_al_inicio_responde_422_y_no_la_cambia(
    usuario_a, bus
):
    tarifa = await crear_tarifa(usuario_a, bus["id"], "500", "2026-03-10", "2026-03-20")

    resp = await usuario_a.patch(
        f"/api/tarifas/{tarifa['id']}", json={"valor": "640", "fecha_fin": "2026-03-01"}
    )

    assert resp.status_code == 422
    # Ni el valor ni las fechas quedan a medias: la edición se descarta entera.
    assert await _tarifas(usuario_a, bus["id"]) == [
        (Decimal("500"), "2026-03-10", "2026-03-20")
    ]


async def test_cambio_de_tarifa_de_un_bus_no_toca_las_tarifas_ni_los_dias_de_otro(
    usuario_a, bus
):
    otro = await crear_bus(usuario_a, "XYZ-999", "p2r")
    t_otro = await crear_tarifa(usuario_a, otro["id"], "900", "2026-01-01")
    dia_otro = await marcar_dia(usuario_a, otro["id"], "2026-03-20", True, t_otro["id"])
    await crear_tarifa(usuario_a, bus["id"], "500", "2026-01-01")

    cambio = await cambiar_tarifa(usuario_a, bus["id"], "600", "2026-03-01", None)

    assert cambio["affected_records"] == 0
    assert await _tarifas(usuario_a, otro["id"]) == [(Decimal("900"), "2026-01-01", None)]
    leido = (await usuario_a.get(f"/api/records/{dia_otro['id']}")).json()
    assert leido["tarifa_aplicada_id"] == t_otro["id"]
    marzo_otro = await calendario(usuario_a, otro["id"], 2026, 3)
    assert dec(marzo_otro["totals"]["ganancia_bruta_tarifa"]) == Decimal("900")
    assert marzo_otro["monthly_rate"] is None  # la tarifa oficial es por bus


async def test_cambio_de_tarifa_desde_una_fecha_no_altera_los_dias_anteriores(
    usuario_a, bus
):
    t1 = await crear_tarifa(usuario_a, bus["id"], "500", "2026-01-01")
    antes = [
        await marcar_dia(usuario_a, bus["id"], f"2026-03-{d:02d}", True, t1["id"])
        for d in (2, 3, 10)
    ]
    await marcar_dia(usuario_a, bus["id"], "2026-03-05", False, t1["id"])
    despues = await marcar_dia(usuario_a, bus["id"], "2026-03-20", True, t1["id"])

    cambio = await cambiar_tarifa(usuario_a, bus["id"], "600", "2026-03-16", None)

    assert cambio["modified_tarifas"] == 1
    assert cambio["deleted_tarifas"] == 0
    assert cambio["affected_records"] == 1  # solo el 20 cae en el rango
    assert await _tarifas(usuario_a, bus["id"]) == [
        (Decimal("600"), "2026-03-16", None),
        (Decimal("500"), "2026-01-01", "2026-03-15"),
    ]
    nueva_id = cambio["tarifa"]["id"]
    for registro in antes:
        leido = (await usuario_a.get(f"/api/records/{registro['id']}")).json()
        assert leido["tarifa_aplicada_id"] == t1["id"]
    assert (await usuario_a.get(f"/api/records/{despues['id']}")).json()[
        "tarifa_aplicada_id"
    ] == nueva_id

    marzo = await calendario(usuario_a, bus["id"], 2026, 3)
    assert dec(dia(marzo, "2026-03-02")["tarifa_valor"]) == Decimal("500")
    assert dec(dia(marzo, "2026-03-15")["tarifa_valor"]) == Decimal("500")
    assert dec(dia(marzo, "2026-03-16")["tarifa_valor"]) == Decimal("600")
    assert dec(dia(marzo, "2026-03-20")["tarifa_valor"]) == Decimal("600")
    totales = marzo["totals"]
    assert totales["dias_trabajados"] == 4
    assert totales["dias_no_trabajados"] == 1
    assert dec(totales["ganancia_bruta_tarifa"]) == Decimal("2100")  # 3x500 + 600
    assert dec(totales["perdida_potencial"]) == Decimal("500")
    # Febrero (antes del cambio) sigue íntegro a 500.
    febrero = await calendario(usuario_a, bus["id"], 2026, 2)
    assert {dec(d["tarifa_valor"]) for d in febrero["days"]} == {Decimal("500")}


async def test_cambio_en_un_rango_intermedio_parte_la_tarifa_en_dos(usuario_a, bus):
    t1 = await crear_tarifa(usuario_a, bus["id"], "500", "2026-01-01")
    for d in (9, 11, 13):
        await marcar_dia(usuario_a, bus["id"], f"2026-03-{d:02d}", True, t1["id"])

    cambio = await cambiar_tarifa(usuario_a, bus["id"], "700", "2026-03-10", "2026-03-12")

    assert cambio["modified_tarifas"] == 1
    assert cambio["deleted_tarifas"] == 0
    assert cambio["affected_records"] == 1
    assert await _tarifas(usuario_a, bus["id"]) == [
        (Decimal("500"), "2026-03-13", None),
        (Decimal("700"), "2026-03-10", "2026-03-12"),
        (Decimal("500"), "2026-01-01", "2026-03-09"),
    ]
    marzo = await calendario(usuario_a, bus["id"], 2026, 3)
    valores = {d: dec(dia(marzo, f"2026-03-{d:02d}")["tarifa_valor"]) for d in (9, 10, 12, 13, 31)}
    assert valores == {
        9: Decimal("500"),
        10: Decimal("700"),
        12: Decimal("700"),
        13: Decimal("500"),
        31: Decimal("500"),
    }
    assert dec(marzo["totals"]["ganancia_bruta_tarifa"]) == Decimal("1700")
    # El rango no cubre un mes completo: no fija tarifa oficial.
    assert marzo["monthly_rate"] is None


async def test_cambio_que_cubre_una_tarifa_entera_la_elimina(usuario_a, bus):
    await crear_tarifa(usuario_a, bus["id"], "430", "2026-03-10", "2026-03-20")

    cambio = await cambiar_tarifa(usuario_a, bus["id"], "510", "2026-03-01", "2026-03-31")

    assert cambio["deleted_tarifas"] == 1
    assert cambio["modified_tarifas"] == 0
    assert await _tarifas(usuario_a, bus["id"]) == [(Decimal("510"), "2026-03-01", "2026-03-31")]


async def test_override_de_un_dia_se_preserva_al_cambiar_el_rango(usuario_a, bus):
    await crear_tarifa(usuario_a, bus["id"], "500", "2026-03-01")
    override = await cambiar_tarifa(usuario_a, bus["id"], "640", "2026-03-20", "2026-03-20")
    await marcar_dia(usuario_a, bus["id"], "2026-03-20", True, override["tarifa"]["id"])

    cambio = await cambiar_tarifa(usuario_a, bus["id"], "590", "2026-03-01", None)

    assert cambio["affected_records"] == 0  # el día 20 conserva su override
    marzo = await calendario(usuario_a, bus["id"], 2026, 3)
    assert dec(dia(marzo, "2026-03-19")["tarifa_valor"]) == Decimal("590")
    assert dec(dia(marzo, "2026-03-20")["tarifa_valor"]) == Decimal("640")
    assert dec(dia(marzo, "2026-03-21")["tarifa_valor"]) == Decimal("590")
    assert dec(marzo["totals"]["ganancia_bruta_tarifa"]) == Decimal("640")


async def test_reeditar_el_mismo_dia_reemplaza_el_override_sin_duplicarlo(usuario_a, bus):
    await crear_tarifa(usuario_a, bus["id"], "500", "2026-03-01")
    await cambiar_tarifa(usuario_a, bus["id"], "640", "2026-03-20", "2026-03-20")

    await cambiar_tarifa(usuario_a, bus["id"], "700", "2026-03-20", "2026-03-20")

    tarifas = await _tarifas(usuario_a, bus["id"])
    cubren_el_20 = [
        t for t in tarifas if t[1] <= "2026-03-20" and (t[2] is None or t[2] >= "2026-03-20")
    ]
    assert cubren_el_20 == [(Decimal("700"), "2026-03-20", "2026-03-20")]
    marzo = await calendario(usuario_a, bus["id"], 2026, 3)
    assert dec(dia(marzo, "2026-03-20")["tarifa_valor"]) == Decimal("700")
    assert dec(dia(marzo, "2026-03-21")["tarifa_valor"]) == Decimal("500")


async def test_sin_preservar_overrides_el_cambio_pisa_el_dia_ajustado(usuario_a, bus):
    await crear_tarifa(usuario_a, bus["id"], "500", "2026-03-01")
    await cambiar_tarifa(usuario_a, bus["id"], "640", "2026-03-20", "2026-03-20")

    await cambiar_tarifa(
        usuario_a, bus["id"], "590", "2026-03-01", None, preserve_day_overrides=False
    )

    assert await _tarifas(usuario_a, bus["id"]) == [(Decimal("590"), "2026-03-01", None)]
    marzo = await calendario(usuario_a, bus["id"], 2026, 3)
    assert dec(dia(marzo, "2026-03-20")["tarifa_valor"]) == Decimal("590")


async def test_cambio_propaga_la_tarifa_oficial_solo_a_meses_completos(usuario_a, bus):
    await cambiar_tarifa(usuario_a, bus["id"], "515", "2026-01-01", "2026-07-12")

    async def oficial(mes: int):
        resp = await usuario_a.get(
            "/api/monthly-rates", params={"bus_id": bus["id"], "year": 2026, "month": mes}
        )
        assert resp.status_code == 200
        return resp.json()

    for mes in range(1, 7):
        assert dec((await oficial(mes))["valor"]) == Decimal("515")
    assert await oficial(7) is None  # julio no está cubierto completo
    assert dec((await calendario(usuario_a, bus["id"], 2026, 6))["monthly_rate"]) == Decimal(
        "515"
    )


async def test_cambio_indefinido_fija_tarifa_oficial_hasta_doce_meses_despues_de_hoy(
    usuario_a, bus
):
    await cambiar_tarifa(usuario_a, bus["id"], "600", "2026-03-16", None)

    abril = await calendario(usuario_a, bus["id"], 2026, 4)
    marzo_2027 = await calendario(usuario_a, bus["id"], 2027, 3)
    abril_2027 = await calendario(usuario_a, bus["id"], 2027, 4)
    marzo = await calendario(usuario_a, bus["id"], 2026, 3)

    assert dec(abril["monthly_rate"]) == Decimal("600")
    assert dec(marzo_2027["monthly_rate"]) == Decimal("600")
    assert abril_2027["monthly_rate"] is None  # fuera del tope de hoy + 12 meses
    assert marzo["monthly_rate"] is None  # marzo empieza antes del 16
    # Aunque no haya tarifa oficial, el día sí se valoriza con la tarifa vigente.
    assert dec(dia(abril_2027, "2027-04-01")["tarifa_valor"]) == Decimal("600")


# ─────────────────────────────── Días trabajados ───────────────────────────────


async def test_marcar_dos_veces_el_mismo_dia_responde_409(usuario_a, bus):
    await marcar_dia(usuario_a, bus["id"], "2026-03-02", True)

    resp = await usuario_a.post(
        "/api/records", json={"bus_id": bus["id"], "fecha": "2026-03-02", "trabajado": False}
    )

    assert resp.status_code == 409


async def test_marcar_dia_con_la_tarifa_de_otro_bus_propio_responde_422(usuario_a, bus):
    otro = await crear_bus(usuario_a, "XYZ-999", "p2r")
    tarifa_otro = await crear_tarifa(usuario_a, otro["id"], "900", "2026-03-01")

    resp = await usuario_a.post(
        "/api/records",
        json={
            "bus_id": bus["id"],
            "fecha": "2026-03-02",
            "trabajado": True,
            "tarifa_aplicada_id": tarifa_otro["id"],
        },
    )

    assert resp.status_code == 422
    assert (await usuario_a.get("/api/records")).json() == []


async def test_desmarcar_un_dia_lo_pasa_a_perdida_potencial(usuario_a, bus):
    t1 = await crear_tarifa(usuario_a, bus["id"], "500", "2026-03-01")
    registro = await marcar_dia(usuario_a, bus["id"], "2026-03-02", True, t1["id"])

    resp = await usuario_a.patch(f"/api/records/{registro['id']}", json={"trabajado": False})

    assert resp.status_code == 200
    totales = (await calendario(usuario_a, bus["id"], 2026, 3))["totals"]
    assert totales["dias_trabajados"] == 0
    assert totales["dias_no_trabajados"] == 1
    assert dec(totales["ganancia_bruta_tarifa"]) == 0
    assert dec(totales["perdida_potencial"]) == Decimal("500")


async def test_borrar_el_registro_deja_el_dia_sin_registro(usuario_a, bus):
    registro = await marcar_dia(usuario_a, bus["id"], "2026-03-02", True)

    resp = await usuario_a.delete(f"/api/records/{registro['id']}")

    assert resp.status_code == 204
    marzo = await calendario(usuario_a, bus["id"], 2026, 3)
    assert dia(marzo, "2026-03-02")["trabajado"] is None
    assert marzo["totals"]["dias_sin_registro"] == 31


# ─────────────────────────────── Calendario ───────────────────────────────


async def test_calendario_del_mes_calcula_los_totales(usuario_a, bus):
    t1 = await crear_tarifa(usuario_a, bus["id"], "500", "2026-03-01")
    for d in (2, 3, 4):
        await marcar_dia(usuario_a, bus["id"], f"2026-03-{d:02d}", True, t1["id"])
    await marcar_dia(usuario_a, bus["id"], "2026-03-05", False, t1["id"])
    await crear_gasto(
        usuario_a,
        bus_id=bus["id"],
        fecha="2026-03-03",
        descripcion="Petróleo",
        monto="150.00",
        categoria="combustible",
    )
    await crear_gasto(
        usuario_a,
        bus_id=bus["id"],
        fecha="2026-03-04",
        descripcion="Peaje Ancón",
        monto="20.50",
        categoria="peaje",
    )
    await crear_ingreso(
        usuario_a, bus_id=bus["id"], fecha="2026-03-04", descripcion="Viaje", monto="80.00"
    )
    await usuario_a.put(
        "/api/monthly-notes",
        json={"bus_id": bus["id"], "year": 2026, "month": 3, "contenido": "Cambiar llantas"},
    )

    marzo = await calendario(usuario_a, bus["id"], 2026, 3)

    assert marzo["bus_alias"] == "k1r"
    assert len(marzo["days"]) == 31
    assert dia(marzo, "2026-03-01")["trabajado"] is None
    assert dec(dia(marzo, "2026-03-01")["tarifa_valor"]) == Decimal("500")
    assert dia(marzo, "2026-03-02")["trabajado"] is True
    assert dia(marzo, "2026-03-05")["trabajado"] is False
    totales = marzo["totals"]
    assert totales["dias_trabajados"] == 3
    assert totales["dias_no_trabajados"] == 1
    assert totales["dias_sin_registro"] == 27
    assert dec(totales["ganancia_bruta_tarifa"]) == Decimal("1500")
    assert dec(totales["extra_incomes_total"]) == Decimal("80")
    assert dec(totales["ganancia_bruta_total"]) == Decimal("1580")
    assert dec(totales["perdida_potencial"]) == Decimal("500")
    assert dec(totales["total_gastos"]) == Decimal("170.50")
    assert dec(totales["ganancia_liquida"]) == Decimal("1409.50")
    por_categoria = [
        (g["categoria"], dec(g["total"]), g["count"]) for g in marzo["expenses_by_category"]
    ]
    assert por_categoria == [("combustible", Decimal("150"), 1), ("peaje", Decimal("20.50"), 1)]
    assert [e["descripcion"] for e in marzo["expenses"]] == ["Petróleo", "Peaje Ancón"]
    assert [dec(e["monto"]) for e in marzo["extra_incomes"]] == [Decimal("80")]
    assert marzo["monthly_note"] == "Cambiar llantas"


async def test_calendario_no_mezcla_datos_de_otro_mes_ni_de_otro_bus(usuario_a, bus):
    otro = await crear_bus(usuario_a, "XYZ-999", "p2r")
    t1 = await crear_tarifa(usuario_a, bus["id"], "500", "2026-01-01")
    t2 = await crear_tarifa(usuario_a, otro["id"], "900", "2026-01-01")
    await marcar_dia(usuario_a, bus["id"], "2026-04-01", True, t1["id"])  # otro mes
    await marcar_dia(usuario_a, otro["id"], "2026-03-02", True, t2["id"])  # otro bus
    await crear_gasto(usuario_a, bus_id=otro["id"], fecha="2026-03-02", descripcion="x", monto="99")

    totales = (await calendario(usuario_a, bus["id"], 2026, 3))["totals"]

    assert totales["dias_trabajados"] == 0
    assert dec(totales["ganancia_bruta_tarifa"]) == 0
    assert dec(totales["total_gastos"]) == 0


async def test_dia_trabajado_sin_tarifa_no_suma_ingresos_ni_perdida(usuario_a, bus):
    await marcar_dia(usuario_a, bus["id"], "2026-03-02", True)
    await marcar_dia(usuario_a, bus["id"], "2026-03-03", False)

    marzo = await calendario(usuario_a, bus["id"], 2026, 3)

    assert dia(marzo, "2026-03-02")["tarifa_valor"] is None
    assert marzo["totals"]["dias_trabajados"] == 1
    assert dec(marzo["totals"]["ganancia_bruta_tarifa"]) == 0
    assert dec(marzo["totals"]["perdida_potencial"]) == 0


async def test_dias_de_relleno_se_informan_pero_no_cuentan_en_el_mes(usuario_a, bus):
    """Marzo 2026 empieza en domingo: el grid lun-dom trae del 23 al 28 de
    febrero y del 1 al 5 de abril como días de relleno."""
    t1 = await crear_tarifa(usuario_a, bus["id"], "500", "2026-02-01")
    await marcar_dia(usuario_a, bus["id"], "2026-02-27", True, t1["id"])
    await crear_gasto(
        usuario_a,
        bus_id=bus["id"],
        fecha="2026-02-27",
        descripcion="Petróleo",
        monto="100",
        categoria="combustible",
    )

    marzo = await calendario(usuario_a, bus["id"], 2026, 3)

    fechas = [d["fecha"] for d in marzo["overflow_days"]]
    assert fechas[0] == "2026-02-23" and fechas[5] == "2026-02-28"
    assert fechas[6:] == [f"2026-04-0{d}" for d in range(1, 6)]
    relleno = next(d for d in marzo["overflow_days"] if d["fecha"] == "2026-02-27")
    assert relleno["trabajado"] is True
    assert relleno["expenses_count"] == 1
    assert relleno["has_fuel"] is True
    assert marzo["totals"]["dias_trabajados"] == 0
    assert dec(marzo["totals"]["total_gastos"]) == 0


async def test_tarifa_oficial_del_mes_fijada_a_mano_aparece_en_el_calendario(usuario_a, bus):
    resp = await usuario_a.put(
        "/api/monthly-rates",
        json={"bus_id": bus["id"], "year": 2026, "month": 3, "valor": "530"},
    )
    assert resp.status_code == 200

    marzo = await calendario(usuario_a, bus["id"], 2026, 3)
    borrado = await usuario_a.delete(
        "/api/monthly-rates", params={"bus_id": bus["id"], "year": 2026, "month": 3}
    )
    despues = await calendario(usuario_a, bus["id"], 2026, 3)

    assert dec(marzo["monthly_rate"]) == Decimal("530")
    assert borrado.status_code == 204
    assert despues["monthly_rate"] is None


@pytest.mark.parametrize(
    "params",
    [
        {"year": 2026, "month": 13},
        {"year": 1999, "month": 1},
        {"month": 3},
    ],
)
async def test_calendario_valida_los_parametros(usuario_a, bus, params):
    resp = await usuario_a.get("/api/calendar", params={"bus_id": bus["id"], **params})

    assert resp.status_code == 422


async def test_dashboard_coincide_con_el_calendario_cuando_los_dias_llevan_tarifa(
    usuario_a, bus
):
    t1 = await crear_tarifa(usuario_a, bus["id"], "500", "2026-03-01")
    for d in (2, 3):
        await marcar_dia(usuario_a, bus["id"], f"2026-03-{d:02d}", True, t1["id"])
    await marcar_dia(usuario_a, bus["id"], "2026-03-04", False, t1["id"])

    marzo = await calendario(usuario_a, bus["id"], 2026, 3)
    resumen = await dashboard(usuario_a, "2026-03-01", "2026-03-31")

    fila = resumen["buses"][0]
    assert dec(fila["ganancia_bruta"]) == dec(marzo["totals"]["ganancia_bruta_total"])
    assert fila["dias_trabajados"] == 2
    assert fila["dias_no_trabajados"] == 1
    assert fila["dias_sin_registro"] == 28


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: el dashboard valoriza los días solo por tarifa_aplicada_id (OUTER JOIN) "
        "y no cae a la tarifa vigente como el calendario. Un día trabajado registrado "
        "antes de crear la tarifa (POST /api/tarifas) suma S/ 500 en el calendario y "
        "S/ 0 en el dashboard. Diferencia listada en documentacion/05-modelo-de-datos.md 9.9."
    ),
)
async def test_dashboard_y_calendario_coinciden_si_el_dia_no_tiene_tarifa_aplicada(
    usuario_a, bus
):
    await marcar_dia(usuario_a, bus["id"], "2026-03-02", True)  # aún no hay tarifa
    await crear_tarifa(usuario_a, bus["id"], "500", "2026-03-01")

    marzo = await calendario(usuario_a, bus["id"], 2026, 3)
    resumen = await dashboard(usuario_a, "2026-03-01", "2026-03-31")

    assert dec(marzo["totals"]["ganancia_bruta_tarifa"]) == Decimal("500")
    assert dec(resumen["buses"][0]["ganancia_bruta"]) == Decimal("500")


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: al partir una tarifa (POST /api/tarifas/change con un rango intermedio) los "
        "días posteriores al rango siguen apuntando a la tarifa original recortada, no al "
        "tramo nuevo que los cubre. Si otro cambio borra luego esa tarifa, esos días quedan "
        "con tarifa_aplicada_id NULL y el dashboard deja de sumarlos (el calendario sí, con "
        "la vigente). Se llega solo con el flujo de la web (/change)."
    ),
)
async def test_dias_despues_de_partir_la_tarifa_siguen_sumando_en_el_dashboard(
    usuario_a, bus
):
    t1 = await crear_tarifa(usuario_a, bus["id"], "500", "2026-01-01")
    await marcar_dia(usuario_a, bus["id"], "2026-03-13", True, t1["id"])
    await cambiar_tarifa(usuario_a, bus["id"], "700", "2026-03-10", "2026-03-12")
    await cambiar_tarifa(usuario_a, bus["id"], "590", "2026-01-01", "2026-03-09")

    marzo = await calendario(usuario_a, bus["id"], 2026, 3)
    resumen = await dashboard(usuario_a, "2026-03-01", "2026-03-31")

    assert dec(marzo["totals"]["ganancia_bruta_tarifa"]) == Decimal("500")
    assert dec(resumen["buses"][0]["ganancia_bruta"]) == Decimal("500")


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: los esquemas de PATCH aceptan null explícito en campos NOT NULL (placa, "
        "alias, valor y fecha_inicio de la tarifa, trabajado del día). El null llega a la "
        "BD: la tarifa y el día responden 500 (IntegrityError/TypeError sin capturar) y el "
        "bus responde 409 'Placa o alias ya existe', que es engañoso. Debería ser 422."
    ),
)
@pytest.mark.parametrize(
    ("recurso", "cambio"),
    [
        ("bus", {"placa": None}),
        ("bus", {"alias": None}),
        ("tarifa", {"valor": None}),
        ("tarifa", {"fecha_inicio": None}),
        ("registro", {"trabajado": None}),
    ],
)
async def test_patch_con_null_en_campo_obligatorio_responde_422(
    usuario_a, bus, sesion_tolerante, recurso, cambio
):
    tarifa = await crear_tarifa(usuario_a, bus["id"], "500", "2026-03-01", "2026-03-31")
    registro = await marcar_dia(usuario_a, bus["id"], "2026-03-02", True, tarifa["id"])
    rutas = {
        "bus": f"/api/buses/{bus['id']}",
        "tarifa": f"/api/tarifas/{tarifa['id']}",
        "registro": f"/api/records/{registro['id']}",
    }

    resp = await sesion_tolerante(usuario_a).patch(rutas[recurso], json=cambio)

    assert resp.status_code == 422
