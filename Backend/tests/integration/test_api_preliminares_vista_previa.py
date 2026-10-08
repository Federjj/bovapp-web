"""Pruebas de integración de la vista previa de las preliminares de factura.

`POST /api/preliminares/vista-previa` (ítems escritos a mano) y
`POST /api/preliminares/desde-calendario/vista-previa` devuelven el PDF que
se generaría, para verlo en la pantalla "Facturación" de la web antes de
generar. Se comprueba, con datos ficticios, que:

- el PDF sale en línea, sin número (P-S/N en los metadatos) y sin caché;
- no guarda la preliminar, no consume el correlativo ni guarda el cliente;
- da los mismos montos y la misma descripción que la generación;
- falla igual que la generación (datos del emisor, cuenta de detracciones,
  calendario sin movimientos, solicitud inválida), sin usar número;
- exige sesión y CSRF, y no deja usar el cliente de otro usuario.
"""
from __future__ import annotations

from datetime import date, timedelta

import pymupdf
import pytest
from ayudas_api_integracion import crear_bus, crear_ingreso, crear_tarifa, marcar_dia

HOY = date(2026, 9, 12)

EMISOR = {
    "razon_social": "TRANSPORTES EJEMPLO E.I.R.L.",
    "ruc": "20999999991",
    "direccion": "AV. LOS PINOS 123",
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
ITEMS = [{"descripcion": "SERVICIO DE TRANSPORTE DE PERSONAL", "valor_unitario": "16380.00"}]


@pytest.fixture(autouse=True)
def hoy_congelado(monkeypatch):  # noqa: ANN001
    monkeypatch.setattr("bovapp.services.preliminares_bovapp.today_lima", lambda: HOY)
    monkeypatch.setattr("bovapp.api.tarifas.today_lima", lambda: HOY)


async def _emisor(sesion, **cambios) -> None:  # noqa: ANN001
    resp = await sesion.put("/api/preliminares/emisor", json={**EMISOR, **cambios})
    assert resp.status_code == 200, resp.text


@pytest.fixture
async def flota(usuario_a) -> list[dict]:  # noqa: ANN001
    """Tres buses con tarifa de S/ 455 y las semanas 29 y 30 trabajadas (lunes a sábado)."""
    buses = [
        await crear_bus(usuario_a, "ABC-123", "abc"),
        await crear_bus(usuario_a, "DEF-456", "def"),
        await crear_bus(usuario_a, "GHI-789", "ghi"),
    ]
    for bus in buses:
        tarifa = await crear_tarifa(usuario_a, bus["id"], "455.00", "2026-07-01")
        dia = date(2026, 7, 13)
        while dia <= date(2026, 7, 25):
            if dia.weekday() < 6:
                await marcar_dia(usuario_a, bus["id"], dia.isoformat(), True, tarifa["id"])
            dia += timedelta(days=1)
    return buses


def _abrir(resp) -> pymupdf.Document:  # noqa: ANN001
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content.startswith(b"%PDF")
    return pymupdf.open(stream=resp.content, filetype="pdf")


def _texto(doc: pymupdf.Document) -> str:
    return "\n".join(p.get_text() for p in doc)


def _sin_espacios(texto: str) -> str:
    return "".join(texto.split())


async def _historial(sesion) -> list[dict]:  # noqa: ANN001
    return (await sesion.get("/api/preliminares")).json()


# ───────────────────────────── ítems escritos a mano ─────────────────────────────


async def test_vista_previa_a_mano_no_guarda_ni_consume_numero(usuario_a):
    await _emisor(usuario_a)
    resp = await usuario_a.post(
        "/api/preliminares/vista-previa", json={"cliente": CLIENTE, "items": ITEMS}
    )
    doc = _abrir(resp)
    disposicion = resp.headers["content-disposition"]
    assert disposicion.startswith("inline")
    assert "preliminar_vista_previa_agricola_de_prueba" in disposicion
    assert resp.headers["cache-control"] == "no-store"
    texto = _texto(doc)
    assert "PRELIMINAR DE FACTURA" in texto
    assert "19,328.40" in texto and "SERVICIO DE TRANSPORTE DE PERSONAL" in texto
    # Sin número: el correlativo todavía no se asignó.
    titulo = doc.metadata.get("title") or ""
    assert "P-S/N" in titulo and "P-0001" not in titulo

    # No guardó la preliminar ni el cliente nuevo.
    assert await _historial(usuario_a) == []
    assert (await usuario_a.get("/api/preliminares/clientes")).json() == []

    # La primera preliminar generada después sigue siendo la P-0001.
    generada = await usuario_a.post(
        "/api/preliminares", json={"cliente": CLIENTE, "items": ITEMS}
    )
    assert generada.status_code == 201, generada.text
    assert generada.json()["numero_texto"] == "P-0001"


async def test_vista_previa_usa_las_condiciones_de_la_solicitud(usuario_a):
    """Contado, detracción forzada y formato "como la factura" llegan al PDF."""
    await _emisor(usuario_a)
    cliente = (await usuario_a.post("/api/preliminares/clientes", json=CLIENTE)).json()
    resp = await usuario_a.post("/api/preliminares/vista-previa", json={
        "cliente_id": cliente["id"],
        "items": [{"descripcion": "VIAJE INTERNO", "valor_unitario": "330.00"}],
        "forma_pago": "contado",
        "detraccion": {"aplica": "si"},
        "formato": "factura_sunat",
        "observacion": "OBSERVACION DE PRUEBA",
    })
    texto = _texto(_abrir(resp))
    # factura_sunat imprime el número en el recuadro: sin número es P-S/N.
    assert "P-S/N" in texto
    assert "Contado" in texto
    assert "OBSERVACION DE PRUEBA" in texto
    assert "389.40" in texto and "38.94" in texto  # detracción forzada con S/ 389.40
    assert await _historial(usuario_a) == []


async def test_vista_previa_falla_igual_que_generar_sin_usar_numero(usuario_a):
    sin_emisor = await usuario_a.post(
        "/api/preliminares/vista-previa", json={"cliente": CLIENTE, "items": ITEMS}
    )
    assert sin_emisor.status_code == 422
    assert "Faltan datos del emisor" in sin_emisor.json()["detail"]

    await _emisor(usuario_a, cuenta_detracciones=None)
    sin_cuenta = await usuario_a.post(
        "/api/preliminares/vista-previa", json={"cliente": CLIENTE, "items": ITEMS}
    )
    assert sin_cuenta.status_code == 422
    assert "cuenta de detracciones" in sin_cuenta.json()["detail"]
    # Sin detracción (monto chico) la cuenta no hace falta.
    chico = await usuario_a.post("/api/preliminares/vista-previa", json={
        "cliente": CLIENTE, "items": [{"descripcion": "X", "valor_unitario": "100"}],
    })
    _abrir(chico)

    invalida = await usuario_a.post("/api/preliminares/vista-previa", json={
        "cliente": CLIENTE, "items": ITEMS, "forma_pago": "contado",
        "fecha_vencimiento": "2026-10-01",
    })
    assert invalida.status_code == 422
    sin_items = await usuario_a.post(
        "/api/preliminares/vista-previa", json={"cliente": CLIENTE, "items": []}
    )
    assert sin_items.status_code == 422
    assert await _historial(usuario_a) == []


# ───────────────────────────── desde el calendario ─────────────────────────────


async def test_vista_previa_desde_el_calendario(usuario_a, flota):
    await _emisor(usuario_a)
    cuerpo = {"cliente": CLIENTE, "tipo": "principales", "semanas": [29, 30], "anio": 2026}
    calculo = (await usuario_a.post(
        "/api/preliminares/desde-calendario", json={**cuerpo, "solo_calculo": True}
    )).json()
    descripcion = calculo["entrada"]["items"][0]["descripcion"]

    resp = await usuario_a.post("/api/preliminares/desde-calendario/vista-previa", json=cuerpo)
    doc = _abrir(resp)
    assert resp.headers["content-disposition"].startswith("inline")
    texto = _sin_espacios(_texto(doc))
    # La misma descripción y los mismos montos que el cálculo.
    assert _sin_espacios(descripcion) in texto
    assert "ABC-123/DEF-456/GHI-789" in texto
    assert "19,328.40" in texto and "1932.84" in texto
    assert "P-S/N" in (doc.metadata.get("title") or "")
    assert await _historial(usuario_a) == []
    assert (await usuario_a.get("/api/preliminares/clientes")).json() == []

    # `solo_calculo` se ignora en la vista previa y no cambia el resultado.
    igual = await usuario_a.post(
        "/api/preliminares/desde-calendario/vista-previa", json={**cuerpo, "solo_calculo": True}
    )
    _abrir(igual)

    generada = await usuario_a.post("/api/preliminares/desde-calendario", json=cuerpo)
    assert generada.status_code == 201, generada.text
    assert generada.json()["numero_texto"] == "P-0001"
    assert generada.json()["descripcion"] == descripcion


async def test_vista_previa_desde_el_calendario_con_monto_y_descripcion(usuario_a, flota):
    await _emisor(usuario_a)
    resp = await usuario_a.post("/api/preliminares/desde-calendario/vista-previa", json={
        "cliente": CLIENTE, "tipo": "principales", "desde": "2026-07-13", "hasta": "2026-07-25",
        "bus_ids": [flota[0]["id"]], "monto": "1000.00",
        "descripcion": "SERVICIO DE TRANSPORTE ESCRITO A MANO",
    })
    texto = _texto(_abrir(resp))
    assert "SERVICIO DE TRANSPORTE ESCRITO A MANO" in texto
    assert "1,180.00" in texto  # 1000 + 18 % de IGV


async def test_vista_previa_internos_excluye_ingresos(usuario_a):
    await _emisor(usuario_a)
    bus = await crear_bus(usuario_a, "ABC-123", "abc")
    propio = await crear_ingreso(usuario_a, bus_id=bus["id"], fecha="2026-07-21",
                                 descripcion="Viaje interno fundo", monto="660")
    privado = await crear_ingreso(usuario_a, bus_id=bus["id"], fecha="2026-07-22",
                                  descripcion="Viaje privado", monto="200")
    cuerpo = {"cliente": CLIENTE, "tipo": "internos", "semanas": [30], "anio": 2026,
              "excluir_ingresos": [privado["id"]]}
    texto = _texto(_abrir(await usuario_a.post(
        "/api/preliminares/desde-calendario/vista-previa", json=cuerpo
    )))
    assert "778.80" in texto  # solo el viaje del cliente: 660 + IGV
    calculo = (await usuario_a.post(
        "/api/preliminares/desde-calendario", json={**cuerpo, "solo_calculo": True}
    )).json()
    assert [i["id"] for i in calculo["calendario"]["ingresos_incluidos"]] == [propio["id"]]


async def test_vista_previa_desde_el_calendario_con_errores(usuario_a, flota):
    sin_emisor = await usuario_a.post("/api/preliminares/desde-calendario/vista-previa", json={
        "cliente": CLIENTE, "tipo": "principales", "semanas": [29, 30], "anio": 2026,
    })
    assert sin_emisor.status_code == 422
    assert "Faltan datos del emisor" in sin_emisor.json()["detail"]

    await _emisor(usuario_a)
    sin_movimientos = await usuario_a.post("/api/preliminares/desde-calendario/vista-previa",
                                           json={"cliente": CLIENTE, "tipo": "internos",
                                                 "semanas": [29, 30], "anio": 2026})
    assert sin_movimientos.status_code == 422
    assert "No hay ingresos extra" in sin_movimientos.json()["detail"]

    no_seguidas = await usuario_a.post("/api/preliminares/desde-calendario/vista-previa",
                                       json={"cliente": CLIENTE, "tipo": "principales",
                                             "semanas": [28, 30], "anio": 2026})
    assert no_seguidas.status_code == 422

    sin_rango = await usuario_a.post("/api/preliminares/desde-calendario/vista-previa",
                                     json={"cliente": CLIENTE, "tipo": "principales"})
    assert sin_rango.status_code == 422
    assert await _historial(usuario_a) == []


# ───────────────────────────── seguridad ─────────────────────────────


async def test_vista_previa_exige_csrf_y_sesion(usuario_a, cliente_anonimo):
    await _emisor(usuario_a)
    cuerpo = {"cliente": CLIENTE, "items": ITEMS}
    assert (await usuario_a.post("/api/preliminares/vista-previa", json=cuerpo, csrf=False)
            ).status_code == 403
    assert (await usuario_a.post(
        "/api/preliminares/desde-calendario/vista-previa",
        json={"cliente": CLIENTE, "tipo": "principales", "semanas": [30]}, csrf=False,
    )).status_code == 403
    assert (await cliente_anonimo.post("/api/preliminares/vista-previa", json=cuerpo)
            ).status_code in (401, 403)


async def test_vista_previa_no_usa_el_cliente_de_otro_usuario(usuario_a, usuario_b):
    await _emisor(usuario_a)
    await _emisor(usuario_b)
    ajeno = (await usuario_b.post("/api/preliminares/clientes", json=CLIENTE)).json()
    resp = await usuario_a.post(
        "/api/preliminares/vista-previa", json={"cliente_id": ajeno["id"], "items": ITEMS}
    )
    assert resp.status_code == 404
