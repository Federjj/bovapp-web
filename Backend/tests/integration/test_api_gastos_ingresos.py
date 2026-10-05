"""Pruebas de integración de gastos e ingresos extra y su efecto en los totales.

Cubre por la API real:
- Gasto de un bus, gasto extracurricular (sin bus) y gasto compartido entre
  varios buses (partes que deben sumar el total), incluido el reparto
  equitativo en centavos que hace la confirmación de voz
  (`POST /api/voice/confirm`) cuando no se pasan las partes.
- Validaciones: monto 0, negativo o con más de 2 decimales, descripción
  vacía, categoría inexistente, reparto que no cuadra o con buses repetidos.
- Edición (monto, categoría, bus, alcance) y borrado.
- Ingresos extra: alta, validaciones, edición y borrado.
- Cómo impacta todo en el calendario del bus y en el dashboard
  (`ganancia_bruta`, gastos por bus, gastos generales, ranking y desglose por
  categoría, con y sin filtro de buses).
"""
from __future__ import annotations

from decimal import Decimal

import pytest
from ayudas_api_integracion import (
    calendario,
    crear_bus,
    crear_gasto,
    crear_ingreso,
    crear_tarifa,
    dashboard,
    dec,
    marcar_dia,
)
from sqlalchemy import func, select

from bovapp.models import ExpenseBus


@pytest.fixture
async def buses(usuario_a) -> list[dict]:  # noqa: ANN001
    """Tres buses del usuario A, en orden de id."""
    return [
        await crear_bus(usuario_a, "ABC-001", "k1r"),
        await crear_bus(usuario_a, "ABC-002", "p2r"),
        await crear_bus(usuario_a, "ABC-003", "g5s"),
    ]


async def _gastos_del_mes(sesion, bus_id: int) -> Decimal:  # noqa: ANN001
    return dec((await calendario(sesion, bus_id, 2026, 3))["totals"]["total_gastos"])


async def _compartir(sesion, gasto_id: int, partes: list[tuple[int, str]], scope="varios_buses"):  # noqa: ANN001, ANN202
    return await sesion.patch(
        f"/api/expenses/{gasto_id}",
        json={
            "scope": scope,
            "buses": [{"bus_id": b, "monto_parte": p} for b, p in partes],
        },
    )


async def _repartir(sesion, gasto_id: int, partes: list[tuple[int, str]]) -> dict:  # noqa: ANN001
    """Convierte el gasto en compartido verificando que el reparto se guardó."""
    resp = await _compartir(sesion, gasto_id, partes)
    assert resp.status_code == 200, resp.text
    cuerpo = resp.json()
    assert sorted(b["bus_id"] for b in cuerpo["buses"]) == sorted(b for b, _ in partes)
    return cuerpo


# ─────────────────────────────── Gasto de un bus ───────────────────────────────


async def test_gasto_de_un_bus_se_registra_y_suma_en_su_calendario(usuario_a, buses):
    k1r, p2r, _ = buses

    gasto = await crear_gasto(
        usuario_a,
        bus_id=k1r["id"],
        fecha="2026-03-03",
        descripcion="Petróleo",
        monto="150.50",
        categoria="combustible",
    )

    assert gasto["scope"] == "un_bus"
    assert gasto["bus_id"] == k1r["id"]
    assert gasto["created_by"] == "manual"
    assert dec(gasto["monto"]) == Decimal("150.50")
    assert await _gastos_del_mes(usuario_a, k1r["id"]) == Decimal("150.50")
    assert await _gastos_del_mes(usuario_a, p2r["id"]) == 0
    listado = (await usuario_a.get("/api/expenses")).json()
    assert [(g["id"], g["bus_alias"], g["invoice_id"]) for g in listado] == [
        (gasto["id"], "k1r", None)
    ]


