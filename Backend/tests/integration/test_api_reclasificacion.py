"""Pruebas de integración: mover un archivo entre Documentos y Facturas.

Cubre, contra la app real (SQLite en memoria o PostgreSQL con
`BOVAPP_TEST_DATABASE_URL`), el flujo de reclasificación:

- Documento -> Factura -> Documento conserva nombre (aunque tenga "/"),
  fecha de vencimiento, carpeta y buses asociados.
- "Ya está en Facturas": sin `remove_source` no se toca nada; con
  `remove_source=true` el documento se quita y sus datos quedan guardados en la
  factura existente para restaurarlos después.
- Una segunda llamada sobre el mismo documento responde 404 (ya se movió).
- Un usuario no puede mover documentos ni facturas de otro.

El OCR (`analyze_invoice`) y la detección automática de vencimientos se
reemplazan por dobles: estas pruebas nunca llaman a un servicio externo.
"""
from __future__ import annotations

from typing import Any

import pymupdf
import pytest
from ayudas_api_integracion import SesionWeb, crear_bus
from sqlalchemy import select

from bovapp.models import Invoice


@pytest.fixture(autouse=True)
def sin_ia(monkeypatch: pytest.MonkeyPatch) -> None:
    """OCR vacío y sin extracción de vencimientos en segundo plano."""

    async def _ocr_vacio(**_kw: Any) -> dict[str, Any]:
        return {}

    monkeypatch.setattr("bovapp.api.invoices.analyze_invoice", _ocr_vacio)
    monkeypatch.setattr("bovapp.api.library.schedule_expiry_extraction", lambda *_a, **_k: None)


def pdf_con_texto(texto: str) -> bytes:
    """PDF válido de una página; el texto cambia el hash del archivo."""
    doc = pymupdf.open()
    pagina = doc.new_page()
    pagina.insert_text((72, 72), texto)
    contenido = doc.tobytes()
    doc.close()
    return contenido


