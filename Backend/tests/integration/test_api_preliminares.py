"""Pruebas de integración de las preliminares de factura (`/api/preliminares`).

Flujo real por la API contra la base de pruebas, con datos ficticios:

- datos del emisor: lo que falta, guardar (parte va al perfil del negocio y
  parte a `facturacion_emisor`) y CSRF;
- clientes de facturación: alta, RUC único por usuario, edición, borrado;
- cálculo sin guardar, generación con correlativo por usuario, historial,
  detalle y re-descarga del PDF (por `pdf_url` y por `download_url`);
- generación desde el calendario: viajes principales (tarifa aplicada de cada
  día trabajado, igual que el calendario) y viajes internos (ingresos extra),
  por fechas o por semanas ISO, con buses elegidos;
- errores claros cuando faltan datos (emisor, cuenta de detracciones, días
  trabajados) sin consumir números;
- aislamiento entre usuarios;
- la herramienta de Sia `generar_preliminar_factura` (resultado con
  `downloads` como los demás documentos de Sia) y la re-descarga desde el
  historial del chat cuando el archivo temporal ya expiró;
- casos que antes daban montos equivocados o errores 500: semanas que no son
  seguidas o cruzan el año, el domingo final trabajado, ingresos extra que
  no son del cliente o vienen de una factura, condiciones escritas en
  `cliente` que la vista previa ignoraba, plazos de internos, montos
  enormes, contenido que no entra en la hoja, parámetros desconocidos de
  Sia y choques de correlativo que no deben borrar el chat en curso;
- reglas del formato "preliminar del portal SUNAT": `formato` en la API, en
  Sia y en el historial; rango por días trabajados (feriado al inicio,
  semana corta, domingo final, internos con el mismo rango); semanas junto
  con fechas fijadas a mano; placas en el orden de la flota; vencimiento el
  mismo día del mes siguiente (clientes con `dias_credito` NULL), `+N` días
  y `fecha_vencimiento` a mano; monto escrito a mano con `monto_calendario`.

Los dos ejemplos reales se reproducen con montos equivalentes: 3 buses x 12
días x S/ 455 = S/ 16,380.00 (total 19,328.40, detracción 1,932.84, neto
17,395.56) y S/ 660.00 de viajes internos (total 778.80, detracción 77.88,
neto 700.92).

Las pruebas que miran el texto del PDF lo hacen sin depender del formato
(el correlativo se busca en los metadatos), salvo las que piden
`formato="factura_sunat"` a propósito.
"""
from __future__ import annotations

import re
import threading
from datetime import date, timedelta

import pymupdf
import pytest
from ayudas_api_integracion import (
    calendario,
    crear_bus,
    crear_ingreso,
    crear_tarifa,
    dec,
    marcar_dia,
)
from sqlalchemy import func, select

from bovapp.models import Conversation, Message, MessageRole, PreliminarFactura
from bovapp.services import generated_docs, prompts
from bovapp.services import preliminares_bovapp as svc
from bovapp.services.tool_executor import execute_tool

HOY = date(2026, 9, 12)

EMISOR = {
    "razon_social": "TRANSPORTES EJEMPLO E.I.R.L.",
    "ruc": "20999999991",
    "direccion": "AV. LOS PINOS 123",
    "urbanizacion": "SECTOR CENTRAL",
    "distrito": "TRUJILLO",
    "provincia": "TRUJILLO",
    "departamento": "LA LIBERTAD",
    "cuenta_detracciones": "00000000000",
}
CLIENTE = {
    "ruc": "20888888882",
    "razon_social": "AGRICOLA DE PRUEBA S.A.C.",
    "direccion": "CAR. PANAMERICANA NORTE KM. 500 LA LIBERTAD TRUJILLO LAREDO",
}


@pytest.fixture(autouse=True)
def hoy_congelado(monkeypatch):  # noqa: ANN001
    monkeypatch.setattr("bovapp.services.preliminares_bovapp.today_lima", lambda: HOY)
    monkeypatch.setattr("bovapp.api.tarifas.today_lima", lambda: HOY)


async def _emisor(sesion, **cambios) -> dict:  # noqa: ANN001
    resp = await sesion.put("/api/preliminares/emisor", json={**EMISOR, **cambios})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _cliente(sesion, **cambios) -> dict:  # noqa: ANN001
    resp = await sesion.post("/api/preliminares/clientes", json={**CLIENTE, **cambios})
    assert resp.status_code == 201, resp.text
    return resp.json()


def _items(valor: str = "16380.00") -> list[dict]:
    return [{"descripcion": "SERVICIO DE TRANSPORTE DE PERSONAL", "valor_unitario": valor}]


def _dias_lunes_a_sabado(desde: date, hasta: date) -> list[date]:
    dias, d = [], desde
    while d <= hasta:
        if d.weekday() < 6:
            dias.append(d)
        d += timedelta(days=1)
    return dias


@pytest.fixture
async def flota(usuario_a) -> list[dict]:  # noqa: ANN001
    """Tres buses con tarifa de S/ 455 y las semanas 29 y 30 trabajadas (lun-sáb)."""
    buses = [
        await crear_bus(usuario_a, "ABC-123", "abc"),
        await crear_bus(usuario_a, "DEF-456", "def"),
        await crear_bus(usuario_a, "GHI-789", "ghi"),
    ]
    for bus in buses:
        tarifa = await crear_tarifa(usuario_a, bus["id"], "455.00", "2026-07-01")
        for dia in _dias_lunes_a_sabado(date(2026, 7, 13), date(2026, 7, 25)):
            await marcar_dia(usuario_a, bus["id"], dia.isoformat(), True, tarifa["id"])
    return buses


def _texto_pdf(contenido: bytes) -> str:
    assert contenido.startswith(b"%PDF")
    return "\n".join(p.get_text() for p in pymupdf.open(stream=contenido, filetype="pdf"))


def _titulo_pdf(contenido: bytes) -> str:
    """Título de los metadatos del PDF (lleva el correlativo P-0001 en los dos formatos)."""
    assert contenido.startswith(b"%PDF")
    return pymupdf.open(stream=contenido, filetype="pdf").metadata.get("title") or ""


def _sin_espacios(texto: str) -> str:
    """El texto del PDF sin espacios ni saltos (la descripción se ajusta en líneas)."""
    return "".join(texto.split())


# ───────────────────────────── emisor ─────────────────────────────


async def test_emisor_sin_datos_lista_lo_que_falta(usuario_a):
    resp = await usuario_a.get("/api/preliminares/emisor")
    assert resp.status_code == 200
    assert resp.json()["faltantes"] == ["razon_social", "ruc", "direccion"]


async def test_guardar_emisor_reparte_entre_perfil_y_facturacion(usuario_a):
    datos = await _emisor(usuario_a)
    assert datos["faltantes"] == []
    assert {k: datos[k] for k in EMISOR} == EMISOR
    # La razón social, el RUC, la dirección, la provincia y el distrito (ciudad)
    # quedan en el perfil del negocio ("Mi empresa").
    perfil = (await usuario_a.get("/api/business/profile")).json()
    assert perfil["razon_social"] == EMISOR["razon_social"]
    assert perfil["ruc"] == EMISOR["ruc"]
    assert perfil["ciudad"] == EMISOR["distrito"]
    # Parche parcial: solo cambia lo enviado.
    resp = await usuario_a.put("/api/preliminares/emisor", json={"urbanizacion": None})
    assert resp.status_code == 200
    assert resp.json()["urbanizacion"] is None
    assert resp.json()["departamento"] == "LA LIBERTAD"


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"ruc": "123"},
        {"cuenta_detracciones": "abc"},
        {"campo_inventado": "x"},
        # Un CCI (20 dígitos) en vez de la cuenta de detracciones (11).
        {"cuenta_detracciones": "002-123-000000000001-99"},
    ],
)
async def test_emisor_invalido_responde_422(usuario_a, cuerpo):
    resp = await usuario_a.put("/api/preliminares/emisor", json=cuerpo)
    assert resp.status_code == 422


async def test_mutaciones_sin_csrf_se_rechazan(usuario_a):
    assert (await usuario_a.put("/api/preliminares/emisor", json=EMISOR, csrf=False)
            ).status_code == 403
    assert (await usuario_a.post("/api/preliminares/clientes", json=CLIENTE, csrf=False)
            ).status_code == 403
    assert (await usuario_a.post("/api/preliminares", json={}, csrf=False)).status_code == 403


async def test_sin_sesion_responde_401(cliente_anonimo):
    assert (await cliente_anonimo.get("/api/preliminares")).status_code == 401
    assert (await cliente_anonimo.get("/api/preliminares/emisor")).status_code == 401


# ───────────────────────────── clientes ─────────────────────────────


async def test_crud_de_clientes(usuario_a):
    cliente = await _cliente(usuario_a)
    # Por defecto: vence el mismo día del mes siguiente (NULL) y detracción automática.
    assert cliente["dias_credito"] is None and cliente["detraccion"] == "auto"

    duplicado = await usuario_a.post("/api/preliminares/clientes", json=CLIENTE)
    assert duplicado.status_code == 409

    otro = await _cliente(usuario_a, ruc="20777777773", razon_social="OTRA EMPRESA S.A.")
    lista = (await usuario_a.get("/api/preliminares/clientes")).json()
    assert [c["razon_social"] for c in lista] == ["AGRICOLA DE PRUEBA S.A.C.", "OTRA EMPRESA S.A."]

    resp = await usuario_a.patch(
        f"/api/preliminares/clientes/{cliente['id']}", json={"dias_credito": 14}
    )
    assert resp.status_code == 200 and resp.json()["dias_credito"] == 14
    choque = await usuario_a.patch(
        f"/api/preliminares/clientes/{otro['id']}", json={"ruc": CLIENTE["ruc"]}
    )
    assert choque.status_code == 409
    vacio = await usuario_a.patch(
        f"/api/preliminares/clientes/{otro['id']}", json={"razon_social": None}
    )
    assert vacio.status_code == 422

    assert (await usuario_a.delete(f"/api/preliminares/clientes/{otro['id']}")).status_code == 204
    assert (await usuario_a.get(f"/api/preliminares/clientes/{otro['id']}")).status_code == 404


@pytest.mark.parametrize(
    "cambio",
    [
        {"ruc": "2088888888"}, {"razon_social": ""}, {"dias_credito": -1},
        {"dias_credito": 0}, {"dias_credito_internos": 0}, {"detraccion": "x"},
    ],
)
async def test_cliente_invalido_responde_422(usuario_a, cambio):
    resp = await usuario_a.post("/api/preliminares/clientes", json={**CLIENTE, **cambio})
    assert resp.status_code == 422


# ───────────────────────────── calcular y generar ─────────────────────────────


async def test_calcular_no_guarda_ni_consume_numero(usuario_a):
    await _emisor(usuario_a)
    resp = await usuario_a.post(
        "/api/preliminares/calcular", json={"cliente": CLIENTE, "items": _items()}
    )
    assert resp.status_code == 200, resp.text
    cuerpo = resp.json()
    calc = cuerpo["calculo"]
    assert dec(calc["importe_total"]) == dec("19328.40")
    assert dec(calc["igv"]) == dec("2948.40")
    assert dec(calc["detraccion"]["monto"]) == dec("1932.84")
    assert dec(calc["monto_neto_pendiente"]) == dec("17395.56")
    assert calc["total_en_letras"] == "DIECINUEVE MIL TRESCIENTOS VEINTIOCHO Y 40/100 SOLES"
    assert calc["numero_texto"] == "P-S/N"
    assert cuerpo["faltantes"] == []
    assert cuerpo["entrada"]["emisor"]["ruc"] == EMISOR["ruc"]
    assert cuerpo["entrada"]["fecha_emision"] == HOY.isoformat()
    assert (await usuario_a.get("/api/preliminares")).json() == []
    # Calcular no guarda el cliente.
    assert (await usuario_a.get("/api/preliminares/clientes")).json() == []