async def test_gasto_sin_bus_es_extracurricular_y_no_toca_ningun_bus(usuario_a, buses):
    k1r = buses[0]

    gasto = await crear_gasto(
        usuario_a, fecha="2026-03-03", descripcion="Contador", monto="200", categoria="sueldo"
    )

    assert gasto["scope"] == "extracurricular"
    assert gasto["bus_id"] is None
    assert await _gastos_del_mes(usuario_a, k1r["id"]) == 0
    resumen = await dashboard(usuario_a, "2026-03-01", "2026-03-31")
    assert dec(resumen["totals"]["gastos_generales"]) == Decimal("200")
    assert dec(resumen["totals"]["gastos_por_bus"]) == 0
    assert dec(resumen["totals"]["total_gastos"]) == Decimal("200")


async def test_gasto_de_bus_inexistente_responde_404(usuario_a):
    resp = await usuario_a.post(
        "/api/expenses",
        json={"bus_id": 999, "fecha": "2026-03-03", "descripcion": "x", "monto": "10"},
    )

    assert resp.status_code == 404


@pytest.mark.parametrize(
    "cambio",
    [
        {"monto": "0"},
        {"monto": "-5"},
        {"monto": "10.123"},
        {"descripcion": ""},
        {"categoria": "nafta"},
        {"fecha": "2026-02-30"},
    ],
)
async def test_gasto_con_datos_invalidos_responde_422(usuario_a, buses, cambio):
    base = {
        "bus_id": buses[0]["id"],
        "fecha": "2026-03-03",
        "descripcion": "Petróleo",
        "monto": "100",
    }

    resp = await usuario_a.post("/api/expenses", json={**base, **cambio})

    assert resp.status_code == 422
    assert (await usuario_a.get("/api/expenses")).json() == []


# ─────────────────────────────── Gasto compartido ───────────────────────────────


async def test_gasto_compartido_reparte_las_partes_en_cada_calendario(usuario_a, buses):
    k1r, p2r, g5s = buses
    gasto = await crear_gasto(
        usuario_a,
        fecha="2026-03-10",
        descripcion="Seguro flota",
        monto="100.00",
        categoria="soat_seguro",
    )

    resp = await _compartir(
        usuario_a,
        gasto["id"],
        [(k1r["id"], "33.34"), (p2r["id"], "33.33"), (g5s["id"], "33.33")],
    )

    assert resp.status_code == 200
    cuerpo = resp.json()
    assert cuerpo["scope"] == "varios_buses"
    assert cuerpo["bus_id"] is None
    assert sorted((b["alias"], dec(b["monto_parte"])) for b in cuerpo["buses"]) == [
        ("g5s", Decimal("33.33")),
        ("k1r", Decimal("33.34")),
        ("p2r", Decimal("33.33")),
    ]
    marzo_k1r = await calendario(usuario_a, k1r["id"], 2026, 3)
    assert dec(marzo_k1r["totals"]["total_gastos"]) == Decimal("33.34")
    [visto] = marzo_k1r["expenses"]
    assert dec(visto["monto"]) == Decimal("33.34")
    assert dec(visto["monto_total_compartido"]) == Decimal("100.00")
    assert await _gastos_del_mes(usuario_a, p2r["id"]) == Decimal("33.33")
    assert await _gastos_del_mes(usuario_a, g5s["id"]) == Decimal("33.33")


async def test_gasto_compartido_cuenta_una_sola_vez_en_el_total_del_dashboard(
    usuario_a, buses
):
    k1r, p2r, _ = buses
    gasto = await crear_gasto(
        usuario_a, fecha="2026-03-10", descripcion="Taller", monto="100", categoria="mantenimiento"
    )
    await _repartir(usuario_a, gasto["id"], [(k1r["id"], "60"), (p2r["id"], "40")])

    resumen = await dashboard(usuario_a, "2026-03-01", "2026-03-31")
    solo_p2r = await dashboard(usuario_a, "2026-03-01", "2026-03-31", bus_ids=str(p2r["id"]))

    por_bus = {b["alias"]: dec(b["total_gastos"]) for b in resumen["buses"]}
    assert por_bus == {"k1r": Decimal("60"), "p2r": Decimal("40"), "g5s": Decimal("0")}
    assert dec(resumen["totals"]["total_gastos"]) == Decimal("100")
    assert dec(resumen["totals"]["gastos_generales"]) == 0
    assert [(c["categoria"], dec(c["total"])) for c in resumen["expenses_by_category"]] == [
        ("mantenimiento", Decimal("100"))
    ]
    assert dec(solo_p2r["totals"]["total_gastos"]) == Decimal("40")
    assert [(c["categoria"], dec(c["total"])) for c in solo_p2r["expenses_by_category"]] == [
        ("mantenimiento", Decimal("40"))
    ]
    filtrados = (await usuario_a.get("/api/expenses", params={"bus_ids": str(p2r["id"])})).json()
    assert [g["id"] for g in filtrados] == [gasto["id"]]


