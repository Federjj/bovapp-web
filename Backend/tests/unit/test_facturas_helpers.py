"""Pruebas de los helpers de facturas (services/invoices.py y api/invoices.py), sin LLM.

Cubre:
  - `_file_kind_from_mime`: imagen / PDF / XML según MIME o, si el MIME es
    genérico, según la extensión; lo demás se rechaza.
  - `_analyze_xml` (y `analyze_invoice` para XML): lectura directa de un XML
    UBL 2.1 de SUNAT sintético y mínimo (serie, número, fecha, emisor,
    receptor, total, moneda, líneas), BOM, codificación latin-1 y XML roto.
  - `_parse_vision_json` y `_normalize_extracted`: limpieza de lo que devuelve
    el modelo de visión (RUC, fechas peruanas, montos con "S/", moneda...).
  - `_default_categoria_from_raw`: categoría de gasto sugerida por el OCR.
  - `_apply_extracted_to_invoice` (api/invoices.py): vuelca los datos
    extraídos en una `Invoice` en memoria.
  - `register_invoice_as_expense` y `register_invoice_as_income`: valores por
    defecto, vínculo con la factura y validaciones (bus ajeno, doble registro,
    reparto, montos), con una sesión falsa en memoria.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from bovapp.api.invoices import _apply_extracted_to_invoice
from bovapp.models import (
    Bus,
    Expense,
    ExpenseBus,
    ExpenseCategory,
    ExpenseScope,
    ExtraIncome,
    Invoice,
    InvoiceKind,
)
from bovapp.services.invoices import (
    InvoiceProcessingError,
    _analyze_xml,
    _default_categoria_from_raw,
    _file_kind_from_mime,
    _normalize_extracted,
    _parse_vision_json,
    analyze_invoice,
    register_invoice_as_expense,
    register_invoice_as_income,
)

USUARIO = UUID("00000000-0000-4000-8000-0000000000ee")
OTRO_USUARIO = UUID("00000000-0000-4000-8000-0000000000ef")


# ─────────────────────────── tipo de archivo ───────────────────────────


@pytest.mark.parametrize(
    "mime, nombre, esperado",
    [
        ("image/jpeg", "", "image"),
        ("image/heic", "foto", "image"),
        ("IMAGE/PNG", "", "image"),
        ("application/pdf", "", "pdf"),
        ("application/xml", "", "xml"),
        ("text/xml", "", "xml"),
        # MIME genérico o vacío: decide la extensión.
        ("application/octet-stream", "factura.PDF", "pdf"),
        ("application/octet-stream", "F001-123.xml", "xml"),
        ("", "foto.JPEG", "image"),
        (None, "captura.webp", "image"),
        ("", "scan.heif", "image"),
    ],
)
def test_tipo_de_archivo_por_mime_o_extension(mime, nombre, esperado):
    assert _file_kind_from_mime(mime, nombre) == esperado


@pytest.mark.parametrize(
    "mime, nombre",
    [
        ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "contrato.docx"),
        ("application/octet-stream", "hoja.xlsx"),
        ("text/plain", "notas.txt"),
        ("", ""),
        (None, "sin_extension"),
    ],
)
def test_tipos_no_soportados_se_rechazan(mime, nombre):
    with pytest.raises(InvoiceProcessingError):
        _file_kind_from_mime(mime, nombre)


# ─────────────────────────── XML UBL de SUNAT ───────────────────────────

_NS = (
    'xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" '
    'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"'
)


def _linea(n: int, descripcion: str, cantidad: str, monto: str) -> str:
    return f"""
  <cac:InvoiceLine>
    <cbc:ID>{n}</cbc:ID>
    <cbc:InvoicedQuantity unitCode="GLL">{cantidad}</cbc:InvoicedQuantity>
    <cbc:LineExtensionAmount currencyID="PEN">{monto}</cbc:LineExtensionAmount>
    <cac:Item><cbc:Description>{descripcion}</cbc:Description></cac:Item>
  </cac:InvoiceLine>"""


def _factura_xml(
    *,
    id_="F001-00000123",
    fecha="2026-09-15",
    emisor="GRIFO EL SOL S.A.C.",
    ruc_emisor="20512345678",
    ruc_receptor="20600000001",
    total="500.00",
    moneda="PEN",
    lineas: str | None = None,
    encoding="UTF-8",
) -> str:
    if lineas is None:
        lineas = _linea(1, "DIESEL B5 S50", "31.25", "423.73")
    return f"""<?xml version="1.0" encoding="{encoding}"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2" {_NS}>
  <cbc:UBLVersionID>2.1</cbc:UBLVersionID>
  <cbc:ID>{id_}</cbc:ID>
  <cbc:IssueDate>{fecha}</cbc:IssueDate>
  <cbc:InvoiceTypeCode listID="0101">01</cbc:InvoiceTypeCode>
  <cac:Signature><cbc:ID>SIGN-XYZ</cbc:ID></cac:Signature>
  <cac:AccountingSupplierParty>
    <cac:Party>
      <cac:PartyIdentification><cbc:ID schemeID="6">{ruc_emisor}</cbc:ID></cac:PartyIdentification>
      <cac:PartyLegalEntity><cbc:RegistrationName>{emisor}</cbc:RegistrationName></cac:PartyLegalEntity>
    </cac:Party>
  </cac:AccountingSupplierParty>
  <cac:AccountingCustomerParty>
    <cac:Party>
      <cac:PartyIdentification><cbc:ID schemeID="6">{ruc_receptor}</cbc:ID></cac:PartyIdentification>
      <cac:PartyLegalEntity><cbc:RegistrationName>TRANSPORTES DEMO E.I.R.L.</cbc:RegistrationName></cac:PartyLegalEntity>
    </cac:Party>
  </cac:AccountingCustomerParty>
  <cac:LegalMonetaryTotal>
    <cbc:LineExtensionAmount currencyID="{moneda}">423.73</cbc:LineExtensionAmount>
    <cbc:PayableAmount currencyID="{moneda}">{total}</cbc:PayableAmount>
  </cac:LegalMonetaryTotal>{lineas}
