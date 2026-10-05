"""Pruebas de aislamiento entre usuarios (multi-tenant) de la API.

El usuario A tiene un bus con tarifa, un día trabajado, un gasto, un ingreso
extra, una factura archivada, un documento con carpeta y un aviso. Se
comprueba que el usuario B, con su propia sesión:
- no ve nada de A en sus listados ni en el calendario, dashboard o sueldo;
- recibe 404 al leer, editar o borrar cualquier recurso de A, y el recurso
  de A queda intacto;
- no puede colgar datos propios de recursos de A (bus, tarifa, carpeta,
  gasto) ni por la API web ni por la confirmación de voz.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest
from ayudas_api_integracion import (
    SesionWeb,
    crear_bus,
    crear_gasto,
    crear_ingreso,
    crear_tarifa,
    dashboard,
    dec,
    marcar_dia,
)
from sqlalchemy import func, select

from bovapp.models import (
    DailyRecord,
    Document,
    DocumentScope,
    Expense,
    ExtraIncome,
    Folder,
    Invoice,
    InvoiceFileKind,
    InvoiceKind,
    MonthlyNote,
    MonthlyRate,
    Notification,
    NotificationKind,
    NotificationSeverity,
    Tarifa,
)
from bovapp.services import object_storage


@pytest.fixture
async def datos_de_a(usuario_a: SesionWeb, db) -> dict[str, int]:  # noqa: ANN001
    """Siembra el negocio completo del usuario A y devuelve los ids."""
    bus = await crear_bus(usuario_a, "AAA-111", "a1")
    tarifa = await crear_tarifa(usuario_a, bus["id"], "500", "2026-03-01")
    registro = await marcar_dia(usuario_a, bus["id"], "2026-03-02", True, tarifa["id"])
    gasto = await crear_gasto(
        usuario_a,
        bus_id=bus["id"],
        fecha="2026-03-02",
        descripcion="Petróleo",
        monto="100.00",
        categoria="combustible",
    )
    ingreso = await crear_ingreso(
        usuario_a, bus_id=bus["id"], fecha="2026-03-03", descripcion="Viaje", monto="80.00"
    )

    carpeta = Folder(user_id=usuario_a.usuario_id, name="Seguros")
    db.add(carpeta)
    await db.flush()
    documento = Document(
        user_id=usuario_a.usuario_id,
        folder_id=carpeta.id,
        name="SOAT a1",
        file_path=f"{usuario_a.usuario_id}/soat.pdf",
        file_mime="application/pdf",
        file_extension="pdf",
        file_size_bytes=1024,
        original_filename="soat.pdf",
        scope=DocumentScope.UN_BUS,
        bus_id=bus["id"],
        fecha_vencimiento=date(2026, 4, 1),
    )
    factura = Invoice(
        user_id=usuario_a.usuario_id,
        file_path=f"{usuario_a.usuario_id}/1.jpg",
        file_mime="image/jpeg",
        file_kind=InvoiceFileKind.IMAGE,
        file_size_bytes=2048,
        original_filename="factura.jpg",
        kind=InvoiceKind.GASTO,
        emisor_ruc="20123456789",
        serie="F001",
        numero="123",
        fecha_factura=date(2026, 3, 2),
        monto_total=Decimal("100.00"),
        guardada=True,
    )
    db.add_all([documento, factura])
    await db.flush()
    aviso = Notification(
        user_id=usuario_a.usuario_id,
        kind=NotificationKind.DOCUMENT_EXPIRING_SOON,
        severity=NotificationSeverity.WARN,
        title="SOAT a1 vence pronto",
        related_document_id=documento.id,
        triggered_at=datetime(2026, 3, 1, 12, 0),
    )
    db.add(aviso)
    await db.commit()
    # Archivos reales en el almacenamiento local de pruebas: así A puede
    # descargarlos y el 404 de B solo puede venir del control de dueño, no de
    # un archivo inexistente.
    await object_storage.put_bytes(
        f"documents/{documento.file_path}", b"%PDF-1.4 SOAT de A", content_type="application/pdf"
    )
    await object_storage.put_bytes(
        f"invoices/{factura.file_path}", b"JPEG factura de A", content_type="image/jpeg"
    )

    return {
        "bus": bus["id"],
        "tarifa": tarifa["id"],
        "registro": registro["id"],
        "gasto": gasto["id"],
        "ingreso": ingreso["id"],
        "carpeta": carpeta.id,
        "documento": documento.id,
        "factura": factura.id,
        "aviso": aviso.id,
    }


@pytest.fixture
async def bus_de_b(usuario_b: SesionWeb) -> dict:
    return await crear_bus(usuario_b, "BBB-222", "b1")


# ─────────────────────────────── Listados ───────────────────────────────

LISTADOS = [
    "/api/buses",
    "/api/tarifas",
    "/api/records",
    "/api/expenses",
    "/api/extra-incomes",
    "/api/invoices",
    "/api/library/documents",
    "/api/library/folders",
    "/api/notifications",
]


@pytest.mark.parametrize("ruta", LISTADOS)
async def test_listados_de_b_no_incluyen_datos_de_a(datos_de_a, usuario_a, usuario_b, ruta):
    propios_de_a = await usuario_a.get(ruta)
    de_b = await usuario_b.get(ruta)

    assert propios_de_a.status_code == 200
    assert len(propios_de_a.json()) >= 1  # A sí ve lo suyo
    assert de_b.status_code == 200
    assert de_b.json() == []


async def test_contador_de_avisos_de_b_no_cuenta_los_de_a(datos_de_a, usuario_a, usuario_b):
    a = await usuario_a.get("/api/notifications/counts")
    b = await usuario_b.get("/api/notifications/counts")

    assert a.json() == {"total": 1, "unread": 1}
    assert b.json() == {"total": 0, "unread": 0}


async def test_listado_filtrado_por_bus_de_a_no_devuelve_nada_a_b(datos_de_a, usuario_b):
    bus_a = datos_de_a["bus"]

    gastos = await usuario_b.get("/api/expenses", params={"bus_ids": str(bus_a)})
    ingresos = await usuario_b.get("/api/extra-incomes", params={"bus_id": bus_a})
    registros = await usuario_b.get("/api/records", params={"bus_id": bus_a})
    tarifas = await usuario_b.get("/api/tarifas", params={"bus_id": bus_a})
    documentos = await usuario_b.get("/api/library/documents", params={"bus_ids": str(bus_a)})

    for resp in (gastos, ingresos, registros, tarifas, documentos):
        assert resp.status_code == 200
        assert resp.json() == []


async def test_dashboard_de_b_no_suma_datos_de_a_ni_filtrando_por_su_bus(
    datos_de_a, usuario_b
):
    sin_filtro = await dashboard(usuario_b, "2026-03-01", "2026-03-31")
    con_bus_de_a = await dashboard(
        usuario_b, "2026-03-01", "2026-03-31", bus_ids=str(datos_de_a["bus"])
    )

    for resumen in (sin_filtro, con_bus_de_a):
        assert resumen["buses"] == []
        assert dec(resumen["totals"]["ganancia_bruta"]) == 0
        assert dec(resumen["totals"]["total_gastos"]) == 0
        assert resumen["expenses_by_category"] == []


async def test_factura_de_movimiento_de_a_no_se_revela_a_b(
    datos_de_a, usuario_a, usuario_b, db
):
    factura = await db.get(Invoice, datos_de_a["factura"])
    factura.expense_id = datos_de_a["gasto"]
    await db.commit()
    params = {"expense_id": datos_de_a["gasto"]}

    de_a = await usuario_a.get("/api/invoices/for-movement", params=params)
    de_b = await usuario_b.get("/api/invoices/for-movement", params=params)

    assert de_a.status_code == 200
    assert de_a.json()["id"] == datos_de_a["factura"]
    assert de_b.status_code == 200
    assert de_b.json() is None


# ─────────────────────────────── Lectura directa ───────────────────────────────

LECTURAS = [
    ("/api/buses/{bus}", {}),
    ("/api/tarifas/{tarifa}", {}),
    ("/api/records/{registro}", {}),
    ("/api/expenses/{gasto}", {}),
    ("/api/extra-incomes/{ingreso}", {}),
    ("/api/invoices/{factura}", {}),
    ("/api/invoices/{factura}/file", {}),
    ("/api/invoices/{factura}/duplicates", {}),
    ("/api/library/documents/{documento}", {}),
    ("/api/library/documents/{documento}/file", {}),
    ("/api/library/documents/{documento}/text", {}),
    ("/api/library/documents/{documento}/preview.pdf", {}),
    ("/api/library/folders/{carpeta}/summary", {}),
    ("/api/calendar", {"bus_id": "{bus}", "year": 2026, "month": 3}),
    ("/api/payroll/week", {"bus_id": "{bus}", "fecha": "2026-03-04"}),
]


@pytest.mark.parametrize(("plantilla", "params"), LECTURAS)
async def test_b_recibe_404_al_leer_recursos_de_a(
    datos_de_a, usuario_a, usuario_b, plantilla, params
):
    ruta = plantilla.format(**datos_de_a)
    params = {k: (v.format(**datos_de_a) if isinstance(v, str) else v) for k, v in params.items()}

    de_a = await usuario_a.get(ruta, params=params)
    de_b = await usuario_b.get(ruta, params=params)

    # La misma ruta sí responde a su dueño (el preview de un PDF da 415 porque
    # no se convierte, pero pasa el control de dueño): el 404 de B viene del
    # aislamiento, no de un recurso o archivo inexistente.
    assert de_a.status_code in (200, 415)
    assert de_b.status_code == 404
    assert b"de A" not in de_b.content


# ─────────────────────────────── Edición ───────────────────────────────

EDICIONES = [
    ("/api/buses/{bus}", {"alias": "robado"}, "alias", "a1"),
    ("/api/tarifas/{tarifa}", {"valor": "1"}, "valor", "500"),
    ("/api/records/{registro}", {"trabajado": False}, "trabajado", True),
    ("/api/expenses/{gasto}", {"monto": "1.00"}, "monto", "100"),
    ("/api/extra-incomes/{ingreso}", {"monto": "1.00"}, "monto", "80"),
    ("/api/invoices/{factura}", {"notes": "tocado por B"}, "notes", None),
    ("/api/library/documents/{documento}", {"name": "robado"}, "name", "SOAT a1"),
]


@pytest.mark.parametrize(("plantilla", "cambio", "campo", "original"), EDICIONES)
async def test_b_recibe_404_al_editar_recursos_de_a_y_no_cambian(
    datos_de_a, usuario_a, usuario_b, plantilla, cambio, campo, original
):
    ruta = plantilla.format(**datos_de_a)

    resp = await usuario_b.patch(ruta, json=cambio)

    assert resp.status_code == 404
    actual = (await usuario_a.get(ruta)).json()[campo]
    if isinstance(original, str) and original.replace(".", "").isdigit():
        assert dec(actual) == dec(original)
    else:
        assert actual == original


async def test_b_no_puede_marcar_como_visto_el_aviso_de_a(datos_de_a, usuario_b, db):
    resp = await usuario_b.post(f"/api/notifications/{datos_de_a['aviso']}/seen")

    assert resp.status_code == 404
    aviso = await db.get(Notification, datos_de_a["aviso"])
    assert aviso.seen_at is None


async def test_b_no_puede_renombrar_la_carpeta_de_a(datos_de_a, usuario_b, db):
    resp = await usuario_b.patch(
        f"/api/library/folders/{datos_de_a['carpeta']}", json={"name": "Robada"}
    )

    assert resp.status_code == 404
    assert (await db.get(Folder, datos_de_a["carpeta"])).name == "Seguros"


# ─────────────────────────────── Borrado ───────────────────────────────

BORRADOS = [
    "/api/buses/{bus}",
    "/api/tarifas/{tarifa}",
    "/api/records/{registro}",
    "/api/expenses/{gasto}",
    "/api/extra-incomes/{ingreso}",
    "/api/invoices/{factura}",
    "/api/library/documents/{documento}",
    "/api/library/folders/{carpeta}",
]


@pytest.mark.parametrize("plantilla", BORRADOS)
async def test_b_recibe_404_al_borrar_recursos_de_a_y_siguen_existiendo(
    datos_de_a, usuario_a, usuario_b, plantilla
):
    ruta = plantilla.format(**datos_de_a)

    resp = await usuario_b.delete(ruta)

    assert resp.status_code == 404
    if "/folders/" in ruta:
        carpetas = (await usuario_a.get("/api/library/folders")).json()
        assert [c["id"] for c in carpetas] == [datos_de_a["carpeta"]]
    else:
        assert (await usuario_a.get(ruta)).status_code == 200


async def test_b_no_puede_borrar_en_cascada_la_carpeta_de_a(datos_de_a, usuario_a, usuario_b):
    resp = await usuario_b.delete(
        f"/api/library/folders/{datos_de_a['carpeta']}", params={"cascade": "true"}
    )

    assert resp.status_code == 404
    documento = await usuario_a.get(f"/api/library/documents/{datos_de_a['documento']}")
    assert documento.status_code == 200
    assert documento.json()["folder_id"] == datos_de_a["carpeta"]


async def test_b_no_puede_descartar_el_aviso_de_a(datos_de_a, usuario_b, db):
    resp = await usuario_b.delete(f"/api/notifications/{datos_de_a['aviso']}")

    assert resp.status_code == 404
    aviso = await db.get(Notification, datos_de_a["aviso"])
    assert aviso.dismissed_at is None


async def test_borrar_la_factura_de_a_con_delete_linked_no_toca_el_gasto_de_a(
    datos_de_a, usuario_a, usuario_b
):
    resp = await usuario_b.delete(
        f"/api/invoices/{datos_de_a['factura']}", params={"delete_linked": "true"}
    )

    assert resp.status_code == 404
    assert (await usuario_a.get(f"/api/expenses/{datos_de_a['gasto']}")).status_code == 200


# ─────────────────── Colgar datos propios de recursos de A ───────────────────


@pytest.mark.parametrize(
    ("metodo", "ruta", "cuerpo"),
    [
        ("post", "/api/tarifas", {"valor": "10", "fecha_inicio": "2026-03-01"}),
        (
            "post",
            "/api/tarifas/change",
            {"nuevo_valor": "10", "fecha_inicio": "2026-03-01", "fecha_fin": None},
        ),
        ("post", "/api/records", {"fecha": "2026-03-05", "trabajado": True}),
        (
            "post",
            "/api/expenses",
            {"fecha": "2026-03-05", "descripcion": "x", "monto": "10"},
        ),
        (
            "post",
            "/api/extra-incomes",
            {"fecha": "2026-03-05", "descripcion": "x", "monto": "10"},
        ),
        ("put", "/api/monthly-rates", {"year": 2026, "month": 3, "valor": "10"}),
        ("put", "/api/monthly-notes", {"year": 2026, "month": 3, "contenido": "x"}),
    ],
)
async def test_b_no_puede_crear_datos_sobre_el_bus_de_a(
    datos_de_a, usuario_a, usuario_b, db, metodo, ruta, cuerpo
):
    cuerpo = {**cuerpo, "bus_id": datos_de_a["bus"]}

    resp = await getattr(usuario_b, metodo)(ruta, json=cuerpo)

    assert resp.status_code == 404
    # Nada quedó guardado en la base: el calendario de A filtra por usuario,
    # así que una fila de B colgada del bus de A no se vería ahí.
    for modelo in (Tarifa, DailyRecord, Expense, ExtraIncome, MonthlyRate, MonthlyNote):
        de_b = await db.execute(
            select(func.count()).select_from(modelo).where(modelo.user_id == usuario_b.usuario_id)
        )
        assert de_b.scalar_one() == 0, modelo.__name__
    tarifas_del_bus = await db.execute(
        select(func.count()).select_from(Tarifa).where(Tarifa.bus_id == datos_de_a["bus"])
    )
    assert tarifas_del_bus.scalar_one() == 1
    # El calendario de A sigue con sus datos originales.
    cal = (
        await usuario_a.get(
            "/api/calendar", params={"bus_id": datos_de_a["bus"], "year": 2026, "month": 3}
        )
    ).json()
    assert cal["totals"]["dias_trabajados"] == 1
    assert dec(cal["totals"]["total_gastos"]) == Decimal("100")
    assert dec(cal["totals"]["extra_incomes_total"]) == Decimal("80")
    assert cal["monthly_note"] is None
    assert cal["monthly_rate"] is None


async def test_b_no_puede_crear_un_dia_propio_con_la_tarifa_de_a(
    datos_de_a, usuario_b, bus_de_b
):
    resp = await usuario_b.post(
        "/api/records",
        json={
            "bus_id": bus_de_b["id"],
            "fecha": "2026-03-05",
            "trabajado": True,
            "tarifa_aplicada_id": datos_de_a["tarifa"],
        },
    )

    assert resp.status_code == 422
    assert (await usuario_b.get("/api/records")).json() == []


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: PATCH /api/records/{id} asigna tarifa_aplicada_id sin validar que la "
        "tarifa sea del usuario y del bus (el POST sí lo valida). B puede apuntar su "
        "día a la tarifa de A y su calendario muestra el valor de A."
    ),
)
async def test_b_no_puede_apuntar_su_dia_a_la_tarifa_de_a_al_editar(
    datos_de_a, usuario_b, bus_de_b
):
    propio = await marcar_dia(usuario_b, bus_de_b["id"], "2026-03-05", True)

    resp = await usuario_b.patch(
        f"/api/records/{propio['id']}", json={"tarifa_aplicada_id": datos_de_a["tarifa"]}
    )

    assert resp.status_code in (404, 422)
    cal = (
        await usuario_b.get(
            "/api/calendar", params={"bus_id": bus_de_b["id"], "year": 2026, "month": 3}
        )
    ).json()
    assert dec(cal["totals"]["ganancia_bruta_tarifa"]) == 0


async def test_b_no_puede_mover_su_gasto_al_bus_de_a(datos_de_a, usuario_b, bus_de_b):
    gasto = await crear_gasto(
        usuario_b, bus_id=bus_de_b["id"], fecha="2026-03-05", descripcion="x", monto="10"
    )

    directo = await usuario_b.patch(
        f"/api/expenses/{gasto['id']}", json={"bus_id": datos_de_a["bus"]}
    )
    compartido = await usuario_b.patch(
        f"/api/expenses/{gasto['id']}",
        json={
            "scope": "varios_buses",
            "buses": [
                {"bus_id": bus_de_b["id"], "monto_parte": "5"},
                {"bus_id": datos_de_a["bus"], "monto_parte": "5"},
            ],
        },
    )

    assert directo.status_code == 404
    assert compartido.status_code == 404
    actual = (await usuario_b.get(f"/api/expenses/{gasto['id']}")).json()
    assert actual["bus_id"] == bus_de_b["id"]
    assert actual["scope"] == "un_bus"
    assert actual["buses"] == []


async def test_b_no_puede_mover_su_ingreso_al_bus_de_a(datos_de_a, usuario_b, bus_de_b):
    ingreso = await crear_ingreso(
        usuario_b, bus_id=bus_de_b["id"], fecha="2026-03-05", descripcion="x", monto="10"
    )

    resp = await usuario_b.patch(
        f"/api/extra-incomes/{ingreso['id']}", json={"bus_id": datos_de_a["bus"]}
    )

    assert resp.status_code == 404
    actual = (await usuario_b.get(f"/api/extra-incomes/{ingreso['id']}")).json()
    assert actual["bus_id"] == bus_de_b["id"]


async def test_b_no_puede_asociar_su_factura_o_documento_a_recursos_de_a(
    datos_de_a, usuario_b, bus_de_b, db
):
    factura_b = Invoice(
        user_id=usuario_b.usuario_id,
        file_path=f"{usuario_b.usuario_id}/9.jpg",
        file_mime="image/jpeg",
        file_kind=InvoiceFileKind.IMAGE,
        file_size_bytes=10,
        original_filename="b.jpg",
        monto_total=Decimal("10.00"),
        guardada=True,
    )
    documento_b = Document(
        user_id=usuario_b.usuario_id,
        name="Licencia B",
        file_path=f"{usuario_b.usuario_id}/lic.pdf",
        file_mime="application/pdf",
        file_extension="pdf",
        file_size_bytes=10,
        original_filename="lic.pdf",
    )
    db.add_all([factura_b, documento_b])
    await db.commit()

    bus_factura = await usuario_b.patch(
        f"/api/invoices/{factura_b.id}", json={"bus_id": datos_de_a["bus"]}
    )
    enlace = await usuario_b.post(
        f"/api/invoices/{factura_b.id}/link-to-expense/{datos_de_a['gasto']}"
    )
    enlace_ingreso = await usuario_b.post(
        f"/api/invoices/{factura_b.id}/link-to-income/{datos_de_a['ingreso']}"
    )
    registro = await usuario_b.post(
        f"/api/invoices/{factura_b.id}/register-as-expense",
        json={"bus_id": datos_de_a["bus"]},
    )
    carpeta = await usuario_b.patch(
        f"/api/library/documents/{documento_b.id}", json={"folder_id": datos_de_a["carpeta"]}
    )
    bus_doc = await usuario_b.patch(
        f"/api/library/documents/{documento_b.id}",
        json={"scope": "un_bus", "bus_id": datos_de_a["bus"]},
    )

    assert bus_factura.status_code == 404
    assert enlace.status_code == 404
    assert enlace_ingreso.status_code == 404
    assert registro.status_code == 400
    assert carpeta.status_code == 404
    assert bus_doc.status_code == 404
    await db.refresh(factura_b)
    await db.refresh(documento_b)
    assert factura_b.bus_id is None
    assert factura_b.expense_id is None
    assert factura_b.extra_income_id is None
    assert documento_b.folder_id is None
    assert documento_b.bus_id is None
    total_gastos = (await db.execute(select(func.count()).select_from(Expense))).scalar_one()
    assert total_gastos == 1  # solo el gasto original de A


async def test_confirmacion_de_voz_de_b_no_resuelve_el_bus_de_a(
    datos_de_a, usuario_b, bus_de_b, db
):
    resp = await usuario_b.post(
        "/api/voice/confirm",
        json={
            "tool_name": "register_expense",
            "args": {
                "bus_id": datos_de_a["bus"],
                "fecha": "2026-03-05",
                "descripcion": "Llanta",
                "monto": 300,
                "categoria": "llantas",
                "scope": "un_bus",
            },
        },
    )

    assert resp.status_code == 422
    gastos_bus_a = (
        await db.execute(select(Expense).where(Expense.bus_id == datos_de_a["bus"]))
    ).scalars().all()
    assert [g.id for g in gastos_bus_a] == [datos_de_a["gasto"]]