@pytest.mark.parametrize(
    ("partes", "detalle"),
    [
        ([("k1r", "60"), ("p2r", "30")], "no coincide"),  # suma 90 != 100
        ([("k1r", "50"), ("k1r", "50")], "repetido"),
    ],
)
async def test_reparto_que_no_cuadra_o_repite_bus_se_rechaza(usuario_a, buses, partes, detalle):
    ids = {b["alias"]: b["id"] for b in buses}
    gasto = await crear_gasto(
        usuario_a, bus_id=ids["k1r"], fecha="2026-03-10", descripcion="x", monto="100"
    )

    resp = await _compartir(usuario_a, gasto["id"], [(ids[a], p) for a, p in partes])

    assert resp.status_code == 422
    assert detalle in resp.json()["detail"]
    intacto = (await usuario_a.get(f"/api/expenses/{gasto['id']}")).json()
    assert intacto["scope"] == "un_bus"
    assert intacto["bus_id"] == ids["k1r"]
    assert intacto["buses"] == []


async def test_reparto_con_parte_cero_responde_422(usuario_a, buses):
    gasto = await crear_gasto(
        usuario_a, bus_id=buses[0]["id"], fecha="2026-03-10", descripcion="x", monto="100"
    )

    resp = await _compartir(
        usuario_a, gasto["id"], [(buses[0]["id"], "100"), (buses[1]["id"], "0")]
    )

    assert resp.status_code == 422


async def test_pasar_a_compartido_sin_reparto_responde_422(usuario_a, buses):
    gasto = await crear_gasto(
        usuario_a, bus_id=buses[0]["id"], fecha="2026-03-10", descripcion="x", monto="100"
    )

    resp = await usuario_a.patch(f"/api/expenses/{gasto['id']}", json={"scope": "varios_buses"})

    assert resp.status_code == 422


async def test_cambiar_el_monto_de_un_compartido_sin_repartir_de_nuevo_se_rechaza(
    usuario_a, buses
):
    gasto = await crear_gasto(usuario_a, fecha="2026-03-10", descripcion="x", monto="100")
    await _repartir(usuario_a, gasto["id"], [(buses[0]["id"], "50"), (buses[1]["id"], "50")])

    resp = await usuario_a.patch(f"/api/expenses/{gasto['id']}", json={"monto": "120"})

    assert resp.status_code == 422
    assert dec((await usuario_a.get(f"/api/expenses/{gasto['id']}")).json()["monto"]) == Decimal(
        "100"
    )


async def test_compartido_vuelve_a_un_bus_y_libera_a_los_demas(usuario_a, buses):
    k1r, p2r, _ = buses
    gasto = await crear_gasto(usuario_a, fecha="2026-03-10", descripcion="x", monto="100")
    await _repartir(usuario_a, gasto["id"], [(k1r["id"], "50"), (p2r["id"], "50")])

    sin_bus = await usuario_a.patch(f"/api/expenses/{gasto['id']}", json={"scope": "un_bus"})
    con_bus = await usuario_a.patch(
        f"/api/expenses/{gasto['id']}", json={"scope": "un_bus", "bus_id": p2r["id"]}
    )

    assert sin_bus.status_code == 422  # un gasto de un bus necesita el bus
    assert con_bus.status_code == 200
    assert con_bus.json()["bus_id"] == p2r["id"]
    assert con_bus.json()["buses"] == []
    assert await _gastos_del_mes(usuario_a, k1r["id"]) == 0
    assert await _gastos_del_mes(usuario_a, p2r["id"]) == Decimal("100")