async def test_generar_numera_por_usuario_y_permite_re_descargar(usuario_a):
    await _emisor(usuario_a)
    resp = await usuario_a.post(
        "/api/preliminares", json={"cliente": CLIENTE, "items": _items(), "dias_credito": 30}
    )
    assert resp.status_code == 201, resp.text
    primera = resp.json()
    assert primera["numero"] == 1 and primera["numero_texto"] == "P-0001"
    assert primera["origen"] == "manual"
    assert dec(primera["importe_total"]) == dec("19328.40")
    assert dec(primera["neto_pendiente"]) == dec("17395.56")
    assert primera["calculo"]["cuotas"][0]["fecha_vencimiento"] == "2026-10-12"
    assert primera["filename"].startswith("preliminar_P-0001_")
    # El cliente nuevo quedó guardado y vinculado.
    clientes = (await usuario_a.get("/api/preliminares/clientes")).json()
    assert [c["ruc"] for c in clientes] == [CLIENTE["ruc"]]
    assert primera["cliente_id"] == clientes[0]["id"]

    segunda = (await usuario_a.post(
        "/api/preliminares", json={"cliente_id": clientes[0]["id"], "items": _items("660")}
    )).json()
    assert segunda["numero"] == 2
    assert dec(segunda["importe_total"]) == dec("778.80")

    lista = (await usuario_a.get("/api/preliminares")).json()
    assert [p["numero_texto"] for p in lista] == ["P-0002", "P-0001"]

    detalle = (await usuario_a.get(f"/api/preliminares/{primera['id']}")).json()
    assert detalle["entrada"]["numero_preliminar"] == 1
    assert detalle["calculo"]["total_en_letras"].startswith("DIECINUEVE MIL")

    pdf = await usuario_a.get(primera["pdf_url"])
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert "attachment" in pdf.headers["content-disposition"]
    texto = _texto_pdf(pdf.content)
    assert "PRELIMINAR DE FACTURA" in texto and "19,328.40" in texto
    assert "P-0001" in _titulo_pdf(pdf.content)
    assert primera["formato"] == "preliminar_sunat"

    en_linea = await usuario_a.get(primera["pdf_url"], params={"inline": "true"})
    assert en_linea.headers["content-disposition"].startswith("inline")

    temporal = await usuario_a.get(primera["download_url"])
    assert temporal.status_code == 200
    assert "P-0001" in _titulo_pdf(temporal.content)


async def test_generar_sin_datos_del_emisor_responde_422(usuario_a):
    resp = await usuario_a.post("/api/preliminares", json={"cliente": CLIENTE, "items": _items()})
    assert resp.status_code == 422
    assert "Faltan datos del emisor" in resp.json()["detail"]


async def test_sin_cuenta_de_detracciones_solo_bloquea_si_la_detraccion_aplica(usuario_a):
    await _emisor(usuario_a, cuenta_detracciones=None)
    grande = await usuario_a.post(
        "/api/preliminares", json={"cliente": CLIENTE, "items": _items()}
    )
    assert grande.status_code == 422
    assert "cuenta de detracciones" in grande.json()["detail"]
    assert (await usuario_a.get("/api/preliminares")).json() == []

    calculo = await usuario_a.post(
        "/api/preliminares/calcular", json={"cliente": CLIENTE, "items": _items()}
    )
    assert calculo.json()["faltantes"] == ["cuenta_detracciones"]

    chica = await usuario_a.post(
        "/api/preliminares", json={"cliente": CLIENTE, "items": _items("500")}
    )
    assert chica.status_code == 201, chica.text
    assert chica.json()["numero"] == 1
    assert chica.json()["detraccion_monto"] is None


async def test_detraccion_contado_y_cuotas_desde_la_solicitud(usuario_a):
    await _emisor(usuario_a)
    cliente = await _cliente(usuario_a, detraccion="no", dias_credito=14)
    sin = (await usuario_a.post(
        "/api/preliminares", json={"cliente_id": cliente["id"], "items": _items()}
    )).json()
    assert sin["detraccion_monto"] is None
    assert sin["calculo"]["cuotas"][0]["fecha_vencimiento"] == "2026-09-26"  # 14 días

    forzada = (await usuario_a.post("/api/preliminares", json={
        "cliente_id": cliente["id"], "items": _items(), "detraccion": {"aplica": "si"},
        "forma_pago": "contado",
    })).json()
    assert dec(forzada["detraccion_monto"]) == dec("1932.84")
    assert forzada["calculo"]["cuotas"] == []

    mal = await usuario_a.post("/api/preliminares", json={
        "cliente_id": cliente["id"], "items": _items(),
        "cuotas": [{"fecha_vencimiento": "2026-10-12", "monto": "1.00"}],
    })
    assert mal.status_code == 422
    assert "no cuadra" in mal.json()["detail"]


@pytest.mark.parametrize(
    "cuerpo",
    [
        {"items": _items()},  # sin cliente
        {"cliente": CLIENTE, "cliente_id": 1, "items": _items()},  # los dos
        {"cliente": CLIENTE, "items": []},
        {"cliente": CLIENTE, "items": _items(), "numero_preliminar": 5},  # lo asigna el sistema
        # Se imprime con 2 decimales: con 12.345 % el monto no saldría del porcentaje impreso.
        {"cliente": CLIENTE, "items": _items(), "detraccion": {"porcentaje": "12.345"}},
    ],
)
async def test_solicitud_invalida_responde_422(usuario_a, cuerpo):
    await _emisor(usuario_a)
    assert (await usuario_a.post("/api/preliminares", json=cuerpo)).status_code == 422


async def test_cuotas_con_tres_decimales_responden_422_sin_usar_numero(usuario_a, db):
    """350.465 + 350.455 se imprimían 350.47 + 350.46 (700.93) con un neto de 700.92."""
    await _emisor(usuario_a)
    cuerpo = {"cliente": CLIENTE, "items": _items("660.00"),
              "cuotas": [{"fecha_vencimiento": "2026-10-12", "monto": "350.465"},
                         {"fecha_vencimiento": "2026-11-12", "monto": "350.455"}]}
    for ruta in ("/api/preliminares/calcular", "/api/preliminares"):
        resp = await usuario_a.post(ruta, json=cuerpo)
        assert resp.status_code == 422, resp.text
    assert await _preliminares(db) == 0
    cuerpo["cuotas"] = [{"fecha_vencimiento": "2026-10-12", "monto": "350.46"},
                        {"fecha_vencimiento": "2026-11-12", "monto": "350.46"}]
    generada = await usuario_a.post("/api/preliminares", json=cuerpo)
    assert generada.status_code == 201, generada.text
    texto = _texto_pdf((await usuario_a.get(generada.json()["pdf_url"])).content)
    assert texto.count("350.46") == 2 and "350.47" not in texto


async def test_preliminar_inexistente_responde_404(usuario_a):
    assert (await usuario_a.get("/api/preliminares/999")).status_code == 404
    assert (await usuario_a.get("/api/preliminares/999/pdf")).status_code == 404


# ───────────────────────────── desde el calendario ─────────────────────────────


async def test_viajes_principales_desde_el_calendario(usuario_a, flota):
    await _emisor(usuario_a)
    cuerpo = {"cliente": CLIENTE, "tipo": "principales", "desde": "2026-07-13",
              "hasta": "2026-07-25", "solo_calculo": True}
    resp = await usuario_a.post("/api/preliminares/desde-calendario", json=cuerpo)
    assert resp.status_code == 200, resp.text
    previa = resp.json()
    assert dec(previa["calendario"]["monto"]) == dec("16380.00")
    assert previa["calendario"]["unidades"] == ["ABC-123", "DEF-456", "GHI-789"]
    assert [d["dias_trabajados"] for d in previa["calendario"]["detalle_por_bus"]] == [12, 12, 12]
    item = previa["entrada"]["items"][0]
    assert item["descripcion"] == (
        "POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LA SEMANA 29 Y 30 "
        "(DESDE EL 13/07/2026 HASTA EL 25/07/2026), EN LAS UNIDADES ABC-123/DEF-456/GHI-789 "
        "CORRESPONDIENTE AL SERVICIO PRINCIPAL POR S/16,380.00"
    )
    assert dec(previa["calculo"]["importe_total"]) == dec("19328.40")
    assert (await usuario_a.get("/api/preliminares")).json() == []

    # El mismo monto que el calendario (misma regla de la tarifa del día).
    total_calendario = sum(
        [dec((await calendario(usuario_a, b["id"], 2026, 7))["totals"]["ganancia_bruta_tarifa"])
         for b in flota],
        dec("0"),
    )
    assert total_calendario == dec("16380.00")

    # Por semanas ISO da el mismo rango; y ahora sí se genera.
    resp = await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "semanas": [29, 30], "anio": 2026,
    })
    assert resp.status_code == 201, resp.text
    generada = resp.json()
    assert generada["numero_texto"] == "P-0001" and generada["origen"] == "calendario"
    assert generada["calendario"]["desde"] == "2026-07-13"
    assert generada["calendario"]["hasta"] == "2026-07-25"
    assert dec(generada["detraccion_monto"]) == dec("1932.84")
    assert dec(generada["neto_pendiente"]) == dec("17395.56")
    texto = _texto_pdf((await usuario_a.get(generada["pdf_url"])).content)
    assert "ABC-123/DEF-456/GHI-789" in _sin_espacios(texto)


async def test_el_monto_usa_la_tarifa_guardada_en_cada_dia(usuario_a, flota):
    """Un día con otra tarifa aplicada (p. ej. media jornada) suma esa tarifa."""
    await _emisor(usuario_a)
    bus = flota[0]
    especial = await crear_tarifa(usuario_a, bus["id"], "227.50", "2026-06-01", "2026-06-01")
    registro = await _id_registro(usuario_a, bus["id"], "2026-07-14")
    resp = await usuario_a.patch(
        f"/api/records/{registro}", json={"tarifa_aplicada_id": especial["id"]}
    )
    assert resp.status_code == 200, resp.text
    previa = (await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "desde": "2026-07-13", "hasta": "2026-07-25",
        "bus_ids": [bus["id"]], "solo_calculo": True,
    })).json()
    assert dec(previa["calendario"]["monto"]) == dec("5232.50")  # 11 x 455 + 227.50
    cal = await calendario(usuario_a, bus["id"], 2026, 7)
    assert dec(cal["totals"]["ganancia_bruta_tarifa"]) == dec("5232.50")
    assert previa["calendario"]["unidades"] == ["ABC-123"]
    assert "EN LA UNIDAD ABC-123 CORRESPONDIENTE" in previa["entrada"]["items"][0]["descripcion"]


async def _id_registro(sesion, bus_id: int, fecha: str) -> int:  # noqa: ANN001
    cal = await calendario(sesion, bus_id, int(fecha[:4]), int(fecha[5:7]))
    for d in cal["days"]:
        if d["fecha"] == fecha:
            return d["record_id"]
    raise AssertionError(fecha)


