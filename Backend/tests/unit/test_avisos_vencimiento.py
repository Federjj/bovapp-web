"""Pruebas del cálculo de avisos de vencimiento (services/notifications_scheduler.py).

Reglas (documentacion/05-modelo-de-datos.md, secciones 5.6 y 6.5):
  - Documento sin fecha de vencimiento: no hay aviso.
  - Vencido (fecha < hoy): DOCUMENT_EXPIRED con severidad ERROR.
  - Vence hoy o dentro de 45 días: DOCUMENT_EXPIRING_SOON con severidad WARN.
  - Vence después de 45 días: no hay aviso (todavía).
  - El texto dice "hoy", "mañana", "en N días", "ayer" o "hace N días" y
    agrega entre paréntesis el bus, los buses o "toda la flota".

Se usan objetos `Document`, `DocumentBus` y `Bus` en memoria (sin base de
datos) y una fecha "hoy" fija.
"""
from __future__ import annotations

from datetime import date, timedelta
from uuid import UUID

import pytest

from bovapp.models import (
    Bus,
    Document,
    DocumentBus,
    DocumentScope,
    Notification,
    NotificationKind,
    NotificationSeverity,
)
from bovapp.services.notifications_scheduler import (
    EXPIRING_SOON_WINDOW_DAYS,
    _build_notification_payload,
    _format_bus_label,
    _format_es_date,
)

USUARIO = UUID("00000000-0000-4000-8000-0000000000cc")
HOY = date(2026, 9, 28)

BUSES = {
    1: Bus(id=1, user_id=USUARIO, placa="K1R-101", alias="K1R"),
    2: Bus(id=2, user_id=USUARIO, placa="P2R-732", alias="P2R"),
    3: Bus(id=3, user_id=USUARIO, placa="G5S-300", alias="G5S"),
}


def _doc(
    vence: date | None,
    *,
    nombre: str = "SOAT",
    scope: DocumentScope = DocumentScope.GENERAL,
    bus_id: int | None = None,
    bus_ids: list[int] | None = None,
) -> Document:
    doc = Document(
        id=10,
        user_id=USUARIO,
        name=nombre,
        fecha_vencimiento=vence,
        scope=scope,
        bus_id=bus_id,
    )
    doc.bus_links = [DocumentBus(bus_id=b) for b in (bus_ids or [])]
    return doc


def _aviso(doc: Document):
    return _build_notification_payload(doc, HOY, BUSES)


# ─────────────────────────── ventana y tipo de aviso ───────────────────────────


def test_la_ventana_de_aviso_es_de_45_dias():
    assert EXPIRING_SOON_WINDOW_DAYS == 45


def test_sin_fecha_de_vencimiento_no_hay_aviso():
    assert _aviso(_doc(None)) is None


def test_vence_hoy_es_por_vencer_y_no_vencido():
    kind, severidad, titulo, _ = _aviso(_doc(HOY))
    assert kind == NotificationKind.DOCUMENT_EXPIRING_SOON
    assert severidad == NotificationSeverity.WARN
    assert titulo == "SOAT vence hoy"


def test_vence_manana():
    _, _, titulo, _ = _aviso(_doc(HOY + timedelta(days=1)))
    assert titulo == "SOAT vence mañana"


def test_vence_en_varios_dias_usa_plural():
    _, _, titulo, _ = _aviso(_doc(HOY + timedelta(days=2)))
    assert titulo == "SOAT vence en 2 días"


def test_el_dia_45_todavia_avisa():
    kind, severidad, titulo, _ = _aviso(_doc(HOY + timedelta(days=45)))
    assert kind == NotificationKind.DOCUMENT_EXPIRING_SOON
    assert severidad == NotificationSeverity.WARN
    assert titulo == "SOAT vence en 45 días"


def test_el_dia_46_queda_fuera_de_la_ventana():
    assert _aviso(_doc(HOY + timedelta(days=46))) is None


def test_vencido_ayer():
    kind, severidad, titulo, _ = _aviso(_doc(HOY - timedelta(days=1)))
    assert kind == NotificationKind.DOCUMENT_EXPIRED
    assert severidad == NotificationSeverity.ERROR
    assert titulo == "SOAT venció ayer"


def test_vencido_hace_varios_dias():
    _, _, titulo, _ = _aviso(_doc(HOY - timedelta(days=2)))
    assert titulo == "SOAT venció hace 2 días"


def test_vencido_hace_mucho_sigue_avisando():
    kind, _, titulo, _ = _aviso(_doc(HOY - timedelta(days=400)))
    assert kind == NotificationKind.DOCUMENT_EXPIRED
    assert titulo == "SOAT venció hace 400 días"


def test_cambio_de_mes_y_anio_cuenta_dias_calendario():
    # Del 28/12/2026 al 02/01/2027 hay 5 días.
    kind, _, titulo, cuerpo = _build_notification_payload(
        _doc(date(2027, 1, 2)), date(2026, 12, 28), BUSES
    )
    assert kind == NotificationKind.DOCUMENT_EXPIRING_SOON
    assert titulo == "SOAT vence en 5 días"
    assert "2 de enero de 2027" in cuerpo


@pytest.mark.parametrize("dias", range(-3, 50))
def test_tipo_de_aviso_segun_los_dias_restantes(dias):
    aviso = _aviso(_doc(HOY + timedelta(days=dias)))
    if dias < 0:
        assert aviso[:2] == (NotificationKind.DOCUMENT_EXPIRED, NotificationSeverity.ERROR)
    elif dias <= 45:
        assert aviso[:2] == (NotificationKind.DOCUMENT_EXPIRING_SOON, NotificationSeverity.WARN)
    else:
        assert aviso is None