</Invoice>
"""


def test_xml_de_factura_extrae_los_datos_del_comprobante():
    res = _analyze_xml(_factura_xml().encode("utf-8"))
    assert res["serie"] == "F001"
    assert res["numero"] == "00000123"
    assert res["fecha_factura"] == "2026-09-15"
    assert res["emisor_razon_social"] == "GRIFO EL SOL S.A.C."
    assert res["emisor_ruc"] == "20512345678"
    assert res["receptor_ruc"] == "20600000001"
    assert res["monto_total"] == 500.0
    assert res["moneda"] == "PEN"
    assert res["descripcion"] == "DIESEL B5 S50"
    assert res["items"] == [{"descripcion": "DIESEL B5 S50", "cantidad": "31.25", "monto": 423.73}]
    # El XML se lee desde el punto de vista del emisor: gasto o ingreso lo decide el caller.
    assert res["kind"] == "indeterminado"
    assert res["confidence"] == 1.0
    assert res["sugerencia_categoria"] is None


def test_xml_usa_el_id_del_comprobante_y_no_el_de_la_firma():
    res = _analyze_xml(_factura_xml(id_="B002-45").encode("utf-8"))
    assert (res["serie"], res["numero"]) == ("B002", "45")


def test_xml_en_dolares_respeta_la_moneda():
    res = _analyze_xml(_factura_xml(total="120.50", moneda="USD").encode("utf-8"))
    assert res["moneda"] == "USD"
    assert res["monto_total"] == 120.5


def test_xml_descripcion_resume_las_tres_primeras_lineas_con_texto():
    lineas = (
        _linea(1, "DIESEL B5", "10", "100")
        + _linea(2, "", "1", "5")
        + _linea(3, "LUBRICANTE", "1", "50")
        + _linea(4, "FILTRO", "1", "40")
        + _linea(5, "LAVADO", "1", "20")
    )
    res = _analyze_xml(_factura_xml(lineas=lineas).encode("utf-8"))
    assert res["descripcion"] == "DIESEL B5; LUBRICANTE; FILTRO"
    assert len(res["items"]) == 5


def test_xml_sin_lineas_no_tiene_descripcion():
    res = _analyze_xml(_factura_xml(lineas="").encode("utf-8"))
    assert res["items"] == []
    assert res["descripcion"] is None


def test_xml_con_fecha_o_total_ilegibles_los_deja_vacios():
    res = _analyze_xml(_factura_xml(fecha="15/09/2026", total="quinientos").encode("utf-8"))
    assert res["fecha_factura"] is None
    assert res["monto_total"] is None
    # El resto del comprobante se sigue leyendo.
    assert res["emisor_ruc"] == "20512345678"


def test_xml_con_bom_utf8_se_lee():
    res = _analyze_xml(b"\xef\xbb\xbf" + _factura_xml().encode("utf-8"))
    assert res["serie"] == "F001"


def test_xml_en_latin1_conserva_la_enie():
    xml = _factura_xml(emisor="PEÑA & CÍA S.A.C.".replace("&", "&amp;"), encoding="ISO-8859-1")
    res = _analyze_xml(xml.encode("latin-1"))
    assert res["emisor_razon_social"] == "PEÑA & CÍA S.A.C."


@pytest.mark.parametrize("contenido", [b"", b"<Invoice><cbc:ID>", b"no es xml"])
def test_xml_roto_lanza_error_de_procesamiento(contenido):
    with pytest.raises(InvoiceProcessingError):
        _analyze_xml(contenido)


async def test_analyze_invoice_despacha_xml_por_extension_sin_llm():
    res = await analyze_invoice(
        content=_factura_xml().encode("utf-8"),
        mime="application/octet-stream",
        filename="20512345678-01-F001-00000123.XML",
    )
    assert res["serie"] == "F001"
    assert res["monto_total"] == 500.0


def _nota_xml(raiz: str, total_tag: str, linea_tag: str, cantidad_tag: str) -> bytes:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<{raiz} xmlns="urn:oasis:names:specification:ubl:schema:xsd:{raiz}-2" {_NS}>
  <cbc:ID>FC01-00000007</cbc:ID>
  <cbc:IssueDate>2026-09-20</cbc:IssueDate>
  <cac:AccountingSupplierParty><cac:Party>
    <cac:PartyIdentification><cbc:ID schemeID="6">20512345678</cbc:ID></cac:PartyIdentification>
    <cac:PartyLegalEntity><cbc:RegistrationName>GRIFO EL SOL S.A.C.</cbc:RegistrationName></cac:PartyLegalEntity>
  </cac:Party></cac:AccountingSupplierParty>
  <cac:{total_tag}>
    <cbc:PayableAmount currencyID="PEN">59.00</cbc:PayableAmount>
  </cac:{total_tag}>
  <cac:{linea_tag}>
    <cbc:ID>1</cbc:ID>
    <cbc:{cantidad_tag} unitCode="NIU">1</cbc:{cantidad_tag}>
    <cbc:LineExtensionAmount currencyID="PEN">50.00</cbc:LineExtensionAmount>
    <cac:Item><cbc:Description>AJUSTE POR PRECIO</cbc:Description></cac:Item>
  </cac:{linea_tag}>
</{raiz}>
""".encode("utf-8")