async def subir_documento(
    sesion: SesionWeb, nombre: str, contenido: bytes, **form: Any
) -> dict[str, Any]:
    resp = await sesion.post(
        "/api/library/documents",
        data={"name": nombre, **{k: str(v) for k, v in form.items()}},
        files={"file": ("archivo.pdf", contenido, "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def crear_carpeta(sesion: SesionWeb, nombre: str) -> int:
    resp = await sesion.post("/api/library/folders", json={"name": nombre})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def test_ida_y_vuelta_conserva_nombre_vencimiento_carpeta_y_buses(usuario_a, db) -> None:
    bus1 = await crear_bus(usuario_a, "K1R-417", "k1r")
    bus2 = await crear_bus(usuario_a, "P2R-732", "p2r")
    carpeta = await crear_carpeta(usuario_a, "SOAT")
    doc = await subir_documento(usuario_a, "RT 15/03/2026", pdf_con_texto("revision tecnica"))
    resp = await usuario_a.patch(
        f"/api/library/documents/{doc['id']}",
        json={
            "fecha_vencimiento": "2026-12-01",
            "folder_id": carpeta,
            "scope": "varios_buses",
            "bus_ids": [bus1["id"], bus2["id"]],
        },
    )
    assert resp.status_code == 200, resp.text

    ida = await usuario_a.post(f"/api/invoices/from-document/{doc['id']}")
    assert ida.status_code == 201, ida.text
    factura = ida.json()["invoice"]
    assert factura is not None and ida.json()["source_document_id"] == doc["id"]
    assert "/" not in factura["original_filename"]
    assert (await usuario_a.get(f"/api/library/documents/{doc['id']}")).status_code == 404

    guardada = (
        await db.execute(select(Invoice).where(Invoice.id == factura["id"]))
    ).scalar_one()
    meta = guardada.raw_extracted["_from_document"]
    assert meta["name"] == "RT 15/03/2026"
    assert meta["fecha_vencimiento"] == "2026-12-01"
    assert meta["folder_id"] == carpeta
    assert meta["scope"] == "varios_buses"
    assert sorted(meta["bus_ids"]) == sorted([bus1["id"], bus2["id"]])

    vuelta = await usuario_a.post(f"/api/library/documents/from-invoice/{factura['id']}", json={})
    assert vuelta.status_code == 201, vuelta.text
    nuevo = vuelta.json()["document"]
    assert nuevo["name"] == "RT 15/03/2026"
    assert nuevo["fecha_vencimiento"] == "2026-12-01"
    assert nuevo["folder_id"] == carpeta
    assert nuevo["scope"] == "varios_buses"
    assert sorted(b["bus_id"] for b in nuevo["buses"]) == sorted([bus1["id"], bus2["id"]])
    assert (await usuario_a.get(f"/api/invoices/{factura['id']}")).status_code == 404


async def test_mover_dos_veces_el_mismo_documento_responde_404(usuario_a) -> None:
    doc = await subir_documento(usuario_a, "Contrato", pdf_con_texto("contrato"))
    primera = await usuario_a.post(f"/api/invoices/from-document/{doc['id']}")
    assert primera.status_code == 201, primera.text
    segunda = await usuario_a.post(f"/api/invoices/from-document/{doc['id']}")
    assert segunda.status_code == 404


async def test_duplicado_sin_remove_source_no_toca_nada(usuario_a) -> None:
    contenido = pdf_con_texto("soat duplicado")
    original = await subir_documento(usuario_a, "SOAT original", contenido)
    assert (await usuario_a.post(f"/api/invoices/from-document/{original['id']}")).status_code == 201

    copia = await subir_documento(usuario_a, "SOAT copia", contenido)
    resp = await usuario_a.post(f"/api/invoices/from-document/{copia['id']}")
    assert resp.status_code == 201, resp.text
    assert resp.json()["invoice"] is None
    assert resp.json()["duplicate_of"] is not None
    assert (await usuario_a.get(f"/api/library/documents/{copia['id']}")).status_code == 200


async def test_quitar_duplicado_guarda_sus_datos_en_la_factura_existente(usuario_a, db) -> None:
    contenido = pdf_con_texto("soat del k1r")
    # La factura existente nació de un documento SIN vencimiento ni carpeta.
    primero = await subir_documento(usuario_a, "Comprobante", contenido)
    ida = await usuario_a.post(f"/api/invoices/from-document/{primero['id']}")
    factura_id = ida.json()["invoice"]["id"]
    # Se limpia lo que guardó ese primer movimiento, como una factura subida
    # directo a Facturas (sin metadatos de documento).
    guardada = (await db.execute(select(Invoice).where(Invoice.id == factura_id))).scalar_one()
    guardada.raw_extracted = {}
    await db.commit()

    carpeta = await crear_carpeta(usuario_a, "Vencimientos")
    copia = await subir_documento(
        usuario_a, "SOAT K1R", contenido, fecha_vencimiento="2026-11-10", folder_id=carpeta
    )
    resp = await usuario_a.post(f"/api/invoices/from-document/{copia['id']}?remove_source=true")
    assert resp.status_code == 201, resp.text
    assert resp.json()["invoice"]["id"] == factura_id
    assert (await usuario_a.get(f"/api/library/documents/{copia['id']}")).status_code == 404

    db.expire_all()
    guardada = (await db.execute(select(Invoice).where(Invoice.id == factura_id))).scalar_one()
    meta = guardada.raw_extracted["_from_document"]
    assert meta["name"] == "SOAT K1R"
    assert meta["fecha_vencimiento"] == "2026-11-10"
    assert meta["folder_id"] == carpeta

    vuelta = await usuario_a.post(f"/api/library/documents/from-invoice/{factura_id}", json={})
    assert vuelta.status_code == 201, vuelta.text
    nuevo = vuelta.json()["document"]
    assert nuevo["name"] == "SOAT K1R"
    assert nuevo["fecha_vencimiento"] == "2026-11-10"
    assert nuevo["folder_id"] == carpeta


async def test_quitar_duplicado_no_pisa_los_datos_que_ya_tenia_la_factura(usuario_a, db) -> None:
    contenido = pdf_con_texto("revision tecnica p2r")
    primero = await subir_documento(
        usuario_a, "RT original", contenido, fecha_vencimiento="2027-01-01"
    )
    ida = await usuario_a.post(f"/api/invoices/from-document/{primero['id']}")
    factura_id = ida.json()["invoice"]["id"]

    copia = await subir_documento(usuario_a, "RT copia", contenido, fecha_vencimiento="2026-05-05")
    resp = await usuario_a.post(f"/api/invoices/from-document/{copia['id']}?remove_source=true")
    assert resp.status_code == 201, resp.text

    db.expire_all()
    guardada = (await db.execute(select(Invoice).where(Invoice.id == factura_id))).scalar_one()
    meta = guardada.raw_extracted["_from_document"]
    assert meta["name"] == "RT original"
    assert meta["fecha_vencimiento"] == "2027-01-01"


async def test_otro_usuario_no_puede_mover_documentos_ni_facturas_ajenas(usuario_a, usuario_b) -> None:
    doc = await subir_documento(usuario_a, "Licencia", pdf_con_texto("licencia de funcionamiento"))
    assert (await usuario_b.post(f"/api/invoices/from-document/{doc['id']}")).status_code == 404

    ida = await usuario_a.post(f"/api/invoices/from-document/{doc['id']}")
    factura_id = ida.json()["invoice"]["id"]
    resp = await usuario_b.post(f"/api/library/documents/from-invoice/{factura_id}", json={})
    assert resp.status_code == 404
    # La factura sigue siendo de A y sigue en Facturas.
    assert (await usuario_a.get(f"/api/invoices/{factura_id}")).status_code == 200