async def test_viajes_internos_desde_el_calendario(usuario_a):
    await _emisor(usuario_a)
    b1 = await crear_bus(usuario_a, "GHI-789", "ghi")
    b2 = await crear_bus(usuario_a, "ABC-123", "abc")
    await crear_bus(usuario_a, "DEF-456", "def")  # sin ingresos: no va en las unidades
    # Los buses trabajaron de lunes a sábado: el rango de internos es el mismo de
    # los días trabajados, no solo el de los días con ingresos (21 al 23).
    for bus in (b1, b2):
        for dia in _dias_lunes_a_sabado(date(2026, 7, 20), date(2026, 7, 25)):
            await marcar_dia(usuario_a, bus["id"], dia.isoformat(), True)
    for bus, fecha, monto in (
        (b1, "2026-07-21", "330"),
        (b2, "2026-07-23", "330"),
        (b2, "2026-07-27", "999"),  # fuera del rango: no cuenta
    ):
        await crear_ingreso(usuario_a, bus_id=bus["id"], fecha=fecha, descripcion="Viaje",
                            monto=monto)
    cliente = await _cliente(usuario_a, dias_credito=14)

    resp = await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente_id": cliente["id"], "tipo": "internos", "semanas": [30], "anio": 2026,
        "fecha_emision": "2026-08-24",
    })
    assert resp.status_code == 201, resp.text
    p = resp.json()
    assert p["calendario"]["unidades"] == ["GHI-789", "ABC-123"]
    assert dec(p["valor_venta"]) == dec("660.00")
    assert dec(p["importe_total"]) == dec("778.80")
    assert dec(p["detraccion_monto"]) == dec("77.88")
    assert dec(p["neto_pendiente"]) == dec("700.92")
    assert p["calculo"]["total_en_letras"] == "SETECIENTOS SETENTA Y OCHO Y 80/100 SOLES"
    assert p["calculo"]["cuotas"][0]["fecha_vencimiento"] == "2026-09-07"
    assert p["descripcion"] == (
        "POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LA SEMANA 30 "
        "(DESDE EL 20/07/2026 HASTA EL 25/07/2026), EN LAS UNIDADES GHI-789/ABC-123 "
        "CORRESPONDIENTE AL SERVICIO DE VIAJES INTERNOS POR S/660.00"
    )


async def test_descripcion_escrita_a_mano(usuario_a, flota):
    await _emisor(usuario_a)
    p = (await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "desde": "2026-07-13", "hasta": "2026-07-25",
        "descripcion": "SERVICIO DE TRANSPORTE JULIO", "solo_calculo": True,
    })).json()
    assert p["entrada"]["items"][0]["descripcion"] == "SERVICIO DE TRANSPORTE JULIO"


async def test_calendario_sin_movimientos_responde_422(usuario_a, flota):
    await _emisor(usuario_a)
    resp = await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "internos", "desde": "2026-07-13", "hasta": "2026-07-25",
    })
    assert resp.status_code == 422
    assert "No hay ingresos extra" in resp.json()["detail"]
    assert (await usuario_a.get("/api/preliminares")).json() == []


@pytest.mark.parametrize(
    ("cuerpo", "codigo"),
    [
        ({"tipo": "principales"}, 422),  # sin rango
        ({"tipo": "principales", "desde": "2026-07-25", "hasta": "2026-07-13"}, 422),
        ({"tipo": "otro", "desde": "2026-07-13", "hasta": "2026-07-25"}, 422),
        ({"tipo": "principales", "semanas": [60]}, 422),
        ({"tipo": "principales", "desde": "2026-07-13", "hasta": "2026-07-25",
          "bus_ids": [99999]}, 404),
    ],
)
async def test_desde_calendario_invalido(usuario_a, flota, cuerpo, codigo):
    await _emisor(usuario_a)
    resp = await usuario_a.post(
        "/api/preliminares/desde-calendario", json={"cliente": CLIENTE, **cuerpo}
    )
    assert resp.status_code == codigo, resp.text


# ───────────────────────────── aislamiento ─────────────────────────────


async def test_aislamiento_entre_usuarios(usuario_a, usuario_b, flota):
    await _emisor(usuario_a)
    cliente = await _cliente(usuario_a)
    p = (await usuario_a.post(
        "/api/preliminares", json={"cliente_id": cliente["id"], "items": _items()}
    )).json()

    assert (await usuario_b.get(f"/api/preliminares/{p['id']}")).status_code == 404
    assert (await usuario_b.get(f"/api/preliminares/{p['id']}/pdf")).status_code == 404
    assert (await usuario_b.get("/api/preliminares")).json() == []
    assert (await usuario_b.get("/api/preliminares/clientes")).json() == []
    assert (await usuario_b.get(f"/api/preliminares/clientes/{cliente['id']}")).status_code == 404
    assert (await usuario_b.patch(f"/api/preliminares/clientes/{cliente['id']}",
                                  json={"dias_credito": 1})).status_code == 404
    assert (await usuario_b.delete(f"/api/preliminares/clientes/{cliente['id']}")
            ).status_code == 404
    # B no ve los datos del emisor de A ni puede usar su cliente ni sus buses.
    assert (await usuario_b.get("/api/preliminares/emisor")).json()["faltantes"] == [
        "razon_social", "ruc", "direccion"
    ]
    await _emisor(usuario_b)
    assert (await usuario_b.post(
        "/api/preliminares", json={"cliente_id": cliente["id"], "items": _items()}
    )).status_code == 404
    assert (await usuario_b.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "desde": "2026-07-13", "hasta": "2026-07-25",
        "bus_ids": [flota[0]["id"]],
    })).status_code == 404
    # El correlativo es por usuario: B empieza en 1 aunque A ya tenga uno.
    propia = (await usuario_b.post(
        "/api/preliminares", json={"cliente": CLIENTE, "items": _items()}
    )).json()
    assert propia["numero"] == 1


async def test_borrar_el_cliente_conserva_el_historial(usuario_a):
    await _emisor(usuario_a)
    cliente = await _cliente(usuario_a)
    p = (await usuario_a.post(
        "/api/preliminares", json={"cliente_id": cliente["id"], "items": _items()}
    )).json()
    assert (await usuario_a.delete(f"/api/preliminares/clientes/{cliente['id']}")
            ).status_code == 204
    detalle = (await usuario_a.get(f"/api/preliminares/{p['id']}")).json()
    assert detalle["cliente_id"] is None
    assert detalle["cliente_razon_social"] == CLIENTE["razon_social"]
    assert (await usuario_a.get(p["pdf_url"])).status_code == 200


# ───────────────────────────── herramienta de Sia ─────────────────────────────


async def test_herramienta_de_sia_genera_la_preliminar(usuario_a, flota, db):
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    r = await execute_tool(
        "generar_preliminar_factura",
        {"cliente": "agricola de prueba", "tipo": "principales", "semanas": [29, 30],
         "anio": 2026, "buses": ["abc", "DEF-456", "ghi"]},
        db, user_id=usuario_a.usuario_id,
    )
    assert r.get("ok") is True, r
    assert r["numero"] == "P-0001"
    assert r["es_preliminar"] is True
    assert r["unidades"] == ["ABC-123", "DEF-456", "GHI-789"]
    assert r["valor_venta"] == 16380.0
    assert r["importe_total"] == 19328.4
    assert r["detraccion"] == {"porcentaje": 10.0, "monto": 1932.84}
    assert r["monto_neto_pendiente"] == 17395.56
    assert r["total_en_letras"] == "DIECINUEVE MIL TRESCIENTOS VEINTIOCHO Y 40/100 SOLES"
    assert r["cuotas"] == [{"numero": 1, "fecha_vencimiento": "2026-10-12", "monto": 17395.56}]
    # Misma forma que generate_business_document: la web y Android muestran "Abrir".
    (descarga,) = r["downloads"]
    assert set(descarga) >= {"format", "download_id", "download_url", "filename", "size_bytes"}
    assert descarga["format"] == "pdf"
    pdf = await usuario_a.get(descarga["download_url"])
    assert pdf.status_code == 200
    assert "P-0001" in _titulo_pdf(pdf.content)
    assert r["formato"] == "preliminar_sunat"

    origen = (await db.execute(select(PreliminarFactura.origen))).scalars().all()
    assert origen == ["sia"]


async def test_herramienta_con_un_solo_cliente_no_necesita_nombrarlo(usuario_a, flota, db):
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    r = await execute_tool(
        "generar_preliminar_factura",
        {"tipo": "principales", "desde": "2026-07-13", "hasta": "2026-07-18"},
        db, user_id=usuario_a.usuario_id,
    )
    assert r.get("ok") is True, r
    assert r["valor_venta"] == 8190.0  # 3 buses x 6 días x 455
    assert "SEMANA 29 (DESDE EL 13/07/2026 HASTA EL 18/07/2026)" in r["descripcion"]


async def test_herramienta_errores_claros(usuario_a, flota, db):
    uid = usuario_a.usuario_id
    args = {"cliente": "agricola", "tipo": "principales", "desde": "2026-07-13",
            "hasta": "2026-07-25"}

    r = await execute_tool("generar_preliminar_factura", args, db, user_id=uid)
    assert "Faltan datos del emisor" in r["error"]
    assert r["faltantes"] == ["razon_social", "ruc", "direccion"]

    await _emisor(usuario_a, cuenta_detracciones=None)
    r = await execute_tool("generar_preliminar_factura", args, db, user_id=uid)
    assert "No encontré un cliente" in r["error"]

    await _cliente(usuario_a)
    r = await execute_tool("generar_preliminar_factura", {**args, "tipo": "mensual"}, db,
                           user_id=uid)
    assert "principales" in r["error"]

    r = await execute_tool("generar_preliminar_factura", {**args, "buses": ["zzz"]}, db,
                           user_id=uid)
    assert "No reconozco los buses zzz" in r["error"] and "abc (ABC-123)" in r["error"]

    r = await execute_tool("generar_preliminar_factura", args, db, user_id=uid)
    assert "cuenta de detracciones" in r["error"]
    assert r["faltantes"] == ["cuenta_detracciones"]
    total = (await db.execute(select(func.count(PreliminarFactura.id)))).scalar_one()
    assert total == 0

    # El usuario dicta la cuenta: se guarda en el emisor y se genera.
    r = await execute_tool(
        "generar_preliminar_factura", {**args, "cuenta_detracciones": "00-000-000001"}, db,
        user_id=uid,
    )
    assert r.get("ok") is True, r
    emisor = (await usuario_a.get("/api/preliminares/emisor")).json()
    assert emisor["cuenta_detracciones"] == "00-000-000001"


async def test_herramienta_crea_un_cliente_nuevo(usuario_a, flota, db):
    await _emisor(usuario_a)
    r = await execute_tool(
        "generar_preliminar_factura",
        {"cliente": "20777777773", "tipo": "principales", "desde": "2026-07-13",
         "hasta": "2026-07-25", "cliente_razon_social": "NUEVO CLIENTE S.A.C.",
         "cliente_direccion": "JR. EJEMPLO 456 TRUJILLO", "dias_credito": 15,
         "fecha_emision": "2026-09-01"},
        db, user_id=usuario_a.usuario_id,
    )
    assert r.get("ok") is True, r
    assert r["cliente"] == {"ruc": "20777777773", "razon_social": "NUEVO CLIENTE S.A.C."}
    assert r["cuotas"][0]["fecha_vencimiento"] == "2026-09-16"
    clientes = (await usuario_a.get("/api/preliminares/clientes")).json()
    assert [c["ruc"] for c in clientes] == ["20777777773"]