def test_nota_de_credito_lee_serie_y_total():
    res = _analyze_xml(_nota_xml("CreditNote", "LegalMonetaryTotal", "CreditNoteLine", "CreditedQuantity"))
    assert (res["serie"], res["numero"]) == ("FC01", "00000007")
    assert res["monto_total"] == 59.0


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: _analyze_xml dice soportar Nota de Crédito (07) pero solo recorre "
        "cac:InvoiceLine; las líneas de una nota de crédito son cac:CreditNoteLine, "
        "así que items queda vacío y la descripción en None."
    ),
)
def test_nota_de_credito_lee_sus_lineas():
    res = _analyze_xml(_nota_xml("CreditNote", "LegalMonetaryTotal", "CreditNoteLine", "CreditedQuantity"))
    assert res["descripcion"] == "AJUSTE POR PRECIO"
    assert len(res["items"]) == 1


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: _analyze_xml dice soportar Nota de Débito (08) pero busca el total "
        "solo en cac:LegalMonetaryTotal; en UBL 2.1 la nota de débito lo trae en "
        "cac:RequestedMonetaryTotal, así que monto_total queda en None."
    ),
)
def test_nota_de_debito_lee_el_total():
    res = _analyze_xml(_nota_xml("DebitNote", "RequestedMonetaryTotal", "DebitNoteLine", "DebitedQuantity"))
    assert res["monto_total"] == 59.0