# ─────────────────────── Reparto equitativo (confirmación de voz) ───────────────────────


async def test_voz_todos_los_buses_sin_partes_reparte_equitativo_en_centavos(
    usuario_a, buses, db
):
    resp = await usuario_a.post(
        "/api/voice/confirm",
        json={
            "tool_name": "register_expense",
            "args": {
                "scope": "todos_los_buses",
                "fecha": "2026-03-10",
                "descripcion": "Seguro de la flota",
                "monto": 100,
                "categoria": "soat_seguro",
            },
        },
    )

    assert resp.status_code == 200
    resultado = resp.json()["result"]
    partes = [(p["bus_id"], dec(p["monto_parte"])) for p in resultado["buses"]]
    assert partes == [
        (buses[0]["id"], Decimal("33.34")),
        (buses[1]["id"], Decimal("33.33")),
        (buses[2]["id"], Decimal("33.33")),
    ]
    guardadas = (
        await db.execute(select(func.sum(ExpenseBus.monto_parte)))
    ).scalar_one()
    assert dec(guardadas) == Decimal("100")
    assert await _gastos_del_mes(usuario_a, buses[0]["id"]) == Decimal("33.34")
    listado = (await usuario_a.get("/api/expenses")).json()
    assert listado[0]["scope"] == "todos_los_buses"
    assert listado[0]["created_by"] == "chat"


async def test_voz_varios_buses_por_alias_sin_partes_reparte_entre_los_listados(
    usuario_a, buses
):
    resp = await usuario_a.post(
        "/api/voice/confirm",
        json={
            "tool_name": "register_expense",
            "args": {
                "scope": "varios_buses",
                "fecha": "2026-03-10",
                "descripcion": "Lavado",
                "monto": "100.01",
                "bus_shares": [{"bus_alias": "p2r"}, {"bus_alias": "G5S"}],
            },
        },
    )

    assert resp.status_code == 200
    partes = [(p["bus_id"], dec(p["monto_parte"])) for p in resp.json()["result"]["buses"]]
    assert partes == [(buses[1]["id"], Decimal("50.01")), (buses[2]["id"], Decimal("50.00"))]
    assert await _gastos_del_mes(usuario_a, buses[0]["id"]) == 0


@pytest.mark.parametrize(
    ("args_extra", "detalle"),
    [
        ({"monto": 0, "bus_id": "ID"}, "mayor a 0"),
        (
            {
                "scope": "varios_buses",
                "bus_shares": [{"bus_alias": "k1r", "monto_parte": 60}, {"bus_alias": "p2r"}],
            },
            "No los mezcles",
        ),
    ],
)
async def test_voz_rechaza_monto_cero_y_reparto_mezclado(usuario_a, buses, args_extra, detalle):
    args = {"fecha": "2026-03-10", "descripcion": "x", "monto": 100, **args_extra}
    if args.get("bus_id") == "ID":
        args["bus_id"] = buses[0]["id"]

    resp = await usuario_a.post(
        "/api/voice/confirm", json={"tool_name": "register_expense", "args": args}
    )

    assert resp.status_code == 422
    assert detalle in resp.json()["detail"]
    assert (await usuario_a.get("/api/expenses")).json() == []


# ─────────────────────────────── Edición y borrado ───────────────────────────────


async def test_editar_gasto_actualiza_calendario_y_puede_moverlo_de_bus(usuario_a, buses):
    k1r, p2r, _ = buses
    gasto = await crear_gasto(
        usuario_a,
        bus_id=k1r["id"],
        fecha="2026-03-03",
        descripcion="Petróleo",
        monto="100",
        categoria="combustible",
    )

    editado = await usuario_a.patch(
        f"/api/expenses/{gasto['id']}",
        json={"monto": "120.40", "descripcion": "Petróleo Primax", "categoria": "otro"},
    )
    movido = await usuario_a.patch(f"/api/expenses/{gasto['id']}", json={"bus_id": p2r["id"]})

    assert editado.status_code == 200
    assert editado.json()["descripcion"] == "Petróleo Primax"
    assert editado.json()["categoria"] == "otro"
    assert movido.status_code == 200
    assert movido.json()["scope"] == "un_bus"
    assert await _gastos_del_mes(usuario_a, k1r["id"]) == 0
    assert await _gastos_del_mes(usuario_a, p2r["id"]) == Decimal("120.40")