async def test_descarga_vencida_se_rehace_desde_el_historial_del_chat(usuario_a, flota, db):
    """Si el PDF temporal ya no está, /api/documents/{id}/download lo vuelve a dibujar
    desde el historial de preliminares (como los documentos de negocio de Sia)."""
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    args = {"cliente": "20888888882", "tipo": "principales", "semanas": [29, 30], "anio": 2026}
    r = await execute_tool("generar_preliminar_factura", args, db, user_id=usuario_a.usuario_id)
    assert r.get("ok") is True, r
    download_id = r["downloads"][0]["download_id"]

    conversacion = Conversation(user_id=usuario_a.usuario_id, title="Preliminar")
    db.add(conversacion)
    await db.flush()
    db.add(Message(
        conversation_id=conversacion.id, role=MessageRole.ASSISTANT, content="Listo",
        tool_calls=[{"name": "generar_preliminar_factura", "args": args, "result": r}],
    ))
    await db.commit()

    # Simula que el archivo temporal expiró.
    for ruta in generated_docs.GENERATED_DIR.glob(f"{download_id}.*"):
        ruta.unlink()
    assert generated_docs.get_generated(download_id) is None

    resp = await usuario_a.get(f"/api/documents/{download_id}/download")
    assert resp.status_code == 200, resp.text
    assert "P-0001" in _titulo_pdf(resp.content)


async def test_preliminar_guardada_que_ya_no_se_puede_dibujar_no_da_error_500(
        usuario_a, flota, db, monkeypatch):  # noqa: ANN001
    """El PDF no se guarda: se vuelve a dibujar desde el historial. Si un cambio del
    formato deja una preliminar guardada sin poder dibujarse (no entra en la hoja, o su
    entrada ya no es válida), la re-descarga responde 422 con el motivo y la del chat
    404, como cuando falla regenerar un documento de Sia. Antes: error 500."""
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    args = {"cliente": "20888888882", "tipo": "principales", "semanas": [29, 30], "anio": 2026}
    r = await execute_tool("generar_preliminar_factura", args, db, user_id=usuario_a.usuario_id)
    assert r.get("ok") is True, r
    download_id = r["downloads"][0]["download_id"]
    conversacion = Conversation(user_id=usuario_a.usuario_id, title="Preliminar")
    db.add(conversacion)
    await db.flush()
    db.add(Message(
        conversation_id=conversacion.id, role=MessageRole.ASSISTANT, content="Listo",
        tool_calls=[{"name": "generar_preliminar_factura", "args": args, "result": r}],
    ))
    await db.commit()
    for ruta in generated_docs.GENERATED_DIR.glob(f"{download_id}.*"):
        ruta.unlink()
    (registro,) = (await db.execute(select(PreliminarFactura))).scalars().all()
    pdf_url = f"/api/preliminares/{registro.id}/pdf"
    assert (await usuario_a.get(pdf_url)).status_code == 200

    def no_entra(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        raise svc.ErrorDiagramacion(
            "el contenido no entra en la hoja: acorta la observación o las direcciones")

    with monkeypatch.context() as cambio:
        cambio.setattr(svc, "renderizar_pdf", no_entra)
        resp = await usuario_a.get(pdf_url)
        assert resp.status_code == 422, resp.text
        assert "no entra en la hoja" in resp.json()["detail"]
        assert (await usuario_a.get(f"/api/documents/{download_id}/download")).status_code == 404

    # Una entrada guardada que dejó de ser válida (porcentaje con 3 decimales).
    registro.entrada = {**registro.entrada,
                        "detraccion": {**registro.entrada["detraccion"], "porcentaje": "12.345"}}
    await db.commit()
    resp = await usuario_a.get(pdf_url)
    assert resp.status_code == 422, resp.text
    assert "detraccion.porcentaje: admite como máximo 2 decimales" in resp.json()["detail"]
    assert (await usuario_a.get(f"/api/documents/{download_id}/download")).status_code == 404


# ───────────────────────────── semanas ─────────────────────────────


async def _preliminares(db) -> int:  # noqa: ANN001
    return (await db.execute(select(func.count(PreliminarFactura.id)))).scalar_one()


@pytest.mark.parametrize(
    ("semanas", "anio", "mensaje"),
    [
        ([28, 30], 2026, "falta la semana 29"),
        ([52, 1], 2026, "semana 53 de 2026"),
        ([53, 1], 2027, "no tiene la semana 53"),
        ([20, 21, 22, 23, 24, 25, 26], 2026, "máximo 6 semanas"),
    ],
)
async def test_semanas_que_no_son_seguidas_no_se_cobran(usuario_a, flota, db, semanas, anio,
                                                        mensaje):
    """Antes [28, 30] cobraba también la 29 y [52, 1] casi todo el año, sin avisar."""
    await _emisor(usuario_a)
    resp = await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "semanas": semanas, "anio": anio,
    })
    assert resp.status_code == 422, resp.text
    assert mensaje in resp.json()["detail"]
    r = await execute_tool(
        "generar_preliminar_factura",
        {"cliente": CLIENTE["ruc"], "tipo": "principales", "semanas": semanas, "anio": anio},
        db, user_id=usuario_a.usuario_id,
    )
    assert mensaje in r["error"]
    assert await _preliminares(db) == 0


async def test_semanas_que_cruzan_el_anio(usuario_a, db, monkeypatch):
    """En enero de 2027, "semana 53 y 1" es la 53 de 2026 y la 1 de 2027 (12 días)."""
    monkeypatch.setattr("bovapp.services.preliminares_bovapp.today_lima",
                        lambda: date(2027, 1, 12))
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    bus = await crear_bus(usuario_a, "ABC-123", "abc")
    tarifa = await crear_tarifa(usuario_a, bus["id"], "455.00", "2026-01-01")
    dias = [date(2026, 3, 10), *_dias_lunes_a_sabado(date(2026, 12, 28), date(2027, 1, 9))]
    for dia in dias:
        await marcar_dia(usuario_a, bus["id"], dia.isoformat(), True, tarifa["id"])

    r = await execute_tool(
        "generar_preliminar_factura", {"tipo": "principales", "semanas": [53, 1]},
        db, user_id=usuario_a.usuario_id,
    )
    assert r.get("ok") is True, r
    assert (r["desde"], r["hasta"]) == ("2026-12-28", "2027-01-09")
    assert r["valor_venta"] == 12 * 455.0  # el 10/03/2026 no entra
    assert "EN LA SEMANA 53 Y 1 (DESDE EL 28/12/2026 HASTA EL 09/01/2027)" in r["descripcion"]


async def test_domingo_final_trabajado_se_incluye(usuario_a, flota):
    """Antes el domingo 26/07 quedaba fuera de la semana 30 y de la 31: nunca se cobraba."""
    await _emisor(usuario_a)
    # Sin tarifa guardada en el día: se usa la vigente del bus (455), como el calendario.
    await marcar_dia(usuario_a, flota[0]["id"], "2026-07-26", True)
    previa = (await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "semanas": [29, 30], "anio": 2026,
        "solo_calculo": True,
    })).json()
    assert dec(previa["calendario"]["monto"]) == dec("16835.00")  # 16,380 + 455
    assert previa["calendario"]["hasta"] == "2026-07-26"
    assert "HASTA EL 26/07/2026" in previa["entrada"]["items"][0]["descripcion"]
    assert any("domingo 26/07/2026" in a for a in previa["calendario"]["avisos"])

    # Sin nada el domingo, el rango sigue terminando el sábado (como el original).
    otra = (await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "semanas": [29], "anio": 2026,
        "solo_calculo": True,
    })).json()
    assert otra["calendario"]["hasta"] == "2026-07-18"
    # Por fechas se respeta exactamente el rango pedido.
    fechas = (await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "desde": "2026-07-13",
        "hasta": "2026-07-25", "solo_calculo": True,
    })).json()
    assert dec(fechas["calendario"]["monto"]) == dec("16380.00")


# ───────────────────────────── viajes internos ─────────────────────────────


async def _internos_mezclados(sesion) -> dict:  # noqa: ANN001
    """Semana 30: dos viajes internos del cliente, un viaje privado y uno de una factura."""
    bus = await crear_bus(sesion, "ABC-123", "abc")
    ids = {}
    for clave, fecha, descripcion, monto, origen in (
        ("interno1", "2026-07-21", "Viaje interno fundo", "330", "manual"),
        ("interno2", "2026-07-23", "Viaje interno fundo", "330", "chat"),
        ("privado", "2026-07-24", "Viaje privado matrimonio", "200", "chat"),
        ("factura", "2026-07-22", "F001-123", "177", "factura"),
    ):
        ingreso = await crear_ingreso(sesion, bus_id=bus["id"], fecha=fecha,
                                      descripcion=descripcion, monto=monto, created_by=origen)
        ids[clave] = ingreso["id"]
    return ids


async def test_internos_muestra_cada_ingreso_y_permite_excluir(usuario_a):
    await _emisor(usuario_a)
    ids = await _internos_mezclados(usuario_a)
    cuerpo = {"cliente": CLIENTE, "tipo": "internos", "semanas": [30], "anio": 2026,
              "solo_calculo": True}
    previa = (await usuario_a.post("/api/preliminares/desde-calendario", json=cuerpo)).json()
    cal = previa["calendario"]
    # El de la factura nunca se suma (ya está facturado y trae IGV), con aviso.
    assert dec(cal["monto"]) == dec("860.00")
    assert [i["id"] for i in cal["ingresos_incluidos"]] == [
        ids["interno1"], ids["interno2"], ids["privado"]
    ]
    assert cal["ingresos_incluidos"][2]["descripcion"] == "Viaje privado matrimonio"
    assert any("se registró desde una factura" in a for a in cal["avisos"])

    # El usuario quita el viaje privado: vuelve a ser el ejemplo real (660 -> 778.80).
    resp = await usuario_a.post("/api/preliminares/desde-calendario", json={
        **cuerpo, "solo_calculo": False, "excluir_ingresos": [ids["privado"]],
    })
    assert resp.status_code == 201, resp.text
    assert dec(resp.json()["importe_total"]) == dec("778.80")

    mal = await usuario_a.post("/api/preliminares/desde-calendario",
                               json={**cuerpo, "excluir_ingresos": [99999]})
    assert mal.status_code == 422 and "99999" in mal.json()["detail"]
    principales = await usuario_a.post("/api/preliminares/desde-calendario", json={
        **cuerpo, "tipo": "principales", "excluir_ingresos": [ids["privado"]],
    })
    assert principales.status_code == 422


async def test_herramienta_internos_lista_y_excluye_ingresos(usuario_a, db):
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    ids = await _internos_mezclados(usuario_a)
    args = {"tipo": "internos", "semanas": [30], "anio": 2026, "solo_calculo": True}
    r = await execute_tool("generar_preliminar_factura", args, db,
                           user_id=usuario_a.usuario_id)
    assert r.get("ok") is True and r["solo_calculo"] is True, r
    assert "downloads" not in r and r["numero"] is None
    assert [i["descripcion"] for i in r["ingresos_incluidos"]] == [
        "Viaje interno fundo", "Viaje interno fundo", "Viaje privado matrimonio"
    ]
    assert await _preliminares(db) == 0  # solo calcular no usa un número

    r = await execute_tool(
        "generar_preliminar_factura",
        {**args, "solo_calculo": False, "excluir_ingresos": [ids["privado"]]},
        db, user_id=usuario_a.usuario_id,
    )
    assert r.get("ok") is True, r
    assert r["numero"] == "P-0001" and r["importe_total"] == 778.8


# ───────────────────────────── condiciones ─────────────────────────────