# ─────────────────────────── JSON del modelo de visión ───────────────────────────


def test_json_de_vision_con_bloque_markdown():
    raw = '```json\n{"kind": "gasto", "monto_total": 150, "emisor_ruc": "20512345678"}\n```'
    res = _parse_vision_json(raw)
    assert res["kind"] == "gasto"
    assert res["monto_total"] == 150.0
    assert res["emisor_ruc"] == "20512345678"


@pytest.mark.parametrize("raw", ["", "no es json", "[1, 2, 3]", '"texto"'])
def test_json_de_vision_vacio_invalido_o_no_objeto_se_rechaza(raw):
    with pytest.raises(InvoiceProcessingError):
        _parse_vision_json(raw)


@pytest.mark.parametrize(
    "entrada, esperado",
    [("GASTO", "gasto"), ("Ingreso", "ingreso"), ("compra", "indeterminado"), (None, "indeterminado")],
)
def test_normaliza_el_tipo_de_comprobante(entrada, esperado):
    assert _normalize_extracted({"kind": entrada})["kind"] == esperado


@pytest.mark.parametrize(
    "entrada, esperado",
    [
        ("20512345678", "20512345678"),
        ("RUC: 20-51234567-8", "20512345678"),
        (" 20512345678 ", "20512345678"),
        (20512345678, "20512345678"),
        ("2051234567", None),  # 10 dígitos
        ("205123456789", None),  # 12 dígitos
        ("", None),
    ],
)
def test_ruc_queda_con_11_digitos_o_vacio(entrada, esperado):
    assert _normalize_extracted({"emisor_ruc": entrada})["emisor_ruc"] == esperado


@pytest.mark.parametrize(
    "entrada, esperado",
    [
        ("2026-05-21", "2026-05-21"),
        ("21/05/2026", "2026-05-21"),
        ("21-05-2026", "2026-05-21"),
        ("5/6/2026", "2026-06-05"),  # día/mes peruano, no mes/día
        ("21/05/26", "2026-05-21"),
        ("31/02/2026", None),
        ("mayo 2026", None),
        ("2026-02-30", None),
    ],
)
def test_fecha_de_factura_en_formatos_peruanos(entrada, esperado):
    assert _normalize_extracted({"fecha_factura": entrada})["fecha_factura"] == esperado


@pytest.mark.parametrize(
    "entrada, esperado",
    [
        (1234.56, 1234.56),
        ("1234.56", 1234.56),
        ("S/ 1,234.50", 1234.5),
        ("S/1,234.50", 1234.5),
        ("PEN 80.00", 80.0),
        ("", None),
        (None, None),
        ("sin monto", None),
    ],
)
def test_monto_total_se_limpia_de_simbolos_y_separadores(entrada, esperado):
    assert _normalize_extracted({"monto_total": entrada})["monto_total"] == esperado


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: _normalize_extracted quita 'S/' pero conserva el punto de 'S/.' "
        "(notación tradicional peruana), queda '.150.00' y el monto se pierde (None)."
    ),
)
def test_monto_con_simbolo_tradicional_s_punto():
    assert _normalize_extracted({"monto_total": "S/. 150.00"})["monto_total"] == 150.0