async def test_pasar_gasto_a_extracurricular_lo_saca_del_bus(usuario_a, buses):
    gasto = await crear_gasto(
        usuario_a, bus_id=buses[0]["id"], fecha="2026-03-03", descripcion="x", monto="80"
    )

    resp = await usuario_a.patch(
        f"/api/expenses/{gasto['id']}", json={"scope": "extracurricular"}
    )

    assert resp.status_code == 200
    assert resp.json()["bus_id"] is None
    assert await _gastos_del_mes(usuario_a, buses[0]["id"]) == 0
    resumen = await dashboard(usuario_a, "2026-03-01", "2026-03-31")
    assert dec(resumen["totals"]["gastos_generales"]) == Decimal("80")


@pytest.mark.parametrize("monto", ["0", "-1"])
async def test_editar_gasto_con_monto_no_positivo_responde_422(usuario_a, buses, monto):
    gasto = await crear_gasto(
        usuario_a, bus_id=buses[0]["id"], fecha="2026-03-03", descripcion="x", monto="80"
    )

    resp = await usuario_a.patch(f"/api/expenses/{gasto['id']}", json={"monto": monto})

    assert resp.status_code == 422
    assert await _gastos_del_mes(usuario_a, buses[0]["id"]) == Decimal("80")


async def test_borrar_gasto_compartido_elimina_sus_partes_y_sale_de_los_totales(
    usuario_a, buses, db
):
    gasto = await crear_gasto(usuario_a, fecha="2026-03-10", descripcion="x", monto="100")
    await _repartir(usuario_a, gasto["id"], [(buses[0]["id"], "50"), (buses[1]["id"], "50")])

    partes_antes = (await db.execute(select(func.count()).select_from(ExpenseBus))).scalar_one()

    resp = await usuario_a.delete(f"/api/expenses/{gasto['id']}")

    assert partes_antes == 2
    assert resp.status_code == 204
    assert (await usuario_a.get(f"/api/expenses/{gasto['id']}")).status_code == 404
    assert (await db.execute(select(func.count()).select_from(ExpenseBus))).scalar_one() == 0
    assert await _gastos_del_mes(usuario_a, buses[0]["id"]) == 0
    resumen = await dashboard(usuario_a, "2026-03-01", "2026-03-31")
    assert dec(resumen["totals"]["total_gastos"]) == 0


async def test_listado_de_gastos_filtra_por_alcance_categoria_fechas_monto_y_texto(
    usuario_a, buses
):
    k1r = buses[0]
    aceite = await crear_gasto(
        usuario_a,
        bus_id=k1r["id"],
        fecha="2026-03-02",
        descripcion="Cambio de Aceite",
        monto="90",
        categoria="mantenimiento",
    )
    petroleo = await crear_gasto(
        usuario_a,
        bus_id=k1r["id"],
        fecha="2026-03-05",
        descripcion="Petroleo",
        monto="200",
        categoria="combustible",
    )
    contador = await crear_gasto(
        usuario_a, fecha="2026-03-08", descripcion="Contador", monto="300", categoria="sueldo"
    )

    async def ids(**params) -> list[int]:  # noqa: ANN003
        resp = await usuario_a.get("/api/expenses", params=params)
        assert resp.status_code == 200
        return [g["id"] for g in resp.json()]

    assert await ids() == [contador["id"], petroleo["id"], aceite["id"]]  # fecha desc
    assert await ids(scope="extracurricular") == [contador["id"]]
    assert await ids(categorias="combustible,mantenimiento") == [petroleo["id"], aceite["id"]]
    assert await ids(desde="2026-03-03", hasta="2026-03-06") == [petroleo["id"]]
    assert await ids(monto_min="100", monto_max="250") == [petroleo["id"]]
    assert await ids(q="aceite") == [aceite["id"]]
    assert await ids(con_factura="true") == []
    invalida = await usuario_a.get("/api/expenses", params={"categorias": "combustible,nafta"})
    assert invalida.status_code == 422


