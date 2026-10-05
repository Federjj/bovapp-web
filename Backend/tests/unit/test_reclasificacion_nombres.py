"""Casos adicionales de los nombres al mover archivos entre Documentos y Facturas
(services/reclassify.py), con barras "/" y "\\" en los nombres.

Complementa tests/unit/test_reclassify.py, que no cubre:
  - `invoice_filename_from_document` con "/" o "\\" en el nombre del documento
    (se cambian por "-" para que no se lean como carpetas: "RT 15/03/2026"
    terminaría llamándose "2026").
  - El viaje de ida y vuelta Documento → Factura → Documento con esas barras.
  - Rutas con carpetas (con dígitos o con puntos) al detectar nombres
    autogenerados y al decidir si un archivo se puede pasar a Facturas.
  - Nombre vacío o solo espacios al crear el nombre de archivo.
"""
from __future__ import annotations

import pytest

from bovapp.services.reclassify import (
    INVOICE_FILENAME_MAX,
    document_name_from_invoice,
    invoice_filename_from_document,
    is_invoice_compatible,
)


# ─────────────────── Documento → Factura: barras en el nombre ───────────────────


def test_barras_de_una_fecha_se_cambian_por_guiones():
    assert invoice_filename_from_document("RT 15/03/2026", "pdf") == "RT 15-03-2026.pdf"


def test_barras_invertidas_se_cambian_por_guiones():
    assert invoice_filename_from_document("SOAT\\K1R\\2026", "pdf") == "SOAT-K1R-2026.pdf"


def test_barras_mezcladas():
    assert invoice_filename_from_document("Póliza 01/2026 \\ P2R", "PDF") == "Póliza 01-2026 - P2R.pdf"


@pytest.mark.parametrize("nombre", ["", "   ", None])
def test_nombre_vacio_se_llama_documento(nombre):
    assert invoice_filename_from_document(nombre, "pdf") == "documento.pdf"


def test_nombre_largo_con_barras_se_recorta_conservando_la_extension():
    salida = invoice_filename_from_document("RT 15/03/2026 " * 40, "jpeg")
    assert len(salida) <= INVOICE_FILENAME_MAX
    assert salida.endswith(".jpeg")
    assert "/" not in salida and "\\" not in salida


# ─────────────────── Ida y vuelta Documento → Factura → Documento ───────────────────


@pytest.mark.parametrize(
    "nombre, esperado",
    [
        ("RT 15/03/2026", "RT 15-03-2026"),
        ("SOAT\\K1R", "SOAT-K1R"),
        ("Contrato 2026/2027 v1.2", "Contrato 2026-2027 v1.2"),
        ("SOAT K1R", "SOAT K1R"),
    ],
)
def test_ida_y_vuelta_conserva_el_nombre_salvo_las_barras(nombre, esperado):
    archivo = invoice_filename_from_document(nombre, "pdf")
    assert document_name_from_invoice(archivo, "GRIFO SAC", "F001", "123", 1) == esperado


def test_sin_el_reemplazo_la_fecha_se_perderia():
    # Motivo del reemplazo: un nombre de archivo con barras se lee como ruta
    # y del documento solo quedaría la última parte.
    assert document_name_from_invoice("RT 15/03/2026.pdf", None, None, None, 1) == "2026"


# ─────────────────── Factura → Documento: rutas con carpetas ───────────────────


@pytest.mark.parametrize(
    "archivo",
    [
        "fotos/2026/factura_1727461234567.pdf",
        "C:\\scans\\IMG_20260927123456.jpg",
        "descargas\\2026/scan-1234567.pdf",
    ],
)
def test_nombre_autogenerado_dentro_de_carpetas_se_reemplaza(archivo):
    assert document_name_from_invoice(archivo, "GRIFO SAC", "F001", "123", 1) == "GRIFO SAC F001-123"


@pytest.mark.parametrize(
    "archivo, esperado",
    [
        ("a/b/SOAT K1R.pdf", "SOAT K1R"),
        ("C:\\x/y\\RT P2R.jpg", "RT P2R"),
        ("carpeta.v2/Contrato.pdf", "Contrato"),
    ],
)
def test_nombre_del_usuario_dentro_de_carpetas_se_respeta(archivo, esperado):
    assert document_name_from_invoice(archivo, "GRIFO SAC", "F001", "123", 1) == esperado


@pytest.mark.parametrize("archivo", ["carpeta/", "carpeta\\", "carpeta/.pdf"])
def test_ruta_sin_nombre_de_archivo_usa_los_datos_del_comprobante(archivo):
    assert document_name_from_invoice(archivo, "GRIFO SAC", "F001", "123", 1) == "GRIFO SAC F001-123"
    assert document_name_from_invoice(archivo, None, None, None, 4) == "Comprobante #4"


# ─────────────────── ¿Se puede pasar a Facturas? (rutas) ───────────────────


@pytest.mark.parametrize(
    "archivo",
    ["docs/foto.JPG", "C:\\docs\\soat.pdf", "a\\b/F001-123.xml", "fotos.2026/recibo.heic"],
)
def test_extension_compatible_al_final_de_una_ruta(archivo):
    assert is_invoice_compatible("application/octet-stream", archivo) is True


@pytest.mark.parametrize(
    "archivo",
    ["carpeta.pdf/contrato", "C:\\docs.xml\\hoja.xlsx", "fotos.jpg\\", "a/b/.pdf"],
)
def test_extension_en_la_carpeta_no_cuenta(archivo):
    assert is_invoice_compatible("application/octet-stream", archivo) is False