# ─────────────────────────── cuerpo del aviso ───────────────────────────


def test_cuerpo_por_vencer_incluye_nombre_y_fecha_en_espanol():
    _, _, _, cuerpo = _aviso(_doc(date(2026, 10, 15), nombre="Revisión técnica"))
    assert "'Revisión técnica'" in cuerpo
    assert "vence el 15 de octubre de 2026" in cuerpo
    assert "Recuerda renovarlo" in cuerpo


def test_cuerpo_vencido_recomienda_renovar():
    _, _, _, cuerpo = _aviso(_doc(date(2026, 8, 15), nombre="SOAT"))
    assert "venció el 15 de agosto de 2026" in cuerpo
    assert "renovarlo cuanto antes" in cuerpo


def test_formato_de_fecha_en_espanol():
    assert _format_es_date(date(2026, 8, 15)) == "15 de agosto de 2026"
    assert _format_es_date(date(2027, 1, 1)) == "1 de enero de 2027"
    assert _format_es_date(date(2026, 12, 31)) == "31 de diciembre de 2026"


# ─────────────────────────── etiqueta de buses ───────────────────────────


def test_documento_de_un_bus_muestra_su_alias():
    doc = _doc(HOY + timedelta(days=10), scope=DocumentScope.UN_BUS, bus_id=2)
    assert _format_bus_label(doc, BUSES) == "P2R"
    _, _, titulo, cuerpo = _aviso(doc)
    assert titulo == "SOAT (P2R) vence en 10 días"
    assert "'SOAT' (P2R)" in cuerpo


def test_bus_que_no_esta_en_el_mapa_se_muestra_con_su_id():
    doc = _doc(HOY, scope=DocumentScope.UN_BUS, bus_id=99)
    assert _format_bus_label(doc, BUSES) == "bus #99"


def test_un_bus_sin_bus_asignado_no_lleva_etiqueta():
    # El bus se borró (FK SET NULL): el aviso sale sin paréntesis.
    doc = _doc(HOY, scope=DocumentScope.UN_BUS, bus_id=None)
    assert _format_bus_label(doc, BUSES) is None
    assert _aviso(doc)[2] == "SOAT vence hoy"


def test_documento_de_toda_la_flota():
    doc = _doc(HOY - timedelta(days=3), scope=DocumentScope.TODOS_LOS_BUSES)
    _, _, titulo, cuerpo = _aviso(doc)
    assert titulo == "SOAT (toda la flota) venció hace 3 días"
    assert cuerpo.startswith("Tu documento 'SOAT' (toda la flota) venció el 25 de septiembre de 2026.")


def test_documento_general_no_lleva_etiqueta():
    doc = _doc(HOY + timedelta(days=5), scope=DocumentScope.GENERAL)
    assert _format_bus_label(doc, BUSES) is None
    assert _aviso(doc)[2] == "SOAT vence en 5 días"


def test_varios_buses_con_uno_solo_valido():
    doc = _doc(HOY, scope=DocumentScope.VARIOS_BUSES, bus_ids=[3])
    assert _format_bus_label(doc, BUSES) == "G5S"


def test_varios_buses_con_dos_usa_y():
    doc = _doc(HOY, scope=DocumentScope.VARIOS_BUSES, bus_ids=[1, 2])
    assert _format_bus_label(doc, BUSES) == "K1R y P2R"


def test_varios_buses_con_tres_usa_comas_y_y_final():
    doc = _doc(HOY + timedelta(days=1), scope=DocumentScope.VARIOS_BUSES, bus_ids=[1, 2, 3])
    assert _format_bus_label(doc, BUSES) == "K1R, P2R y G5S"
    assert _aviso(doc)[2] == "SOAT (K1R, P2R y G5S) vence mañana"


def test_varios_buses_ignora_los_que_ya_no_existen():
    doc = _doc(HOY, scope=DocumentScope.VARIOS_BUSES, bus_ids=[1, 42, 2])
    assert _format_bus_label(doc, BUSES) == "K1R y P2R"


def test_varios_buses_sin_ninguno_valido_no_lleva_etiqueta():
    doc = _doc(HOY, scope=DocumentScope.VARIOS_BUSES, bus_ids=[42])
    assert _format_bus_label(doc, BUSES) is None
    doc_vacio = _doc(HOY, scope=DocumentScope.VARIOS_BUSES, bus_ids=[])
    assert _format_bus_label(doc_vacio, BUSES) is None


# ─────────────────────────── largo del título ───────────────────────────


def test_titulo_de_nombre_normal_cabe_en_la_columna():
    limite = Notification.__table__.c.title.type.length
    doc = _doc(HOY + timedelta(days=12), nombre="SOAT K1R 2026", scope=DocumentScope.VARIOS_BUSES, bus_ids=[1, 2, 3])
    assert len(_aviso(doc)[2]) <= limite


@pytest.mark.xfail(
    strict=True,
    reason=(
        "BUG: el título del aviso concatena el nombre del documento (hasta 200 "
        "caracteres) con la etiqueta de buses y 'vence en N días' sin recortar, "
        "pero notifications.title es varchar(200). En PostgreSQL el INSERT falla "
        "y la reconciliación de TODO el usuario se cae."
    ),
)
def test_titulo_con_nombre_de_200_caracteres_cabe_en_la_columna():
    limite_titulo = Notification.__table__.c.title.type.length
    limite_nombre = Document.__table__.c.name.type.length
    doc = _doc(HOY + timedelta(days=12), nombre="R" * limite_nombre, scope=DocumentScope.UN_BUS, bus_id=1)
    assert len(_aviso(doc)[2]) <= limite_titulo