# ─────────────────────────────── Ingresos extra ───────────────────────────────


async def test_ingreso_extra_suma_a_la_ganancia_bruta_del_bus(usuario_a, buses):
    k1r, p2r, _ = buses

    ingreso = await crear_ingreso(
        usuario_a, bus_id=k1r["id"], fecha="2026-03-04", descripcion="Viaje a Huaral", monto="80.50"
    )

    assert ingreso["created_by"] == "manual"
    marzo = await calendario(usuario_a, k1r["id"], 2026, 3)
    assert dec(marzo["totals"]["extra_incomes_total"]) == Decimal("80.50")
    assert dec(marzo["totals"]["ganancia_bruta_total"]) == Decimal("80.50")
    assert dec(marzo["totals"]["ganancia_liquida"]) == Decimal("80.50")
    otro = await calendario(usuario_a, p2r["id"], 2026, 3)
    assert dec(otro["totals"]["extra_incomes_total"]) == 0


@pytest.mark.parametrize(
    "cambio",
    [
        {"monto": "0"},
        {"monto": "-20"},
        {"descripcion": ""},
        {"bus_id": None},
    ],
)
async def test_ingreso_extra_con_datos_invalidos_responde_422(usuario_a, buses, cambio):
    base = {"bus_id": buses[0]["id"], "fecha": "2026-03-04", "descripcion": "Viaje", "monto": "50"}

    resp = await usuario_a.post("/api/extra-incomes", json={**base, **cambio})

    assert resp.status_code == 422
    assert (await usuario_a.get("/api/extra-incomes")).json() == []


async def test_ingreso_extra_de_bus_inexistente_responde_404(usuario_a):
    resp = await usuario_a.post(
        "/api/extra-incomes",
        json={"bus_id": 999, "fecha": "2026-03-04", "descripcion": "Viaje", "monto": "50"},
    )

    assert resp.status_code == 404


async def test_editar_y_borrar_ingreso_extra(usuario_a, buses):
    k1r, p2r, _ = buses
    ingreso = await crear_ingreso(
        usuario_a, bus_id=k1r["id"], fecha="2026-03-04", descripcion="Viaje", monto="50"
    )

    sin_bus = await usuario_a.patch(f"/api/extra-incomes/{ingreso['id']}", json={"bus_id": None})
    editado = await usuario_a.patch(
        f"/api/extra-incomes/{ingreso['id']}", json={"monto": "65", "bus_id": p2r["id"]}
    )

    assert sin_bus.status_code == 400
    assert editado.status_code == 200
    assert dec(editado.json()["monto"]) == Decimal("65")
    marzo_p2r = await calendario(usuario_a, p2r["id"], 2026, 3)
    assert dec(marzo_p2r["totals"]["extra_incomes_total"]) == Decimal("65")
    marzo_k1r = await calendario(usuario_a, k1r["id"], 2026, 3)
    assert dec(marzo_k1r["totals"]["extra_incomes_total"]) == 0

    borrado = await usuario_a.delete(f"/api/extra-incomes/{ingreso['id']}")

    assert borrado.status_code == 204
    assert (await usuario_a.get(f"/api/extra-incomes/{ingreso['id']}")).status_code == 404
    marzo_p2r = await calendario(usuario_a, p2r["id"], 2026, 3)
    assert dec(marzo_p2r["totals"]["extra_incomes_total"]) == 0


