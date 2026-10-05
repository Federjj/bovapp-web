"""Tests de los helpers puros para mover archivos entre Facturas y Documentos.

Origen: el dueño pidió que un escaneo guardado como documento se pueda
cambiar a factura (y al revés) y que pase de un módulo al otro. Los helpers
eligen el nombre del documento que nace de una factura, el nombre de archivo
de la factura que nace de un documento y qué archivos acepta Facturas.
"""
from bovapp.services.reclassify import (
    DOCUMENT_NAME_MAX,
    INVOICE_FILENAME_MAX,
    document_name_from_invoice,
    invoice_display_name,
    invoice_filename_from_document,
    is_invoice_compatible,
)


# ─────────────────── Nombre del documento (Factura → Documento) ───────────────────

def test_nombre_autogenerado_usa_datos_del_comprobante():
    assert (
        document_name_from_invoice(
            "factura_1727461234567.pdf", "GRIFO SAC", "F001", "123", 7
        )
        == "GRIFO SAC F001-123"
    )


def test_nombre_puesto_por_el_usuario_se_respeta():
    assert document_name_from_invoice("SOAT K1R.pdf", "GRIFO SAC", "F001", "123", 7) == "SOAT K1R"


def test_sin_datos_da_comprobante_con_id():
    assert document_name_from_invoice(None, None, None, None, 5) == "Comprobante #5"


def test_nombre_vacio_sin_datos_da_comprobante_con_id():
    assert document_name_from_invoice("", None, None, None, 5) == "Comprobante #5"
    assert document_name_from_invoice(".pdf", "GRIFO SAC", None, None, 5) == "Comprobante #5"


def test_otros_nombres_autogenerados():
    for fname in (
        "IMG_20260927.jpg",
        "image-123456.png",
        "scan_1234567.pdf",
        "escaneo1234567.pdf",
        "COMPROBANTE-9876543.xml",
        "1727461234567.pdf",
    ):
        assert (
            document_name_from_invoice(fname, "GRIFO SAC", "F001", "123", 1)
            == "GRIFO SAC F001-123"
        ), fname


def test_numero_corto_no_se_toma_como_autogenerado():
    # Menos de 6 dígitos: puede ser un nombre real ("factura 2026").
    assert document_name_from_invoice("factura_2026.pdf", "GRIFO SAC", "F001", "1", 1) == "factura_2026"


def test_sin_emisor_usa_comprobante():
    assert document_name_from_invoice("factura_1727461234567.pdf", None, "B002", "45", 3) == "Comprobante B002-45"


def test_salta_las_partes_que_faltan():
    assert document_name_from_invoice("factura_1727461234567.pdf", "GRIFO SAC", "F001", None, 3) == "GRIFO SAC F001"
    assert document_name_from_invoice("factura_1727461234567.pdf", "GRIFO SAC", None, "123", 3) == "GRIFO SAC 123"


def test_limpia_espacios_del_ocr():
    assert (
        document_name_from_invoice("factura_1727461234567.pdf", "  GRIFO\n SAC ", " F001 ", "123", 3)
        == "GRIFO SAC F001-123"
    )


def test_recorta_a_200():
    largo = "A" * 300
    assert len(document_name_from_invoice(f"{largo}.pdf", None, None, None, 1)) == DOCUMENT_NAME_MAX
    assert len(document_name_from_invoice("factura_1727461234567.pdf", largo, "F001", "1", 1)) <= DOCUMENT_NAME_MAX


def test_nombre_con_ruta_y_varios_puntos():
    assert document_name_from_invoice("C:\\fotos\\RT G5S 2026.v2.pdf", None, None, None, 1) == "RT G5S 2026.v2"


# ─────────────────── Nombre de archivo (Documento → Factura) ───────────────────

def test_nombre_de_archivo_de_la_factura():
    assert invoice_filename_from_document("SOAT K1R", "pdf") == "SOAT K1R.pdf"
    assert invoice_filename_from_document("SOAT K1R", ".PDF") == "SOAT K1R.pdf"


def test_nombre_de_archivo_recorta_conservando_la_extension():
    out = invoice_filename_from_document("B" * 300, "pdf")
    assert len(out) == INVOICE_FILENAME_MAX
    assert out.endswith(".pdf")


def test_nombre_de_archivo_sin_extension():
    assert invoice_filename_from_document("SOAT", "") == "SOAT"


# ─────────────────── ¿Se puede pasar a Facturas? ───────────────────

def test_compatibles_con_facturas():
    assert is_invoice_compatible("application/pdf", "soat.pdf") is True
    assert is_invoice_compatible("image/jpeg", "foto.jpg") is True
    assert is_invoice_compatible("application/xml", "F001-123.xml") is True
    assert is_invoice_compatible("text/xml", None) is True
    assert is_invoice_compatible("image/png", None) is True


def test_compatibles_por_extension_si_el_mime_es_generico():
    assert is_invoice_compatible("application/octet-stream", "soat.pdf") is True
    assert is_invoice_compatible(None, "foto.JPEG") is True
    assert is_invoice_compatible("", "foto.heic") is True
    assert is_invoice_compatible(None, "comprobante.xml") is True


def test_no_compatibles_con_facturas():
    docx = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert is_invoice_compatible(docx, "contrato.docx") is False
    assert is_invoice_compatible("application/octet-stream", "contrato.docx") is False
    assert is_invoice_compatible(None, "hoja.xlsx") is False
    assert is_invoice_compatible(None, None) is False
    assert is_invoice_compatible(None, "pdf") is False


# ─────────────────── Nombre visible de una factura (locate) ───────────────────

def test_nombre_visible_de_factura():
    assert invoice_display_name("GRIFO SAC", "F001", "123", "x.pdf") == "GRIFO SAC F001-123"
    assert invoice_display_name(None, "F001", "123", "x.pdf") == "F001-123"
    assert invoice_display_name("GRIFO SAC", None, None, "x.pdf") == "GRIFO SAC"
    assert invoice_display_name(None, None, None, "factura_1.pdf") == "factura_1.pdf"
    assert invoice_display_name(None, None, None, "  ") is None