async def test_calcular_y_generar_usan_las_mismas_condiciones(usuario_a):
    """Antes /calcular ignoraba `cliente.detraccion` y la generación no: montos distintos."""
    await _emisor(usuario_a)
    cuerpo = {"cliente": {**CLIENTE, "detraccion": "no", "dias_credito": 14}, "items": _items()}
    previa = (await usuario_a.post("/api/preliminares/calcular", json=cuerpo)).json()
    generada = (await usuario_a.post("/api/preliminares", json=cuerpo)).json()
    for calc in (previa["calculo"], generada["calculo"]):
        assert calc["detraccion"] is None
        assert dec(calc["monto_neto_pendiente"]) == dec("19328.40")
        assert calc["cuotas"][0]["fecha_vencimiento"] == "2026-09-26"

    # Con el RUC ya guardado, lo escrito en `cliente` manda sobre lo guardado...
    otra = (await usuario_a.post("/api/preliminares", json={
        "cliente": {**CLIENTE, "detraccion": "si", "dias_credito": 7}, "items": _items("500"),
    })).json()
    assert dec(otra["detraccion_monto"]) == dec("59.00")
    assert otra["calculo"]["cuotas"][0]["fecha_vencimiento"] == "2026-09-19"
    # ...y si no se escribe nada, se usan las condiciones del cliente guardado.
    guardado = (await usuario_a.post("/api/preliminares/calcular", json={
        "cliente": CLIENTE, "items": _items(),
    })).json()
    assert guardado["calculo"]["detraccion"] is None
    assert guardado["calculo"]["cuotas"][0]["fecha_vencimiento"] == "2026-09-26"


async def test_plazo_propio_de_los_viajes_internos(usuario_a, db):
    await _emisor(usuario_a)
    cliente = await _cliente(usuario_a, dias_credito=30, dias_credito_internos=14)
    assert cliente["dias_credito_internos"] == 14
    await crear_ingreso(usuario_a, bus_id=(await crear_bus(usuario_a, "ABC-123", "abc"))["id"],
                        fecha="2026-07-21", descripcion="Viaje", monto="660")
    internos = (await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente_id": cliente["id"], "tipo": "internos", "semanas": [30], "anio": 2026,
        "fecha_emision": "2026-08-24", "solo_calculo": True,
    })).json()
    assert internos["calculo"]["cuotas"][0]["fecha_vencimiento"] == "2026-09-07"  # 14 días
    r = await execute_tool(
        "generar_preliminar_factura",
        {"tipo": "internos", "semanas": [30], "anio": 2026, "fecha_emision": "2026-08-24",
         "solo_calculo": True},
        db, user_id=usuario_a.usuario_id,
    )
    assert r["cuotas"][0]["fecha_vencimiento"] == "2026-09-07"
    manual = (await usuario_a.post("/api/preliminares/calcular", json={
        "cliente_id": cliente["id"], "items": _items(),
    })).json()
    assert manual["calculo"]["cuotas"][0]["fecha_vencimiento"] == "2026-10-12"  # 30 días
    # Se puede volver al mismo plazo (null).
    resp = await usuario_a.patch(f"/api/preliminares/clientes/{cliente['id']}",
                                 json={"dias_credito_internos": None})
    assert resp.status_code == 200 and resp.json()["dias_credito_internos"] is None


async def test_credito_con_cero_dias_no_se_acepta(usuario_a, db):
    await _emisor(usuario_a)
    resp = await usuario_a.post("/api/preliminares",
                                json={"cliente": CLIENTE, "items": _items(), "dias_credito": 0})
    assert resp.status_code == 422
    r = await execute_tool(
        "generar_preliminar_factura",
        {"cliente": CLIENTE["ruc"], "tipo": "principales", "semanas": [30], "anio": 2026,
         "dias_credito": 0},
        db, user_id=usuario_a.usuario_id,
    )
    assert "dias_credito" in r["error"]
    mismo_dia = await usuario_a.post("/api/preliminares", json={
        "cliente": CLIENTE, "items": _items(), "fecha_emision": "2026-09-12",
        "cuotas": [{"fecha_vencimiento": "2026-09-12", "monto": "17395.56"}],
    })
    assert mismo_dia.status_code == 422
    assert "después de la fecha de emisión" in mismo_dia.json()["detail"]
    assert await _preliminares(db) == 0


# ───────────────────────────── errores que antes eran 500 ─────────────────────────────


async def test_monto_enorme_responde_422_sin_usar_numero(usuario_a, db):
    await _emisor(usuario_a)
    cuerpo = {"cliente": CLIENTE, "items": _items("900000000000")}
    for ruta in ("/api/preliminares/calcular", "/api/preliminares"):
        resp = await usuario_a.post(ruta, json=cuerpo)
        assert resp.status_code == 422, resp.text
        assert "máximo" in resp.json()["detail"]
    assert await _preliminares(db) == 0


def _cuotas(neto: str, cantidad: int) -> list[dict]:
    total = dec(neto)
    cada = (total / cantidad).quantize(dec("0.01"))
    cuotas = [
        {"fecha_vencimiento": f"{2026 + (9 + i) // 12}-{(9 + i) % 12 + 1:02d}-12",
         "monto": str(cada)}
        for i in range(cantidad)
    ]
    cuotas[-1]["monto"] = str(total - cada * (cantidad - 1))
    return cuotas


async def test_contenido_que_no_entra_en_la_hoja_responde_422(usuario_a, db):
    """Antes se guardaba el número y luego fallaba el PDF (500 para siempre)."""
    await _emisor(usuario_a)
    cuerpo = {
        # El formato de la representación impresa tiene la hoja fija (el de la
        # preliminar del portal crece y pagina).
        "formato": "factura_sunat",
        "cliente": {**CLIENTE, "direccion": "CAR. PANAMERICANA NORTE KM. 500 FUNDO " * 7},
        "items": _items(),
        "cuotas": _cuotas("17395.56", 36),
        "observacion": "PAGO SUJETO A LA CONFORMIDAD DEL AREA DE RECURSOS HUMANOS. " * 6,
    }
    for ruta in ("/api/preliminares/calcular", "/api/preliminares"):
        resp = await usuario_a.post(ruta, json=cuerpo)
        assert resp.status_code == 422, resp.text
        assert "no entra en la hoja" in resp.json()["detail"]
    assert await _preliminares(db) == 0
    assert (await usuario_a.get("/api/preliminares")).json() == []


# ───────────────────────────── herramienta de Sia: contrato ─────────────────────────────


async def test_herramienta_rechaza_parametros_desconocidos(usuario_a, flota, db):
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    r = await execute_tool(
        "generar_preliminar_factura",
        {"tipo": "internos", "semanas": [30], "anio": 2026, "dias_de_credito": 14},
        db, user_id=usuario_a.usuario_id,
    )
    assert "Parámetros no reconocidos: dias_de_credito" in r["error"]
    assert "instruccion" in r
    assert await _preliminares(db) == 0
    # El esquema de la herramienta y lo que acepta el backend coinciden.
    assert {"forma_pago", "detraccion", "observacion", "solo_calculo", "excluir_ingresos",
            "cliente_ruc"} <= svc.parametros_herramienta()


async def test_herramienta_contado_detraccion_y_observacion(usuario_a, flota, db):
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    r = await execute_tool(
        "generar_preliminar_factura",
        {"tipo": "principales", "semanas": [29, 30], "anio": 2026, "forma_pago": "contado",
         "detraccion": "no", "observacion": "ORDEN DE COMPRA 123"},
        db, user_id=usuario_a.usuario_id,
    )
    assert r.get("ok") is True, r
    assert r["forma_pago"] == "contado" and r["cuotas"] == []
    assert r["detraccion"] is None and r["monto_neto_pendiente"] == 19328.4
    pdf = await usuario_a.get(r["downloads"][0]["download_url"])
    texto = _texto_pdf(pdf.content)
    assert re.search(r"Forma de pago ?: ?Contado", texto) and "ORDEN DE COMPRA 123" in texto


async def test_herramienta_crea_cliente_con_cliente_ruc(usuario_a, flota, db):
    """Antes `faltantes` pedía `cliente_ruc`, que la herramienta no aceptaba: bucle."""
    await _emisor(usuario_a)
    args = {"cliente": "nueva agricola", "tipo": "principales", "semanas": [30], "anio": 2026}
    r = await execute_tool("generar_preliminar_factura", args, db,
                           user_id=usuario_a.usuario_id)
    assert r["faltantes"] == ["cliente_ruc", "cliente_razon_social", "cliente_direccion"]
    assert "cliente_ruc" in r["instruccion"]

    falta = await execute_tool(
        "generar_preliminar_factura", {**args, "cliente_ruc": "20777777773"}, db,
        user_id=usuario_a.usuario_id,
    )
    assert falta["faltantes"] == ["cliente_razon_social", "cliente_direccion"]

    r = await execute_tool(
        "generar_preliminar_factura",
        {**args, "cliente_ruc": "20777777773", "cliente_razon_social": "NUEVA AGRICOLA S.A.C.",
         "cliente_direccion": "JR. EJEMPLO 456 TRUJILLO"},
        db, user_id=usuario_a.usuario_id,
    )
    assert r.get("ok") is True, r
    assert r["cliente"] == {"ruc": "20777777773", "razon_social": "NUEVA AGRICOLA S.A.C."}
    # Ya guardado, se encuentra por su nombre.
    r = await execute_tool("generar_preliminar_factura", args, db,
                           user_id=usuario_a.usuario_id)
    assert r.get("ok") is True and r["numero"] == "P-0002", r


async def test_herramienta_errores_para_el_usuario_y_para_la_ia(usuario_a, flota, db):
    await _emisor(usuario_a, cuenta_detracciones=None)
    await _cliente(usuario_a)
    args = {"tipo": "principales", "semanas": [29, 30], "anio": 2026}
    r = await execute_tool("generar_preliminar_factura", args, db,
                           user_id=usuario_a.usuario_id)
    # El mensaje es para el usuario: sin pantallas que no existen ni órdenes a la IA.
    assert "cuenta de detracciones del Banco de la Nación" in r["error"]
    assert "datos de facturación" not in r["error"]
    assert "vuelve a llamar" not in r["error"]
    assert "`cuenta_detracciones`" in r["instruccion"]

    r = await execute_tool(
        "generar_preliminar_factura", {**args, "cuenta_detracciones": "002-123-000000000001-99"},
        db, user_id=usuario_a.usuario_id,
    )
    assert "11 dígitos" in r["error"] and "CCI" in r["error"]

    r = await execute_tool(
        "generar_preliminar_factura", {**args, "cuenta_detracciones": "00-000-000001",
                                       "descripcion": "X" * 2001},
        db, user_id=usuario_a.usuario_id,
    )
    assert "es demasiado largo (máximo 2000 caracteres)" in r["error"]
    assert "pydantic" not in r["error"] and "should" not in r["error"]
    assert await _preliminares(db) == 0


def test_prompts_de_preliminares():
    planificador = prompts.intent_prompt(HOY)
    assert "NO conviertas las semanas a fechas" in planificador
    agente = prompts.agent_prompt(HOY)
    assert "Si `avisos` no está vacío" in agente
    assert "`ingresos_incluidos`" in agente


# ───────────────────────────── correlativo y sesión del chat ─────────────────────────────