async def test_listado_de_ingresos_filtra_por_bus_y_fechas(usuario_a, buses):
    k1r, p2r, _ = buses
    async def ingreso(bus_id: int, fecha: str) -> dict:
        return await crear_ingreso(
            usuario_a, bus_id=bus_id, fecha=fecha, descripcion="Viaje", monto="10"
        )

    a = await ingreso(k1r["id"], "2026-03-02")
    b = await ingreso(p2r["id"], "2026-03-05")
    c = await ingreso(k1r["id"], "2026-03-09")

    async def ids(**params) -> list[int]:  # noqa: ANN003
        return [i["id"] for i in (await usuario_a.get("/api/extra-incomes", params=params)).json()]

    assert await ids() == [c["id"], b["id"], a["id"]]
    assert await ids(bus_id=k1r["id"]) == [c["id"], a["id"]]
    assert await ids(desde="2026-03-03", hasta="2026-03-08") == [b["id"]]


# ─────────────────────────────── Dashboard completo ───────────────────────────────


async def test_dashboard_combina_tarifas_extras_y_todos_los_tipos_de_gasto(usuario_a, buses):
    k1r, p2r, g5s = buses
    t_k1r = await crear_tarifa(usuario_a, k1r["id"], "500", "2026-03-01")
    t_p2r = await crear_tarifa(usuario_a, p2r["id"], "425", "2026-03-01")
    await marcar_dia(usuario_a, k1r["id"], "2026-03-02", True, t_k1r["id"])
    await marcar_dia(usuario_a, k1r["id"], "2026-03-03", True, t_k1r["id"])
    await marcar_dia(usuario_a, p2r["id"], "2026-03-02", True, t_p2r["id"])
    await marcar_dia(usuario_a, p2r["id"], "2026-03-03", False, t_p2r["id"])
    for bus_id, monto in ((k1r["id"], "80"), (p2r["id"], "50")):
        await crear_ingreso(
            usuario_a, bus_id=bus_id, fecha="2026-03-04", descripcion="Viaje", monto=monto
        )
    await crear_gasto(
        usuario_a, bus_id=k1r["id"], fecha="2026-03-03", descripcion="p", monto="150",
        categoria="combustible",
    )
    await crear_gasto(
        usuario_a, bus_id=p2r["id"], fecha="2026-03-03", descripcion="p", monto="30",
        categoria="peaje",
    )
    compartido = await crear_gasto(
        usuario_a, fecha="2026-03-05", descripcion="Taller", monto="100",
        categoria="mantenimiento",
    )
    await _repartir(usuario_a, compartido["id"], [(k1r["id"], "60"), (p2r["id"], "40")])
    await crear_gasto(usuario_a, fecha="2026-03-06", descripcion="Contador", monto="25")
    # Fuera del rango consultado: no debe contar.
    await crear_gasto(
        usuario_a, bus_id=k1r["id"], fecha="2026-03-20", descripcion="p", monto="999"
    )

    resumen = await dashboard(usuario_a, "2026-03-01", "2026-03-15")

    filas = {b["alias"]: b for b in resumen["buses"]}
    assert dec(filas["k1r"]["ganancia_bruta"]) == Decimal("1080")
    assert dec(filas["k1r"]["total_gastos"]) == Decimal("210")
    assert dec(filas["k1r"]["ganancia_liquida"]) == Decimal("870")
    assert (filas["k1r"]["dias_trabajados"], filas["k1r"]["dias_sin_registro"]) == (2, 13)
    assert dec(filas["p2r"]["ganancia_bruta"]) == Decimal("475")
    assert dec(filas["p2r"]["total_gastos"]) == Decimal("70")
    assert (filas["p2r"]["dias_trabajados"], filas["p2r"]["dias_no_trabajados"]) == (1, 1)
    assert dec(filas["g5s"]["ganancia_bruta"]) == 0
    totales = resumen["totals"]
    assert dec(totales["ganancia_bruta"]) == Decimal("1555")
    assert dec(totales["gastos_por_bus"]) == Decimal("280")
    assert dec(totales["gastos_generales"]) == Decimal("25")
    assert dec(totales["total_gastos"]) == Decimal("305")
    assert dec(totales["ganancia_liquida"]) == Decimal("1250")
    assert (totales["dias_trabajados"], totales["dias_no_trabajados"]) == (3, 1)
    assert totales["dias_sin_registro"] == 15 * 3 - 4
    assert [(c["categoria"], dec(c["total"])) for c in resumen["expenses_by_category"]] == [
        ("combustible", Decimal("150")),
        ("mantenimiento", Decimal("100")),
        ("peaje", Decimal("30")),
        ("otro", Decimal("25")),
    ]
    ranking = resumen["ranking"]
    assert ranking["most_worked_bus_id"] == k1r["id"]
    assert ranking["least_worked_bus_id"] == g5s["id"]
    assert ranking["most_profitable_bus_id"] == k1r["id"]
    assert ranking["least_profitable_bus_id"] == g5s["id"]


