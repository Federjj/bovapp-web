"""Pruebas de `reconcile_user_notifications` contra una base SQLite real.

El reconciliador compara los documentos con vencimiento contra los avisos
vivos del usuario y crea, actualiza o borra avisos. Se verifica, con "hoy"
fijo y marcas de tiempo explícitas (sin depender del reloj):
- aviso "por vencer" (ventana de 45 días, severidad warn) y "vencido"
  (severidad error), con los textos de hoy/mañana/ayer/en N días;
- idempotencia en la misma fecha y actualización de textos al día siguiente;
- borrado del aviso si el documento se renueva o pierde la fecha, y cambio de
  "por vencer" a "vencido";
- que un aviso descartado NO se recrea, salvo que el documento se edite
  después del descarte o que pase a otro tipo (vencido);
- aislamiento entre usuarios y etiqueta de buses en el texto;
- el mismo ciclo por la API (`/reconcile`, `DELETE` para descartar).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pytest
from ayudas_api_integracion import SesionWeb
from sqlalchemy import select

from bovapp.models import (
    Bus,
    Document,
    DocumentBus,
    DocumentScope,
    Notification,
    NotificationKind,
    NotificationSeverity,
)
from bovapp.services.notifications_scheduler import reconcile_user_notifications

HOY = date(2026, 6, 15)
EDITADO_ANTES = datetime(2026, 6, 1, 12, 0)  # última edición de los documentos sembrados


@pytest.fixture
async def usuario(crear_usuario):  # noqa: ANN001
    return await crear_usuario("ana@bovapp.pe")


@pytest.fixture
def reconciliar(fabrica_sesiones):  # noqa: ANN001
    """Corre el reconciliador en una sesión nueva, como hace el scheduler."""

    async def _correr(user_id, hoy: date = HOY) -> dict[str, int]:  # noqa: ANN001
        async with fabrica_sesiones() as sesion:
            return await reconcile_user_notifications(sesion, user_id, today=hoy)

    return _correr


@pytest.fixture
def avisos(fabrica_sesiones):  # noqa: ANN001
    """Lee los avisos de un usuario (vivos por defecto) en una sesión nueva."""

    async def _leer(user_id, *, incluir_descartados: bool = False) -> list[Notification]:  # noqa: ANN001
        async with fabrica_sesiones() as sesion:
            stmt = select(Notification).where(Notification.user_id == user_id)
            if not incluir_descartados:
                stmt = stmt.where(Notification.dismissed_at.is_(None))
            return list((await sesion.execute(stmt.order_by(Notification.id))).scalars().all())

    return _leer


@pytest.fixture
def crear_documento(fabrica_sesiones):  # noqa: ANN001
    async def _crear(
        user_id,  # noqa: ANN001
        nombre: str,
        vence: date | None,
        *,
        scope: DocumentScope = DocumentScope.GENERAL,
        bus_id: int | None = None,
        buses_compartidos: tuple[int, ...] = (),
        editado: datetime = EDITADO_ANTES,
    ) -> int:
        async with fabrica_sesiones() as sesion:
            doc = Document(
                user_id=user_id,
                name=nombre,
                file_path=f"{user_id}/{nombre}.pdf",
                file_mime="application/pdf",
                file_extension="pdf",
                file_size_bytes=100,
                original_filename=f"{nombre}.pdf",
                fecha_vencimiento=vence,
                scope=scope,
                bus_id=bus_id,
                created_at=editado,
                updated_at=editado,
            )
            sesion.add(doc)
            await sesion.flush()
            for b in buses_compartidos:
                sesion.add(DocumentBus(document_id=doc.id, bus_id=b))
            await sesion.commit()
            return doc.id

    return _crear


@pytest.fixture
def editar_documento(fabrica_sesiones):  # noqa: ANN001
    """Cambia la fecha de vencimiento fijando explícitamente `updated_at`."""

    async def _editar(doc_id: int, vence: date | None, editado: datetime) -> None:
        async with fabrica_sesiones() as sesion:
            doc = await sesion.get(Document, doc_id)
            doc.fecha_vencimiento = vence
            doc.updated_at = editado
            await sesion.commit()

    return _editar


@pytest.fixture
def descartar(fabrica_sesiones):  # noqa: ANN001
    async def _descartar(notif_id: int, cuando: datetime) -> None:
        async with fabrica_sesiones() as sesion:
            notif = await sesion.get(Notification, notif_id)
            notif.dismissed_at = cuando
            await sesion.commit()

    return _descartar


@pytest.fixture
def crear_bus_bd(fabrica_sesiones):  # noqa: ANN001
    async def _crear(user_id, placa: str, alias: str) -> int:  # noqa: ANN001
        async with fabrica_sesiones() as sesion:
            bus = Bus(user_id=user_id, placa=placa, alias=alias)
            sesion.add(bus)
            await sesion.commit()
            return bus.id

    return _crear


# ─────────────────────────────── Creación ───────────────────────────────


async def test_crea_avisos_por_vencer_y_vencido_segun_la_fecha(
    usuario, crear_documento, crear_bus_bd, reconciliar, avisos
):
    k1r = await crear_bus_bd(usuario.id, "ABC-123", "k1r")
    soat = await crear_documento(
        usuario.id, "SOAT", date(2026, 6, 25), scope=DocumentScope.UN_BUS, bus_id=k1r
    )
    rt = await crear_documento(usuario.id, "Revisión técnica", date(2026, 6, 10))
    await crear_documento(usuario.id, "Póliza", date(2026, 12, 31))  # lejos: sin aviso
    await crear_documento(usuario.id, "Contrato", None)  # sin fecha: sin aviso

    stats = await reconciliar(usuario.id)

    assert stats == {"created": 2, "updated": 0, "deleted": 0}
    por_doc = {n.related_document_id: n for n in await avisos(usuario.id)}
    assert set(por_doc) == {soat, rt}
    assert por_doc[soat].kind == NotificationKind.DOCUMENT_EXPIRING_SOON
    assert por_doc[soat].severity == NotificationSeverity.WARN
    assert por_doc[soat].title == "SOAT (k1r) vence en 10 días"
    assert "25 de junio de 2026" in por_doc[soat].body
    assert por_doc[rt].kind == NotificationKind.DOCUMENT_EXPIRED
    assert por_doc[rt].severity == NotificationSeverity.ERROR
    assert por_doc[rt].title == "Revisión técnica venció hace 5 días"


@pytest.mark.parametrize(
    ("dias", "titulo"),
    [
        (0, "Licencia vence hoy"),
        (1, "Licencia vence mañana"),
        (45, "Licencia vence en 45 días"),
        (-1, "Licencia venció ayer"),
    ],
)
async def test_textos_en_los_bordes_de_la_ventana(
    usuario, crear_documento, reconciliar, avisos, dias, titulo
):
    await crear_documento(usuario.id, "Licencia", HOY + timedelta(days=dias))

    await reconciliar(usuario.id)

    assert [n.title for n in await avisos(usuario.id)] == [titulo]


async def test_documento_que_vence_en_46_dias_todavia_no_avisa(
    usuario, crear_documento, reconciliar, avisos
):
    await crear_documento(usuario.id, "Licencia", HOY + timedelta(days=46))

    stats = await reconciliar(usuario.id)

    assert stats["created"] == 0
    assert await avisos(usuario.id) == []


async def test_etiqueta_de_buses_en_el_titulo(
    usuario, crear_documento, crear_bus_bd, reconciliar, avisos
):
    k1r = await crear_bus_bd(usuario.id, "ABC-001", "k1r")
    p2r = await crear_bus_bd(usuario.id, "ABC-002", "p2r")
    g5s = await crear_bus_bd(usuario.id, "ABC-003", "g5s")
    vence = HOY + timedelta(days=3)
    await crear_documento(
        usuario.id, "Dos", vence, scope=DocumentScope.VARIOS_BUSES, buses_compartidos=(k1r, p2r)
    )
    await crear_documento(
        usuario.id,
        "Tres",
        vence,
        scope=DocumentScope.VARIOS_BUSES,
        buses_compartidos=(k1r, p2r, g5s),
    )
    await crear_documento(
        usuario.id, "Flota", vence, scope=DocumentScope.TODOS_LOS_BUSES,
        buses_compartidos=(k1r, p2r, g5s),
    )
    await crear_documento(usuario.id, "RUC", vence)

    await reconciliar(usuario.id)

    assert sorted(n.title for n in await avisos(usuario.id)) == [
        "Dos (k1r y p2r) vence en 3 días",
        "Flota (toda la flota) vence en 3 días",
        "RUC vence en 3 días",
        "Tres (k1r, p2r y g5s) vence en 3 días",
    ]


async def test_solo_reconcilia_los_documentos_del_usuario(
    usuario, crear_usuario, crear_documento, reconciliar, avisos
):
    otro = await crear_usuario("beto@bovapp.pe")
    await crear_documento(usuario.id, "SOAT A", HOY + timedelta(days=5))
    await crear_documento(otro.id, "SOAT B", HOY + timedelta(days=5))

    stats = await reconciliar(usuario.id)

    assert stats["created"] == 1
    assert [n.title for n in await avisos(usuario.id)] == ["SOAT A vence en 5 días"]
    assert await avisos(otro.id) == []


# ─────────────────────────────── Actualización ───────────────────────────────


async def test_segunda_pasada_el_mismo_dia_no_cambia_nada(
    usuario, crear_documento, reconciliar, avisos
):
    await crear_documento(usuario.id, "SOAT", HOY + timedelta(days=10))
    await crear_documento(usuario.id, "RT", HOY - timedelta(days=5))
    await reconciliar(usuario.id)
    antes = [(n.id, n.title, n.triggered_at) for n in await avisos(usuario.id)]

    stats = await reconciliar(usuario.id)

    assert stats == {"created": 0, "updated": 0, "deleted": 0}
    assert [(n.id, n.title, n.triggered_at) for n in await avisos(usuario.id)] == antes


async def test_al_dia_siguiente_actualiza_los_textos_sin_recrear(
    usuario, crear_documento, reconciliar, avisos
):
    await crear_documento(usuario.id, "SOAT", HOY + timedelta(days=10))
    await crear_documento(usuario.id, "RT", HOY - timedelta(days=5))
    await reconciliar(usuario.id)
    ids_antes = [n.id for n in await avisos(usuario.id)]

    stats = await reconciliar(usuario.id, HOY + timedelta(days=1))

    assert stats == {"created": 0, "updated": 2, "deleted": 0}
    despues = await avisos(usuario.id)
    assert [n.id for n in despues] == ids_antes
    assert [n.title for n in despues] == ["SOAT vence en 9 días", "RT venció hace 6 días"]


async def test_renovar_el_documento_borra_el_aviso(
    usuario, crear_documento, editar_documento, reconciliar, avisos
):
    soat = await crear_documento(usuario.id, "SOAT", HOY + timedelta(days=10))
    await reconciliar(usuario.id)

    await editar_documento(soat, date(2027, 6, 25), datetime(2026, 6, 15, 10, 0))
    stats = await reconciliar(usuario.id)

    assert stats == {"created": 0, "updated": 0, "deleted": 1}
    assert await avisos(usuario.id, incluir_descartados=True) == []


async def test_quitar_la_fecha_de_vencimiento_borra_el_aviso(
    usuario, crear_documento, editar_documento, reconciliar, avisos
):
    soat = await crear_documento(usuario.id, "SOAT", HOY + timedelta(days=10))
    await reconciliar(usuario.id)

    await editar_documento(soat, None, datetime(2026, 6, 15, 10, 0))
    stats = await reconciliar(usuario.id)

    assert stats["deleted"] == 1
    assert await avisos(usuario.id) == []


async def test_por_vencer_pasa_a_vencido_cuando_llega_la_fecha(
    usuario, crear_documento, reconciliar, avisos
):
    await crear_documento(usuario.id, "SOAT", date(2026, 6, 20))
    await reconciliar(usuario.id)

    stats = await reconciliar(usuario.id, date(2026, 6, 21))

    assert stats == {"created": 1, "updated": 0, "deleted": 1}
    [vivo] = await avisos(usuario.id)
    assert vivo.kind == NotificationKind.DOCUMENT_EXPIRED
    assert vivo.title == "SOAT venció ayer"


async def test_borrar_el_documento_borra_sus_avisos_vivos_y_archivados(
    usuario, crear_documento, reconciliar, avisos, descartar, fabrica_sesiones
):
    soat = await crear_documento(usuario.id, "SOAT", HOY + timedelta(days=10))
    otro = await crear_documento(usuario.id, "RT", HOY + timedelta(days=10))
    await reconciliar(usuario.id)
    por_vencer = next(n for n in await avisos(usuario.id) if n.related_document_id == soat)
    await descartar(por_vencer.id, datetime(2026, 6, 15, 9, 0))
    # Ya vencido: aparece el aviso "vencido" (vivo) junto al archivado.
    await reconciliar(usuario.id, HOY + timedelta(days=11))
    antes = await avisos(usuario.id, incluir_descartados=True)

    async with fabrica_sesiones() as sesion:
        await sesion.delete(await sesion.get(Document, soat))
        await sesion.commit()

    del_soat = {(n.kind, n.dismissed_at is None) for n in antes if n.related_document_id == soat}
    assert del_soat == {
        (NotificationKind.DOCUMENT_EXPIRING_SOON, False),  # archivado
        (NotificationKind.DOCUMENT_EXPIRED, True),  # vivo
    }
    # Solo desaparecen los del documento borrado; los del otro siguen.
    restantes = await avisos(usuario.id, incluir_descartados=True)
    assert [n.related_document_id for n in restantes] == [otro]


# ─────────────────────────────── Descartados ───────────────────────────────


async def test_aviso_descartado_no_se_recrea_en_las_pasadas_siguientes(
    usuario, crear_documento, reconciliar, avisos, descartar
):
    await crear_documento(usuario.id, "SOAT", HOY + timedelta(days=10))
    await reconciliar(usuario.id)
    [aviso] = await avisos(usuario.id)

    await descartar(aviso.id, datetime(2026, 6, 15, 9, 0))
    mismo_dia = await reconciliar(usuario.id)
    dias_despues = await reconciliar(usuario.id, HOY + timedelta(days=3))

    assert mismo_dia == {"created": 0, "updated": 0, "deleted": 0}
    assert dias_despues == {"created": 0, "updated": 0, "deleted": 0}
    assert await avisos(usuario.id) == []
    [archivado] = await avisos(usuario.id, incluir_descartados=True)
    assert archivado.id == aviso.id


async def test_aviso_descartado_vuelve_si_el_documento_se_edita_despues(
    usuario, crear_documento, editar_documento, reconciliar, avisos, descartar
):
    soat = await crear_documento(usuario.id, "SOAT", HOY + timedelta(days=10))
    await reconciliar(usuario.id)
    [aviso] = await avisos(usuario.id)
    await descartar(aviso.id, datetime(2026, 6, 15, 9, 0))

    # Nueva fecha (aún dentro de la ventana), editada DESPUÉS del descarte.
    await editar_documento(soat, date(2026, 6, 28), datetime(2026, 6, 16, 8, 0))
    stats = await reconciliar(usuario.id, date(2026, 6, 16))

    assert stats["created"] == 1
    [nuevo] = await avisos(usuario.id)
    assert nuevo.id != aviso.id
    assert nuevo.title == "SOAT vence en 12 días"


async def test_edicion_anterior_al_descarte_no_revive_el_aviso(
    usuario, crear_documento, editar_documento, reconciliar, avisos, descartar
):
    soat = await crear_documento(usuario.id, "SOAT", HOY + timedelta(days=10))
    await reconciliar(usuario.id)
    [aviso] = await avisos(usuario.id)
    await editar_documento(soat, date(2026, 6, 28), datetime(2026, 6, 15, 8, 0))
    await descartar(aviso.id, datetime(2026, 6, 15, 9, 0))

    stats = await reconciliar(usuario.id)

    assert stats["created"] == 0
    assert await avisos(usuario.id) == []


async def test_descartar_por_vencer_no_oculta_el_aviso_de_vencido(
    usuario, crear_documento, reconciliar, avisos, descartar
):
    await crear_documento(usuario.id, "SOAT", date(2026, 6, 20))
    await reconciliar(usuario.id)
    [por_vencer] = await avisos(usuario.id)
    await descartar(por_vencer.id, datetime(2026, 6, 15, 9, 0))

    stats = await reconciliar(usuario.id, date(2026, 6, 22))

    assert stats["created"] == 1
    [vencido] = await avisos(usuario.id)
    assert vencido.kind == NotificationKind.DOCUMENT_EXPIRED
    assert vencido.title == "SOAT venció hace 2 días"


# ─────────────────────────────── Por la API ───────────────────────────────


async def test_ciclo_por_la_api_descartar_y_reconciliar(
    crear_usuario, iniciar_sesion, crear_documento, monkeypatch
):
    monkeypatch.setattr("bovapp.services.notifications_scheduler.today_lima", lambda: HOY)
    await crear_usuario("ana@bovapp.pe")
    sesion: SesionWeb = await iniciar_sesion("ana@bovapp.pe")
    # Editado mucho antes del descarte, que la API marca con el reloj real.
    doc_id = await crear_documento(
        sesion.usuario_id, "SOAT", HOY + timedelta(days=10), editado=datetime(2020, 1, 1)
    )

    primera = await sesion.post("/api/notifications/reconcile")
    listado = (await sesion.get("/api/notifications")).json()
    conteo = (await sesion.get("/api/notifications/counts")).json()
    descarte = await sesion.delete(f"/api/notifications/{listado[0]['id']}")
    segunda = await sesion.post("/api/notifications/reconcile")
    vivos = (await sesion.get("/api/notifications")).json()
    archivo = (await sesion.get("/api/notifications", params={"include_dismissed": "true"})).json()

    assert primera.json() == {"ok": True, "created": 1, "updated": 0, "deleted": 0}
    assert [(n["related_document_id"], n["related_document_name"]) for n in listado] == [
        (doc_id, "SOAT")
    ]
    assert listado[0]["severity"] == "warn"
    assert conteo == {"total": 1, "unread": 1}
    assert descarte.status_code == 204
    assert segunda.json() == {"ok": True, "created": 0, "updated": 0, "deleted": 0}
    assert vivos == []
    assert len(archivo) == 1 and archivo[0]["dismissed_at"] is not None
    assert (await sesion.get("/api/notifications/counts")).json() == {"total": 0, "unread": 0}


async def test_listado_por_la_api_pone_los_vencidos_primero_y_marca_vistos(
    crear_usuario, iniciar_sesion, crear_documento, reconciliar
):
    await crear_usuario("ana@bovapp.pe")
    sesion: SesionWeb = await iniciar_sesion("ana@bovapp.pe")
    await crear_documento(sesion.usuario_id, "SOAT", HOY + timedelta(days=10))
    await crear_documento(sesion.usuario_id, "RT", HOY - timedelta(days=2))
    await reconciliar(sesion.usuario_id)

    listado = (await sesion.get("/api/notifications")).json()
    visto = await sesion.post(f"/api/notifications/{listado[1]['id']}/seen")
    no_leidos = (await sesion.get("/api/notifications", params={"unread_only": "true"})).json()
    todos_vistos = await sesion.post("/api/notifications/mark-all-seen")

    assert [(n["severity"], n["title"]) for n in listado] == [
        ("error", "RT venció hace 2 días"),
        ("warn", "SOAT vence en 10 días"),
    ]
    assert visto.status_code == 200 and visto.json()["seen_at"] is not None
    assert [n["title"] for n in no_leidos] == ["RT venció hace 2 días"]
    assert todos_vistos.status_code == 204
    assert (await sesion.get("/api/notifications/counts")).json() == {"total": 2, "unread": 0}