@pytest.mark.parametrize(
    "entrada, esperado", [("usd", "USD"), (" eur ", "EUR"), ("PEN", "PEN"), ("soles", "PEN"), (None, "PEN")]
)
def test_moneda_desconocida_cae_a_soles(entrada, esperado):
    assert _normalize_extracted({"moneda": entrada})["moneda"] == esperado


def test_textos_vacios_quedan_en_none_y_se_recortan_espacios():
    res = _normalize_extracted({"serie": "  F001 ", "numero": "", "descripcion": "   ", "notas_ocr": None})
    assert res["serie"] == "F001"
    assert res["numero"] is None
    assert res["descripcion"] is None
    assert res["notas_ocr"] is None


def test_items_que_no_son_lista_se_descartan_y_raw_text_se_recorta():
    res = _normalize_extracted({"items": "una línea", "raw_text": "x" * 6000})
    assert res["items"] == []
    assert len(res["raw_text"]) == 5000


# ─────────────────────────── categoría por defecto ───────────────────────────


@pytest.mark.parametrize(
    "raw, esperada",
    [
        (None, ExpenseCategory.OTRO),
        ({}, ExpenseCategory.OTRO),
        ({"sugerencia_categoria": None}, ExpenseCategory.OTRO),
        ({"sugerencia_categoria": ""}, ExpenseCategory.OTRO),
        ({"sugerencia_categoria": "combustible"}, ExpenseCategory.COMBUSTIBLE),
        ({"sugerencia_categoria": " Peaje "}, ExpenseCategory.PEAJE),
        ({"sugerencia_categoria": "SOAT_SEGURO"}, ExpenseCategory.SOAT_SEGURO),
        ({"sugerencia_categoria": "llantas"}, ExpenseCategory.LLANTAS),
        ({"sugerencia_categoria": "papelería"}, ExpenseCategory.OTRO),
    ],
)
def test_categoria_sugerida_por_el_ocr(raw, esperada):
    assert _default_categoria_from_raw(raw) == esperada


# ─────────────────────────── aplicar lo extraído a la factura ───────────────────────────


def test_aplicar_datos_extraidos_llena_la_factura():
    inv = Invoice(user_id=USUARIO)
    extraido = {
        "kind": "gasto",
        "emisor_razon_social": "GRIFO EL SOL S.A.C.",
        "emisor_ruc": "20512345678",
        "serie": "F001",
        "numero": "00000123",
        "fecha_factura": "2026-09-15",
        "monto_total": 500.5,
        "moneda": "PEN",
        "descripcion": "DIESEL B5",
        "confidence": "0.9",
        "sugerencia_categoria": "combustible",
    }
    _apply_extracted_to_invoice(inv, extraido)
    assert inv.emisor_razon_social == "GRIFO EL SOL S.A.C."
    assert inv.emisor_ruc == "20512345678"
    assert (inv.serie, inv.numero) == ("F001", "00000123")
    assert inv.fecha_factura == date(2026, 9, 15)
    assert inv.monto_total == Decimal("500.5")
    assert inv.moneda == "PEN"
    assert inv.descripcion == "DIESEL B5"
    assert inv.confidence_score == 0.9
    assert inv.kind == InvoiceKind.GASTO
    # Lo extraído completo queda para auditoría y para la categoría sugerida.
    assert inv.raw_extracted is extraido


def test_aplicar_fecha_y_confianza_invalidas_las_deja_vacias():
    # La factura ya tenía valores (de una lectura anterior): lo ilegible no
    # puede dejar los datos viejos como si fueran de este comprobante.
    inv = Invoice(
        user_id=USUARIO,
        fecha_factura=date(2026, 1, 1),
        confidence_score=0.5,
        monto_total=Decimal("10.00"),
    )
    _apply_extracted_to_invoice(inv, {"fecha_factura": "15/09/2026", "confidence": "alta", "monto_total": "abc"})
    assert inv.fecha_factura is None
    assert inv.confidence_score is None
    assert inv.monto_total is None