async def test_dashboard_filtrado_por_bus_no_suma_los_gastos_generales(usuario_a, buses):
    """Con filtro de buses, los extracurriculares (sin bus) no se atribuyen a
    ningún bus: `gastos_generales` vale 0 y no entran al desglose."""
    k1r, p2r, _ = buses
    await crear_gasto(
        usuario_a, bus_id=k1r["id"], fecha="2026-03-03", descripcion="Petróleo", monto="150",
        categoria="combustible",
    )
    await crear_gasto(
        usuario_a, bus_id=p2r["id"], fecha="2026-03-03", descripcion="Peaje", monto="30",
        categoria="peaje",
    )
    await crear_gasto(
        usuario_a, fecha="2026-03-06", descripcion="Contador", monto="200", categoria="sueldo"
    )

    todos = await dashboard(usuario_a, "2026-03-01", "2026-03-31")
    solo_k1r = await dashboard(usuario_a, "2026-03-01", "2026-03-31", bus_ids=str(k1r["id"]))

    assert dec(todos["totals"]["gastos_generales"]) == Decimal("200")
    assert dec(todos["totals"]["total_gastos"]) == Decimal("380")
    assert [b["alias"] for b in solo_k1r["buses"]] == ["k1r"]
    assert dec(solo_k1r["totals"]["gastos_generales"]) == 0
    assert dec(solo_k1r["totals"]["gastos_por_bus"]) == Decimal("150")
    assert dec(solo_k1r["totals"]["total_gastos"]) == Decimal("150")
    assert [(c["categoria"], dec(c["total"])) for c in solo_k1r["expenses_by_category"]] == [
        ("combustible", Decimal("150"))
    ]


async def test_dashboard_con_rango_invertido_responde_422(usuario_a):
    resp = await usuario_a.get(
        "/api/dashboard", params={"desde": "2026-03-31", "hasta": "2026-03-01"}
    )

    assert resp.status_code == 422


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: ExpenseUpdate y ExtraIncomeUpdate aceptan null explícito en campos NOT NULL "
        "(monto, fecha, descripcion, categoria). El null llega a la BD y el PATCH responde "
        "500 (IntegrityError sin capturar) en vez de 422."
    ),
)
@pytest.mark.parametrize(
    ("recurso", "cambio"),
    [
        ("gasto", {"monto": None}),
        ("gasto", {"fecha": None}),
        ("gasto", {"descripcion": None}),
        ("gasto", {"categoria": None}),
        ("ingreso", {"monto": None}),
        ("ingreso", {"fecha": None}),
        ("ingreso", {"descripcion": None}),
    ],
)
async def test_patch_con_null_en_campo_obligatorio_responde_422(
    usuario_a, buses, sesion_tolerante, recurso, cambio
):
    datos = {"bus_id": buses[0]["id"], "fecha": "2026-03-02", "descripcion": "x", "monto": "10"}
    gasto = await crear_gasto(usuario_a, **datos)
    ingreso = await crear_ingreso(usuario_a, **datos)
    rutas = {
        "gasto": f"/api/expenses/{gasto['id']}",
        "ingreso": f"/api/extra-incomes/{ingreso['id']}",
    }

    resp = await sesion_tolerante(usuario_a).patch(rutas[recurso], json=cambio)

    assert resp.status_code == 422