async def test_choque_de_correlativo_no_borra_el_chat_en_curso(usuario_a, flota, db,
                                                               monkeypatch):
    """Si otro pedido tomó el número, solo se deshace ese INSERT (punto de guardado):
    la conversación y el mensaje del chat que la sesión tiene pendientes se conservan."""
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    args = {"tipo": "principales", "semanas": [29, 30], "anio": 2026}
    primera = await execute_tool("generar_preliminar_factura", args, db,
                                 user_id=usuario_a.usuario_id)
    assert primera["numero"] == "P-0001"

    original = svc._siguiente_numero
    llamadas = []

    async def numero_ocupado(sesion, user_id):  # noqa: ANN001
        llamadas.append(1)
        return 1 if len(llamadas) == 1 else await original(sesion, user_id)

    monkeypatch.setattr(svc, "_siguiente_numero", numero_ocupado)
    # Como el chat: conversación y mensaje del usuario, solo con flush.
    conversacion = Conversation(user_id=usuario_a.usuario_id, title="Preliminar")
    db.add(conversacion)
    await db.flush()
    db.add(Message(conversation_id=conversacion.id, role=MessageRole.USER, content="hazla"))
    await db.flush()

    r = await execute_tool("generar_preliminar_factura", args, db,
                           user_id=usuario_a.usuario_id)
    assert r.get("ok") is True, r
    assert r["numero"] == "P-0002" and len(llamadas) == 2
    assert await db.get(Conversation, conversacion.id) is not None
    mensajes = (await db.execute(
        select(func.count(Message.id)).where(Message.conversation_id == conversacion.id)
    )).scalar_one()
    assert mensajes == 1


async def test_cliente_duplicado_a_la_vez_no_borra_el_chat_en_curso(usuario_a, db,
                                                                    monkeypatch):
    await _cliente(usuario_a)

    async def no_lo_ve(*_args, **_kwargs):  # noqa: ANN002, ANN003
        return None  # simula que otro pedido lo creó justo después de la consulta

    monkeypatch.setattr(svc, "cliente_por_ruc", no_lo_ve)
    conversacion = Conversation(user_id=usuario_a.usuario_id, title="Cliente")
    db.add(conversacion)
    await db.flush()
    with pytest.raises(svc.ErrorPreliminar) as exc:
        await svc.crear_cliente(db, usuario_a.usuario_id, ruc=CLIENTE["ruc"],
                                razon_social="OTRO", direccion="OTRA")
    assert exc.value.codigo == 409
    await db.commit()
    assert await db.get(Conversation, conversacion.id) is not None


# ───────────────────────────── formato del PDF ─────────────────────────────


async def test_formato_en_la_api_y_en_el_historial(usuario_a):
    await _emisor(usuario_a)
    previa = (await usuario_a.post(
        "/api/preliminares/calcular", json={"cliente": CLIENTE, "items": _items()}
    )).json()
    assert previa["entrada"]["formato"] == "preliminar_sunat"  # por defecto

    resp = await usuario_a.post("/api/preliminares", json={
        "cliente": CLIENTE, "items": _items(), "formato": "factura_sunat",
    })
    assert resp.status_code == 201, resp.text
    factura = resp.json()
    assert factura["formato"] == "factura_sunat"
    assert factura["entrada"]["formato"] == "factura_sunat"
    normal = (await usuario_a.post(
        "/api/preliminares", json={"cliente": CLIENTE, "items": _items("660")}
    )).json()
    assert normal["formato"] == "preliminar_sunat"

    lista = (await usuario_a.get("/api/preliminares")).json()
    assert [(p["numero_texto"], p["formato"]) for p in lista] == [
        ("P-0002", "preliminar_sunat"), ("P-0001", "factura_sunat"),
    ]
    detalle = (await usuario_a.get(f"/api/preliminares/{factura['id']}")).json()
    assert detalle["formato"] == detalle["entrada"]["formato"] == "factura_sunat"
    # La re-descarga vuelve a dibujar con el formato guardado en la entrada: la
    # representación impresa lleva el correlativo impreso.
    pdf = await usuario_a.get(factura["pdf_url"])
    assert "N° P-0001" in _texto_pdf(pdf.content)
    assert "P-0002" in _titulo_pdf((await usuario_a.get(normal["pdf_url"])).content)

    mal = await usuario_a.post("/api/preliminares", json={
        "cliente": CLIENTE, "items": _items(), "formato": "otro",
    })
    assert mal.status_code == 422


async def test_formato_desde_el_calendario(usuario_a, flota):
    await _emisor(usuario_a)
    previa = (await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "semanas": [29, 30], "anio": 2026,
        "formato": "factura_sunat", "solo_calculo": True,
    })).json()
    assert previa["entrada"]["formato"] == "factura_sunat"


async def test_formato_en_la_herramienta_de_sia(usuario_a, flota, db):
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    args = {"tipo": "principales", "semanas": [29, 30], "anio": 2026,
            "formato": "factura_sunat"}
    r = await execute_tool("generar_preliminar_factura", args, db,
                           user_id=usuario_a.usuario_id)
    assert r.get("ok") is True, r
    assert r["formato"] == "factura_sunat"
    pdf = await usuario_a.get(r["downloads"][0]["download_url"])
    assert "N° P-0001" in _texto_pdf(pdf.content)
    entrada = (await db.execute(select(PreliminarFactura.entrada))).scalar_one()
    assert entrada["formato"] == "factura_sunat"

    # La re-descarga desde el chat, cuando el archivo temporal expiró, usa el
    # formato guardado.
    download_id = r["downloads"][0]["download_id"]
    conversacion = Conversation(user_id=usuario_a.usuario_id, title="Preliminar")
    db.add(conversacion)
    await db.flush()
    db.add(Message(
        conversation_id=conversacion.id, role=MessageRole.ASSISTANT, content="Listo",
        tool_calls=[{"name": "generar_preliminar_factura", "args": args, "result": r}],
    ))
    await db.commit()
    for ruta in generated_docs.GENERATED_DIR.glob(f"{download_id}.*"):
        ruta.unlink()
    resp = await usuario_a.get(f"/api/documents/{download_id}/download")
    assert resp.status_code == 200, resp.text
    assert "N° P-0001" in _texto_pdf(resp.content)

    mal = await execute_tool("generar_preliminar_factura", {**args, "formato": "carta"}, db,
                             user_id=usuario_a.usuario_id)
    assert "'formato' debe ser" in mal["error"]
    assert {"formato", "monto", "fecha_vencimiento"} <= svc.parametros_herramienta()


# ───────────────────────────── rango por días trabajados ─────────────────────────────


async def _bus_con_tarifa(sesion, placa: str, alias: str) -> dict:  # noqa: ANN001
    bus = await crear_bus(sesion, placa, alias)
    bus["tarifa"] = await crear_tarifa(sesion, bus["id"], "455.00", "2025-01-01")
    return bus


async def _marcar(sesion, bus: dict, dias: list[date], trabajado: bool = True) -> None:  # noqa: ANN001
    for dia in dias:
        await marcar_dia(sesion, bus["id"], dia.isoformat(), trabajado,
                         bus["tarifa"]["id"] if trabajado else None)


async def _previa(sesion, **cuerpo) -> dict:  # noqa: ANN001, ANN003
    resp = await sesion.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "solo_calculo": True, **cuerpo,
    })
    assert resp.status_code == 200, resp.text
    return resp.json()


def _rango(previa: dict) -> tuple[str, str]:
    return previa["calendario"]["desde"], previa["calendario"]["hasta"]


def _descripcion(previa: dict) -> str:
    return previa["entrada"]["items"][0]["descripcion"]


async def test_rango_por_semanas_sigue_los_dias_trabajados(usuario_a):
    """Feriado al inicio (empieza martes) y semana corta (lunes a jueves)."""
    await _emisor(usuario_a)
    bus = await _bus_con_tarifa(usuario_a, "ABC-123", "abc")
    await _marcar(usuario_a, bus, [date(2026, 7, 27)], trabajado=False)  # feriado
    await _marcar(usuario_a, bus, _dias_lunes_a_sabado(date(2026, 7, 28), date(2026, 8, 1)))
    await _marcar(usuario_a, bus, _dias_lunes_a_sabado(date(2026, 8, 3), date(2026, 8, 6)))

    feriado = await _previa(usuario_a, semanas=[31], anio=2026)
    assert _rango(feriado) == ("2026-07-28", "2026-08-01")
    assert dec(feriado["calendario"]["monto"]) == dec("2275.00")
    assert ("EN LA SEMANA 31 (DESDE EL 28/07/2026 HASTA EL 01/08/2026), EN LA UNIDAD "
            "ABC-123 CORRESPONDIENTE AL SERVICIO PRINCIPAL POR S/2,275.00") in _descripcion(feriado)

    corta = await _previa(usuario_a, semanas=[32], anio=2026)
    assert _rango(corta) == ("2026-08-03", "2026-08-06")
    assert "(DESDE EL 03/08/2026 HASTA EL 06/08/2026)" in _descripcion(corta)

    # Las dos semanas juntas: del primer al último día trabajado.
    juntas = await _previa(usuario_a, semanas=[31, 32], anio=2026)
    assert _rango(juntas) == ("2026-07-28", "2026-08-06")
    assert juntas["calendario"]["semanas"] == [31, 32]
    assert "EN LA SEMANA 31 Y 32 (DESDE EL 28/07/2026 HASTA EL 06/08/2026)" in \
        _descripcion(juntas)

    # Por fechas, el rango se respeta tal cual aunque el lunes sea feriado.
    fechas = await _previa(usuario_a, desde="2026-07-27", hasta="2026-08-01")
    assert _rango(fechas) == ("2026-07-27", "2026-08-01")
    assert fechas["calendario"]["semanas"] is None


async def test_rango_por_semanas_sin_dias_trabajados_es_lunes_a_sabado(usuario_a):
    await _emisor(usuario_a)
    await _bus_con_tarifa(usuario_a, "ABC-123", "abc")
    resp = await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "semanas": [31], "anio": 2026,
        "solo_calculo": True,
    })
    assert resp.status_code == 422
    assert "entre el 27/07/2026 y el 01/08/2026" in resp.json()["detail"]


async def test_rango_usa_solo_los_buses_elegidos(usuario_a):
    await _emisor(usuario_a)
    a = await _bus_con_tarifa(usuario_a, "ABC-123", "abc")
    b = await _bus_con_tarifa(usuario_a, "DEF-456", "def")
    await _marcar(usuario_a, a, _dias_lunes_a_sabado(date(2026, 7, 27), date(2026, 8, 1)))
    await _marcar(usuario_a, b, [date(2026, 7, 28), date(2026, 7, 29), date(2026, 7, 30)])

    solo_b = await _previa(usuario_a, semanas=[31], anio=2026, bus_ids=[b["id"]])
    assert _rango(solo_b) == ("2026-07-28", "2026-07-30")
    todos = await _previa(usuario_a, semanas=[31], anio=2026)
    assert _rango(todos) == ("2026-07-27", "2026-08-01")


async def test_semana_pedida_sin_dias_trabajados_avisa(usuario_a, flota):
    await _emisor(usuario_a)
    previa = await _previa(usuario_a, semanas=[30, 31], anio=2026)
    assert _rango(previa) == ("2026-07-20", "2026-07-25")
    assert any("La semana 31 no tiene días trabajados" in a
               for a in previa["calendario"]["avisos"])
    # El texto usa las semanas del pedido.
    assert "EN LA SEMANA 30 Y 31 (DESDE EL 20/07/2026" in _descripcion(previa)