def test_aplicar_recorta_la_moneda_a_tres_letras():
    inv = Invoice(user_id=USUARIO)
    _apply_extracted_to_invoice(inv, {"moneda": "USDX"})
    assert inv.moneda == "USD"


def test_aplicar_tipo_desconocido_no_cambia_el_tipo():
    inv = Invoice(user_id=USUARIO, kind=InvoiceKind.INDETERMINADO)
    _apply_extracted_to_invoice(inv, {"kind": "compra"})
    assert inv.kind == InvoiceKind.INDETERMINADO
    _apply_extracted_to_invoice(inv, {"kind": "INGRESO"})
    assert inv.kind == InvoiceKind.INGRESO


def test_aplicar_resultado_de_un_xml_real():
    inv = Invoice(user_id=USUARIO)
    _apply_extracted_to_invoice(inv, _analyze_xml(_factura_xml(total="1234.56").encode("utf-8")))
    assert inv.monto_total == Decimal("1234.56")
    assert inv.fecha_factura == date(2026, 9, 15)
    assert inv.confidence_score == 1.0


# ─────────────────────────── registrar factura como gasto (sesión falsa) ───────────────────────────


class _SesionFactura:
    def __init__(self, buses: dict[int, Bus] | None = None) -> None:
        self._buses = buses or {}
        self.agregados: list = []
        self.commits = 0

    async def get(self, modelo, id_):
        assert modelo is Bus
        return self._buses.get(id_)

    def add(self, obj):
        self.agregados.append(obj)

    async def flush(self):
        for obj in self.agregados:
            if isinstance(obj, Expense) and obj.id is None:
                obj.id = 501
            if isinstance(obj, ExtraIncome) and obj.id is None:
                obj.id = 601

    async def commit(self):
        self.commits += 1

    async def refresh(self, _obj):
        return None


def _factura(**campos) -> Invoice:
    base = dict(
        id=77,
        user_id=USUARIO,
        fecha_subida=datetime(2026, 9, 20, 15, 30, tzinfo=timezone.utc),
        monto_total=Decimal("150.00"),
        guardada=False,
        kind=InvoiceKind.INDETERMINADO,
        expense_id=None,
        extra_income_id=None,
    )
    base.update(campos)
    return Invoice(**base)


def _flota() -> dict[int, Bus]:
    return {
        1: Bus(id=1, user_id=USUARIO, placa="K1R-101", alias="K1R"),
        2: Bus(id=2, user_id=USUARIO, placa="P2R-732", alias="P2R"),
        9: Bus(id=9, user_id=OTRO_USUARIO, placa="XXX-999", alias="AJENO"),
    }


async def test_gasto_desde_factura_toma_los_valores_por_defecto():
    inv = _factura(
        serie="F001",
        numero="123",
        emisor_razon_social="GRIFO EL SOL S.A.C.",
        raw_extracted={"sugerencia_categoria": "combustible"},
    )
    db = _SesionFactura()
    gasto = await register_invoice_as_expense(db, invoice=inv)
    # Sin fecha impresa: usa el día de subida.
    assert gasto.fecha == date(2026, 9, 20)
    assert gasto.descripcion == "Factura F001-123"
    assert gasto.monto == Decimal("150.00")
    assert gasto.categoria == ExpenseCategory.COMBUSTIBLE
    assert gasto.scope == ExpenseScope.EXTRACURRICULAR
    assert gasto.bus_id is None
    assert gasto.created_by == "factura"
    # La factura queda vinculada, como gasto y archivada.
    assert inv.expense_id == 501
    assert inv.kind == InvoiceKind.GASTO
    assert inv.guardada is True
    assert db.commits == 1


async def test_gasto_desde_factura_prioriza_fecha_y_descripcion_del_comprobante():
    inv = _factura(fecha_factura=date(2026, 9, 15), descripcion="DIESEL B5", serie="F001", numero="9")
    gasto = await register_invoice_as_expense(_SesionFactura(), invoice=inv)
    assert gasto.fecha == date(2026, 9, 15)
    assert gasto.descripcion == "DIESEL B5"


async def test_gasto_desde_factura_sin_serie_usa_el_emisor_y_luego_un_generico():
    gasto = await register_invoice_as_expense(
        _SesionFactura(), invoice=_factura(serie="F001", emisor_razon_social="GRIFO EL SOL")
    )
    assert gasto.descripcion == "GRIFO EL SOL"
    gasto = await register_invoice_as_expense(_SesionFactura(), invoice=_factura())
    assert gasto.descripcion == "Gasto desde factura"
    assert gasto.categoria == ExpenseCategory.OTRO


async def test_gasto_de_un_bus_desde_factura_vincula_el_bus():
    inv = _factura()
    gasto = await register_invoice_as_expense(_SesionFactura(_flota()), invoice=inv, bus_id=2)
    assert gasto.scope == ExpenseScope.UN_BUS
    assert gasto.bus_id == 2
    assert inv.bus_id == 2


async def test_gasto_compartido_desde_factura_crea_las_partes():
    db = _SesionFactura(_flota())
    gasto = await register_invoice_as_expense(
        db,
        invoice=_factura(),
        scope=ExpenseScope.VARIOS_BUSES,
        bus_shares=[(1, Decimal("100")), (2, Decimal("50"))],
    )
    partes = [(p.bus_id, p.monto_parte) for p in db.agregados if isinstance(p, ExpenseBus)]
    assert partes == [(1, Decimal("100")), (2, Decimal("50"))]
    assert all(p.expense_id == gasto.id == 501 for p in db.agregados if isinstance(p, ExpenseBus))
    assert gasto.scope == ExpenseScope.VARIOS_BUSES
    assert gasto.bus_id is None
    assert gasto.monto == Decimal("150.00")


async def test_factura_ya_registrada_no_se_registra_dos_veces():
    with pytest.raises(ValueError, match="ya está registrada"):
        await register_invoice_as_expense(_SesionFactura(), invoice=_factura(expense_id=12))


async def test_factura_sin_monto_exige_que_se_indique():
    with pytest.raises(ValueError, match="monto"):
        await register_invoice_as_expense(_SesionFactura(), invoice=_factura(monto_total=None))


async def test_monto_indicado_reemplaza_al_de_la_factura():
    gasto = await register_invoice_as_expense(
        _SesionFactura(), invoice=_factura(monto_total=None), monto=Decimal("42.50")
    )
    assert gasto.monto == Decimal("42.50")


async def test_gasto_de_un_bus_sin_bus_se_rechaza():
    with pytest.raises(ValueError, match="necesita el bus"):
        await register_invoice_as_expense(_SesionFactura(), invoice=_factura(), scope=ExpenseScope.UN_BUS)


async def test_bus_de_otro_usuario_se_rechaza():
    with pytest.raises(ValueError, match="no pertenece"):
        await register_invoice_as_expense(_SesionFactura(_flota()), invoice=_factura(), bus_id=9)


async def test_compartido_sin_reparto_se_rechaza():
    with pytest.raises(ValueError, match="reparto"):
        await register_invoice_as_expense(
            _SesionFactura(_flota()), invoice=_factura(), scope=ExpenseScope.TODOS_LOS_BUSES
        )