async def test_internos_usa_el_rango_de_los_dias_trabajados(usuario_a):
    """El rango de internos sale de los días trabajados de los buses (y de los días
    con ingresos), no solo de los días con ingresos; un domingo con ingresos al
    final también se incluye, con aviso."""
    await _emisor(usuario_a)
    bus = await _bus_con_tarifa(usuario_a, "ABC-123", "abc")
    await _marcar(usuario_a, bus, _dias_lunes_a_sabado(date(2026, 7, 20), date(2026, 7, 24)))
    for fecha in ("2026-07-21", "2026-07-26"):
        await crear_ingreso(usuario_a, bus_id=bus["id"], fecha=fecha, descripcion="Viaje",
                            monto="330")
    previa = await _previa(usuario_a, tipo="internos", semanas=[30], anio=2026)
    cal = previa["calendario"]
    assert _rango(previa) == ("2026-07-20", "2026-07-26")
    assert dec(cal["monto"]) == dec("660.00")
    assert any("domingo 26/07/2026 porque tiene ingresos extra" in a for a in cal["avisos"])
    assert "CORRESPONDIENTE AL SERVICIO DE VIAJES INTERNOS POR S/660.00" in _descripcion(previa)


# ───────────────────────────── semanas con fechas fijadas a mano ─────────────────────────────


@pytest.fixture
async def semana_52(usuario_a) -> dict:  # noqa: ANN001
    """Bus que trabajó el domingo 21/12/2025 y de lunes a sábado (22 al 27/12/2025)."""
    bus = await _bus_con_tarifa(usuario_a, "ABC-123", "abc")
    dias = [date(2025, 12, 21), *_dias_lunes_a_sabado(date(2025, 12, 22), date(2025, 12, 27))]
    await _marcar(usuario_a, bus, dias)
    return bus


async def test_domingo_que_el_cliente_cobra_con_la_semana_siguiente(usuario_a, semana_52, db):
    await _emisor(usuario_a)
    previa = await _previa(usuario_a, semanas=[52], desde="2025-12-21")
    assert _rango(previa) == ("2025-12-21", "2025-12-27")
    assert dec(previa["calendario"]["monto"]) == dec("3185.00")  # 7 días x 455
    assert "EN LA SEMANA 52 (DESDE EL 21/12/2025 HASTA EL 27/12/2025)" in _descripcion(previa)

    # Solo con la semana, el domingo anterior queda fuera.
    sin_domingo = await _previa(usuario_a, semanas=[52], anio=2025)
    assert _rango(sin_domingo) == ("2025-12-22", "2025-12-27")
    # Por fechas, la semana se deduce sin el domingo inicial (antes: "SEMANA 51 Y 52").
    fechas = await _previa(usuario_a, desde="2025-12-21", hasta="2025-12-27")
    assert "EN LA SEMANA 52 (DESDE EL 21/12/2025" in _descripcion(fechas)

    await _cliente(usuario_a)
    r = await execute_tool(
        "generar_preliminar_factura",
        {"tipo": "principales", "semanas": [52], "desde": "2025-12-21", "solo_calculo": True},
        db, user_id=usuario_a.usuario_id,
    )
    assert r.get("ok") is True, r
    assert (r["desde"], r["hasta"], r["valor_venta"]) == ("2025-12-21", "2025-12-27", 3185.0)
    assert r["semanas"] == [52]
    # Si Sia manda el año actual con la fecha del año anterior, el error dice el año.
    mal = await execute_tool(
        "generar_preliminar_factura",
        {"tipo": "principales", "semanas": [52], "anio": 2026, "desde": "2025-12-21",
         "solo_calculo": True},
        db, user_id=usuario_a.usuario_id,
    )
    assert "pero se pidió la semana 52 de 2026" in mal["error"]
    assert "revisa el año" in mal["error"] and mal["instruccion"]


@pytest.mark.parametrize(
    ("cuerpo", "mensaje"),
    [
        ({"semanas": [52], "desde": "2025-12-15"}, "incluye días de la semana 51"),
        ({"semanas": [52], "desde": "2025-12-14"},
         "domingo 14/12/2025 no es de las semanas pedidas"),
        ({"semanas": [52, 1], "anio": 2025, "desde": "2025-12-21", "hasta": "2025-12-27"},
         "no toca la semana 1"),
        ({"semanas": [51], "anio": 2025, "desde": "2025-12-28"}, "posterior a las semanas"),
        ({"semanas": [52], "anio": 2025, "hasta": "2025-12-01"}, "anterior a las semanas"),
        # El año que no es el de las fechas (antes: "incluye días de la semana 52, que no
        # está entre las semanas pedidas (SEMANA 52)").
        ({"semanas": [52], "anio": 2026, "desde": "2025-12-22"},
         "es de la semana 52 de 2025, pero se pidió la semana 52 de 2026"),
        ({"semanas": [52], "anio": 2026, "desde": "2025-12-21"},
         "es el domingo anterior a la semana 52 de 2025, pero se pidió la semana 52 de 2026"),
    ],
)
async def test_semanas_con_fechas_que_no_corresponden(usuario_a, semana_52, cuerpo, mensaje):
    await _emisor(usuario_a)
    resp = await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "solo_calculo": True, **cuerpo,
    })
    assert resp.status_code == 422, resp.text
    assert mensaje in resp.json()["detail"]


# ───────────────────────────── orden de las placas ─────────────────────────────


async def test_placas_en_el_orden_de_la_flota(usuario_a, flota, db):
    """Las placas van en el orden de la flota (el de la lista de buses), no en el
    orden en que se piden."""
    await _emisor(usuario_a)
    abc, _, ghi = flota
    previa = await _previa(usuario_a, semanas=[29, 30], anio=2026,
                           bus_ids=[ghi["id"], abc["id"]])
    assert previa["calendario"]["unidades"] == ["ABC-123", "GHI-789"]
    assert [d["placa"] for d in previa["calendario"]["detalle_por_bus"]] == [
        "ABC-123", "GHI-789"
    ]
    assert "EN LAS UNIDADES ABC-123/GHI-789 CORRESPONDIENTE" in _descripcion(previa)
    buses = (await usuario_a.get("/api/buses")).json()
    assert [b["placa"] for b in buses] == ["ABC-123", "DEF-456", "GHI-789"]

    await _cliente(usuario_a)
    r = await execute_tool(
        "generar_preliminar_factura",
        {"tipo": "principales", "semanas": [29, 30], "anio": 2026, "buses": ["ghi", "DEF-456"],
         "solo_calculo": True},
        db, user_id=usuario_a.usuario_id,
    )
    assert r["unidades"] == ["DEF-456", "GHI-789"]
    assert "EN LAS UNIDADES DEF-456/GHI-789 CORRESPONDIENTE" in r["descripcion"]


# ───────────────────────────── vencimiento ─────────────────────────────


@pytest.mark.parametrize(
    ("emision", "vence"),
    [("2026-10-05", "2026-11-05"), ("2026-08-31", "2026-09-30"), ("2026-12-15", "2027-01-15")],
)
async def test_cliente_sin_plazo_vence_el_mismo_dia_del_mes_siguiente(usuario_a, emision,
                                                                     vence):
    await _emisor(usuario_a)
    cliente = await _cliente(usuario_a)
    assert cliente["dias_credito"] is None
    previa = (await usuario_a.post("/api/preliminares/calcular", json={
        "cliente_id": cliente["id"], "items": _items(), "fecha_emision": emision,
    })).json()
    assert previa["calculo"]["cuotas"][0]["fecha_vencimiento"] == vence
    assert previa["entrada"]["dias_credito"] is None
    # Sin cliente guardado, igual.
    sin_cliente = (await usuario_a.post("/api/preliminares/calcular", json={
        "cliente": {**CLIENTE, "ruc": "20777777773"}, "items": _items(),
        "fecha_emision": emision,
    })).json()
    assert sin_cliente["calculo"]["cuotas"][0]["fecha_vencimiento"] == vence


async def test_dias_credito_del_cliente_y_vuelta_al_mes_siguiente(usuario_a):
    await _emisor(usuario_a)
    cliente = await _cliente(usuario_a, dias_credito=10)
    cuerpo = {"cliente_id": cliente["id"], "items": _items(), "fecha_emision": "2026-09-28"}
    diez = (await usuario_a.post("/api/preliminares/calcular", json=cuerpo)).json()
    assert diez["calculo"]["cuotas"][0]["fecha_vencimiento"] == "2026-10-08"
    # null explícito en la solicitud = el mismo día del mes siguiente.
    mes = (await usuario_a.post("/api/preliminares/calcular",
                                json={**cuerpo, "dias_credito": None})).json()
    assert mes["calculo"]["cuotas"][0]["fecha_vencimiento"] == "2026-10-28"
    siete = (await usuario_a.post("/api/preliminares/calcular",
                                  json={**cuerpo, "dias_credito": 7})).json()
    assert siete["calculo"]["cuotas"][0]["fecha_vencimiento"] == "2026-10-05"

    # El cliente puede volver al plazo por defecto (NULL).
    resp = await usuario_a.patch(f"/api/preliminares/clientes/{cliente['id']}",
                                 json={"dias_credito": None})
    assert resp.status_code == 200 and resp.json()["dias_credito"] is None
    otra = (await usuario_a.post("/api/preliminares/calcular", json=cuerpo)).json()
    assert otra["calculo"]["cuotas"][0]["fecha_vencimiento"] == "2026-10-28"


async def test_fecha_de_vencimiento_a_mano_en_la_api(usuario_a, db):
    await _emisor(usuario_a)
    cliente = await _cliente(usuario_a, dias_credito=10)
    cuerpo = {"cliente_id": cliente["id"], "items": _items(), "fecha_emision": "2026-09-28",
              "fecha_vencimiento": "2026-10-09"}
    resp = await usuario_a.post("/api/preliminares", json=cuerpo)
    assert resp.status_code == 201, resp.text
    p = resp.json()
    # La fecha escrita a mano manda sobre el plazo del cliente.
    assert [(c["numero"], c["fecha_vencimiento"], dec(c["monto"]))
            for c in p["calculo"]["cuotas"]] == [(1, "2026-10-09", dec("17395.56"))]
    assert p["entrada"]["fecha_vencimiento"] == "2026-10-09"
    assert p["entrada"]["dias_credito"] is None

    for cambio, mensaje in (
        ({"dias_credito": 10}, "no los dos"),
        ({"fecha_vencimiento": "2026-09-28"}, "posterior a la fecha de emisión"),
        ({"fecha_vencimiento": "2026-09-01"}, "posterior a la fecha de emisión"),
        ({"forma_pago": "contado"}, "solo se usa con forma_pago='credito'"),
        ({"cuotas": [{"fecha_vencimiento": "2026-10-28", "monto": "17395.56"}]},
         "cada una lleva su fecha"),
    ):
        mal = await usuario_a.post("/api/preliminares", json={**cuerpo, **cambio})
        assert mal.status_code == 422, (cambio, mal.text)
        assert mensaje in mal.json()["detail"], mal.json()
    assert await _preliminares(db) == 1