@pytest.mark.parametrize(
    "reparto, mensaje",
    [
        ([(1, Decimal("100")), (2, Decimal("40"))], "no coincide"),
        ([(1, Decimal("150")), (2, Decimal("0"))], "mayor a 0"),
        ([(1, Decimal("75")), (1, Decimal("75"))], "repetido"),
        ([(1, Decimal("75")), (9, Decimal("75"))], "no pertenece"),
    ],
)
async def test_reparto_invalido_desde_factura_se_rechaza(reparto, mensaje):
    db = _SesionFactura(_flota())
    with pytest.raises(ValueError, match=mensaje):
        await register_invoice_as_expense(
            db, invoice=_factura(), scope=ExpenseScope.VARIOS_BUSES, bus_shares=reparto
        )
    assert db.agregados == []
    assert db.commits == 0


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: register_invoice_as_expense no rechaza montos <= 0. La regla de "
        "negocio es que un gasto tiene monto mayor a 0 (así lo exigen la API "
        "de gastos y register_expense de Sia), pero aquí un monto 0 o negativo "
        "(de la herramienta register_invoice_expense, que no valida, o de una "
        "factura con monto_total 0 que el OCR o la edición dejaron) crea el gasto."
    ),
)
@pytest.mark.parametrize(
    "monto_factura, monto_indicado",
    [
        (Decimal("150.00"), Decimal("0")),
        (Decimal("150.00"), Decimal("-50")),
        (Decimal("0.00"), None),
    ],
)
async def test_gasto_desde_factura_con_monto_cero_o_negativo_se_rechaza(monto_factura, monto_indicado):
    db = _SesionFactura()
    inv = _factura(monto_total=monto_factura)
    with pytest.raises(ValueError):
        await register_invoice_as_expense(db, invoice=inv, monto=monto_indicado)
    assert db.agregados == []
    assert inv.expense_id is None


# ─────────────────────────── registrar factura como ingreso (sesión falsa) ───────────────────────────


async def test_ingreso_desde_factura_vincula_el_bus_y_archiva_la_factura():
    inv = _factura(emisor_razon_social="TRANSPORTES DEMO", monto_total=Decimal("800.00"))
    db = _SesionFactura(_flota())
    ingreso = await register_invoice_as_income(db, invoice=inv, bus_id=1)
    assert isinstance(ingreso, ExtraIncome)
    # Sin fecha impresa ni descripción: día de subida y nombre del emisor.
    assert ingreso.fecha == date(2026, 9, 20)
    assert ingreso.descripcion == "TRANSPORTES DEMO"
    assert ingreso.monto == Decimal("800.00")
    assert ingreso.bus_id == 1
    assert ingreso.created_by == "factura"
    assert inv.extra_income_id == 601
    assert inv.kind == InvoiceKind.INGRESO
    assert inv.bus_id == 1
    assert inv.guardada is True
    assert db.commits == 1


async def test_ingreso_desde_factura_sin_emisor_usa_un_texto_generico():
    ingreso = await register_invoice_as_income(
        _SesionFactura(_flota()), invoice=_factura(fecha_factura=date(2026, 9, 18)), bus_id=2
    )
    assert ingreso.descripcion == "Ingreso desde factura"
    assert ingreso.fecha == date(2026, 9, 18)


@pytest.mark.parametrize(
    "campos, bus_id, mensaje",
    [
        ({"extra_income_id": 33}, 1, "ya está registrada"),
        ({}, 9, "no pertenece"),  # bus de otro usuario
        ({}, 404, "no pertenece"),  # bus inexistente
        ({"monto_total": None}, 1, "monto"),
    ],
)
async def test_ingreso_desde_factura_invalido_se_rechaza_sin_escribir(campos, bus_id, mensaje):
    db = _SesionFactura(_flota())
    with pytest.raises(ValueError, match=mensaje):
        await register_invoice_as_income(db, invoice=_factura(**campos), bus_id=bus_id)
    assert db.agregados == []
    assert db.commits == 0


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: register_invoice_as_income tampoco rechaza montos <= 0 (la API de "
        "ingresos extra y register_extra_income de Sia sí lo hacen); con una "
        "factura de monto_total 0 se crea un ingreso de S/ 0."
    ),
)
@pytest.mark.parametrize("monto_factura, monto_indicado", [(Decimal("0.00"), None), (Decimal("80"), Decimal("-80"))])
async def test_ingreso_desde_factura_con_monto_cero_o_negativo_se_rechaza(monto_factura, monto_indicado):
    db = _SesionFactura(_flota())
    with pytest.raises(ValueError):
        await register_invoice_as_income(
            db, invoice=_factura(monto_total=monto_factura), bus_id=1, monto=monto_indicado
        )
    assert db.agregados == []