async def test_vencimiento_en_la_herramienta_de_sia(usuario_a, flota, db):
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    base = {"tipo": "principales", "semanas": [29, 30], "anio": 2026, "solo_calculo": True}
    uid = usuario_a.usuario_id
    r = await execute_tool("generar_preliminar_factura",
                           {**base, "fecha_emision": "2026-08-31"}, db, user_id=uid)
    assert r["cuotas"][0]["fecha_vencimiento"] == "2026-09-30"
    r = await execute_tool("generar_preliminar_factura",
                           {**base, "fecha_emision": "2026-09-28", "dias_credito": 10}, db,
                           user_id=uid)
    assert r["cuotas"][0]["fecha_vencimiento"] == "2026-10-08"
    r = await execute_tool("generar_preliminar_factura",
                           {**base, "fecha_emision": "2026-09-28",
                            "fecha_vencimiento": "2026-10-09"}, db, user_id=uid)
    assert r["cuotas"][0]["fecha_vencimiento"] == "2026-10-09"

    r = await execute_tool("generar_preliminar_factura",
                           {**base, "fecha_vencimiento": "2026-10-09", "dias_credito": 10}, db,
                           user_id=uid)
    assert "no los dos" in r["error"]
    r = await execute_tool("generar_preliminar_factura",
                           {**base, "fecha_vencimiento": "2026-10-09", "forma_pago": "contado"},
                           db, user_id=uid)
    assert "forma de pago crédito" in r["error"]
    r = await execute_tool("generar_preliminar_factura",
                           {**base, "fecha_emision": "2026-09-28",
                            "fecha_vencimiento": "2026-09-27"}, db, user_id=uid)
    assert "posterior a la fecha de emisión" in r["error"]
    # Un cliente nuevo no se crea si las condiciones no se combinan.
    r = await execute_tool(
        "generar_preliminar_factura",
        {**base, "solo_calculo": False, "cliente_ruc": "20777777773",
         "cliente_razon_social": "NUEVO S.A.C.", "cliente_direccion": "JR. EJEMPLO 1",
         "fecha_vencimiento": "2026-10-09", "dias_credito": 10},
        db, user_id=uid,
    )
    assert "error" in r
    clientes = (await usuario_a.get("/api/preliminares/clientes")).json()
    assert [c["ruc"] for c in clientes] == [CLIENTE["ruc"]]


async def test_sia_puede_pedir_el_mes_siguiente_con_un_cliente_a_10_dias(usuario_a, flota, db):
    """Antes, con un cliente a +10 días, Sia no tenía forma de pedir el vencimiento el
    mismo día del mes siguiente (null o vacío en `dias_credito` daban el del cliente)."""
    await _emisor(usuario_a)
    await _cliente(usuario_a, dias_credito=10)
    base = {"tipo": "principales", "semanas": [29, 30], "anio": 2026, "solo_calculo": True,
            "fecha_emision": "2026-09-28"}
    uid = usuario_a.usuario_id
    for extra in ({}, {"dias_credito": None}, {"dias_credito": ""},
                  {"vence_mes_siguiente": False}):
        r = await execute_tool("generar_preliminar_factura", {**base, **extra}, db, user_id=uid)
        assert r["cuotas"][0]["fecha_vencimiento"] == "2026-10-08", (extra, r)
    for valor in (True, "true", "sí"):
        r = await execute_tool("generar_preliminar_factura",
                               {**base, "vence_mes_siguiente": valor}, db, user_id=uid)
        assert r["cuotas"][0]["fecha_vencimiento"] == "2026-10-28", (valor, r)
    for extra, mensaje in (
        ({"dias_credito": 15}, "no los dos"),
        ({"fecha_vencimiento": "2026-10-09"}, "no los dos"),
        ({"dias_credito": 15, "fecha_vencimiento": "2026-10-09"}, "no varias"),
        ({"forma_pago": "contado"}, "solo se usa con forma de pago crédito"),
    ):
        r = await execute_tool("generar_preliminar_factura",
                               {**base, "vence_mes_siguiente": True, **extra}, db, user_id=uid)
        assert mensaje in r["error"], (extra, r)
    assert "vence_mes_siguiente" in svc.parametros_herramienta()
    assert "`vence_mes_siguiente: true`" in prompts.agent_prompt(HOY)


# ───────────────────────────── monto escrito a mano ─────────────────────────────


async def test_monto_a_mano_desde_el_calendario(usuario_a, flota, db):
    await _emisor(usuario_a)
    previa = await _previa(usuario_a, semanas=[29, 30], anio=2026, monto="8640.00")
    cal = previa["calendario"]
    assert dec(cal["monto"]) == dec("8640.00")
    assert dec(cal["monto_calendario"]) == dec("16380.00")
    assert any("S/ 8,640.00" in a and "S/ 16,380.00" in a and "S/ 7,740.00 menos" in a
               for a in cal["avisos"])
    item = previa["entrada"]["items"][0]
    assert dec(item["valor_unitario"]) == dec("8640.00")
    assert item["descripcion"].endswith("CORRESPONDIENTE AL SERVICIO PRINCIPAL POR S/8,640.00")
    assert dec(previa["calculo"]["valor_venta"]) == dec("8640.00")
    assert dec(previa["calculo"]["importe_total"]) == dec("10195.20")

    cuerpo = {"cliente": CLIENTE, "tipo": "principales", "semanas": [29, 30], "anio": 2026,
              "monto": "8640.00"}
    resp = await usuario_a.post("/api/preliminares/desde-calendario", json=cuerpo)
    assert resp.status_code == 201, resp.text
    assert dec(resp.json()["valor_venta"]) == dec("8640.00")
    assert dec(resp.json()["calendario"]["monto_calendario"]) == dec("16380.00")

    # Mayor que el calendario: el aviso lo dice; igual: sin aviso.
    mas = await _previa(usuario_a, semanas=[29, 30], anio=2026, monto=18000)
    assert any("S/ 1,620.00 más" in a for a in mas["calendario"]["avisos"])
    igual = await _previa(usuario_a, semanas=[29, 30], anio=2026, monto="16380")
    assert igual["calendario"]["avisos"] == []
    # Sin monto, `monto_calendario` es el mismo monto.
    normal = await _previa(usuario_a, semanas=[29, 30], anio=2026)
    assert normal["calendario"]["monto_calendario"] == normal["calendario"]["monto"]

    for malo in (0, -5, "12.345", "abc"):
        resp = await usuario_a.post("/api/preliminares/desde-calendario",
                                    json={**cuerpo, "monto": malo})
        assert resp.status_code == 422, malo
    assert await _preliminares(db) == 1


async def test_monto_a_mano_sin_movimientos_no_genera(usuario_a, flota):
    await _emisor(usuario_a)
    resp = await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": CLIENTE, "tipo": "principales", "semanas": [33], "anio": 2026,
        "monto": "1000",
    })
    assert resp.status_code == 422
    assert "No hay días trabajados" in resp.json()["detail"]


async def test_monto_a_mano_en_la_herramienta_de_sia(usuario_a, flota, db):
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    base = {"tipo": "principales", "semanas": [29, 30], "anio": 2026, "solo_calculo": True}
    for valor in (8640, "8640", "S/ 8,640.00", 8640.0):
        r = await execute_tool("generar_preliminar_factura", {**base, "monto": valor}, db,
                               user_id=usuario_a.usuario_id)
        assert r.get("ok") is True, (valor, r)
        assert r["valor_venta"] == 8640.0 and r["monto_calendario"] == 16380.0
        assert r["descripcion"].endswith("POR S/8,640.00")
        assert any("S/ 7,740.00 menos" in a for a in r["avisos"])
    sin = await execute_tool("generar_preliminar_factura", base, db,
                             user_id=usuario_a.usuario_id)
    assert sin["monto_calendario"] == sin["valor_venta"] == 16380.0
    for malo, mensaje in ((0, "mayor que 0"), (-1, "mayor que 0"), (12.345, "2 decimales"),
                          ("mucho", "monto en soles"), ("12.345", "no es claro"),
                          ("8.640", "no es claro"), ("8.640,00", "no es claro"),
                          ("8,64", "no es claro")):
        r = await execute_tool("generar_preliminar_factura", {**base, "monto": malo}, db,
                               user_id=usuario_a.usuario_id)
        assert mensaje in r["error"], (malo, r)
    # Un monto ambiguo no genera nada ni usa un número (antes '8.640' daba S/ 8.64).
    r = await execute_tool("generar_preliminar_factura",
                           {**base, "solo_calculo": False, "monto": "8.640"}, db,
                           user_id=usuario_a.usuario_id)
    assert "no es claro" in r["error"] and await _preliminares(db) == 0


# ───────────────────────────── detracción por cliente ─────────────────────────────


async def test_detraccion_siempre_por_cliente_con_monto_chico(usuario_a):
    """Un cliente con detracción 'si' la lleva aunque el total no supere S/ 700
    (S/ 389.40 -> S/ 38.94, exacto a céntimos)."""
    await _emisor(usuario_a)
    cliente = await _cliente(usuario_a, detraccion="si")
    bus = await crear_bus(usuario_a, "ABC-123", "abc")
    await crear_ingreso(usuario_a, bus_id=bus["id"], fecha="2026-07-21", descripcion="Viaje",
                        monto="330")
    p = (await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente_id": cliente["id"], "tipo": "internos", "semanas": [30], "anio": 2026,
        "solo_calculo": True,
    })).json()
    assert dec(p["calculo"]["importe_total"]) == dec("389.40")
    assert dec(p["calculo"]["detraccion"]["monto"]) == dec("38.94")
    assert dec(p["calculo"]["monto_neto_pendiente"]) == dec("350.46")
    # Un cliente nuevo queda en 'auto': con S/ 389.40 no lleva detracción.
    auto = (await usuario_a.post("/api/preliminares/desde-calendario", json={
        "cliente": {**CLIENTE, "ruc": "20777777773"}, "tipo": "internos", "semanas": [30],
        "anio": 2026, "solo_calculo": True,
    })).json()
    assert auto["calculo"]["detraccion"] is None


def test_prompts_de_preliminares_nuevos_argumentos():
    agente = prompts.agent_prompt(HOY)
    for texto in ("`monto`", "`fecha_vencimiento`", "`factura_sunat`", "`dias_credito`"):
        assert texto in agente, texto
    planificador = prompts.intent_prompt(HOY)
    assert "fecha de" in planificador and "como la factura" in planificador


# ───────────────────────────── rendimiento ─────────────────────────────


async def test_el_pdf_se_dibuja_fuera_del_bucle_y_se_diagrama_una_vez(usuario_a, flota, db,
                                                                     monkeypatch):
    """Diagramar y dibujar miden miles de textos: corren en otro hilo (no frenan las
    demás solicitudes del proceso) y al generar se diagrama una sola vez, al dibujar."""
    await _emisor(usuario_a)
    await _cliente(usuario_a)
    bucle = threading.get_ident()
    llamadas: list[tuple[str, int]] = []

    def espiar(nombre: str, original):  # noqa: ANN001, ANN202
        def envoltura(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
            llamadas.append((nombre, threading.get_ident()))
            return original(*args, **kwargs)
        return envoltura

    monkeypatch.setattr(svc, "renderizar_pdf", espiar("dibujo", svc.renderizar_pdf))
    monkeypatch.setattr(svc, "comprobar_diagramacion",
                        espiar("diagramado", svc.comprobar_diagramacion))

    async def revisar(esperado: list[str]) -> None:
        assert [nombre for nombre, _ in llamadas] == esperado
        assert all(hilo != bucle for _, hilo in llamadas)
        llamadas.clear()

    cuerpo = {"cliente": CLIENTE, "items": _items()}
    assert (await usuario_a.post("/api/preliminares/calcular", json=cuerpo)).status_code == 200
    await revisar(["diagramado"])
    generada = await usuario_a.post("/api/preliminares", json=cuerpo)
    assert generada.status_code == 201, generada.text
    await revisar(["dibujo"])
    pdf = await usuario_a.get(generada.json()["pdf_url"])
    assert pdf.status_code == 200
    await revisar(["dibujo"])

    args = {"tipo": "principales", "semanas": [29, 30], "anio": 2026}
    previa = await execute_tool("generar_preliminar_factura", {**args, "solo_calculo": True}, db,
                                user_id=usuario_a.usuario_id)
    assert previa.get("ok") is True, previa
    await revisar(["diagramado"])
    r = await execute_tool("generar_preliminar_factura", args, db, user_id=usuario_a.usuario_id)
    assert r.get("ok") is True, r
    await revisar(["dibujo"])
