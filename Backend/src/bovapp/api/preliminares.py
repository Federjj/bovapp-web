"""Preliminares de factura (`/api/preliminares`).

Pre-facturas para que el cliente las apruebe antes de emitir la factura
electrónica. El PDF sale en el formato de la preliminar del portal SUNAT SOL
(`formato="preliminar_sunat"`, por defecto) o en el de la representación
impresa de la factura (`formato="factura_sunat"`). El cálculo y el PDF los
hace el núcleo puro `bovapp.services.preliminares`; la integración con los
datos del usuario está en `bovapp.services.preliminares_bovapp`.

Todas las rutas exigen sesión y filtran por el usuario; las mutaciones (y los
POST que solo calculan, por consistencia con el resto de la API) exigen CSRF.

La vista previa (`/vista-previa` y `/desde-calendario/vista-previa`) devuelve
el PDF sin guardar nada ni consumir el correlativo: la usa la pantalla
"Facturación" de la web antes de generar.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.api.http_utils import content_disposition
from bovapp.db import get_db
from bovapp.models import ClienteFacturacion, PreliminarFactura, User
from bovapp.schemas.preliminar import (
    CalculoRespuesta,
    ClienteActualizar,
    ClienteCrear,
    ClienteLeer,
    DesdeCalendarioSolicitud,
    EmisorActualizar,
    EmisorLeer,
    PreliminarDetalle,
    PreliminarGenerada,
    PreliminarResumen,
    PreliminarSolicitud,
)
from bovapp.services import preliminares_bovapp as svc
from bovapp.services.auth import get_current_user, require_csrf
from bovapp.services.preliminares import (
    FORMATO_DEFECTO,
    Cliente,
    PreliminarCalculado,
    PreliminarEntrada,
    calcular,
)
from bovapp.services.preliminares.formato import numero_preliminar_texto

router = APIRouter()

Usuario = Annotated[User, Depends(get_current_user)]
Sesion = Annotated[AsyncSession, Depends(get_db)]


def _http(exc: svc.ErrorPreliminar) -> HTTPException:
    return HTTPException(exc.codigo, exc.mensaje)


# ───────────────────────────── emisor ─────────────────────────────


def _emisor_leer(datos: svc.DatosEmisor) -> EmisorLeer:
    return EmisorLeer(**datos.como_dict(), faltantes=datos.faltantes())


@router.get("/emisor", response_model=EmisorLeer)
async def leer_emisor(usuario: Usuario, db: Sesion) -> EmisorLeer:
    """Datos del emisor que se imprimen en las preliminares."""
    return _emisor_leer(await svc.cargar_datos_emisor(db, usuario.id))


@router.put("/emisor", response_model=EmisorLeer, dependencies=[Depends(require_csrf)])
async def guardar_emisor(payload: EmisorActualizar, usuario: Usuario, db: Sesion) -> EmisorLeer:
    """Actualiza los datos del emisor (parche parcial)."""
    cambios = payload.model_dump(exclude_unset=True)
    return _emisor_leer(await svc.guardar_datos_emisor(db, usuario.id, cambios))


# ───────────────────────────── clientes ─────────────────────────────


@router.get("/clientes", response_model=list[ClienteLeer])
async def listar_clientes(usuario: Usuario, db: Sesion) -> list[ClienteFacturacion]:
    return await svc.listar_clientes(db, usuario.id)


@router.post(
    "/clientes",
    response_model=ClienteLeer,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def crear_cliente(payload: ClienteCrear, usuario: Usuario, db: Sesion) -> ClienteFacturacion:
    try:
        return await svc.crear_cliente(db, usuario.id, **payload.model_dump())
    except svc.ErrorPreliminar as exc:
        raise _http(exc) from exc


@router.get("/clientes/{cliente_id}", response_model=ClienteLeer)
async def leer_cliente(cliente_id: int, usuario: Usuario, db: Sesion) -> ClienteFacturacion:
    try:
        return await svc.obtener_cliente(db, usuario.id, cliente_id)
    except svc.ErrorPreliminar as exc:
        raise _http(exc) from exc


@router.patch(
    "/clientes/{cliente_id}", response_model=ClienteLeer, dependencies=[Depends(require_csrf)]
)
async def actualizar_cliente(
    cliente_id: int, payload: ClienteActualizar, usuario: Usuario, db: Sesion
) -> ClienteFacturacion:
    try:
        cliente = await svc.obtener_cliente(db, usuario.id, cliente_id)
        cambios = payload.model_dump(exclude_unset=True)
        # Los plazos sí pueden quedar en null: `dias_credito` (= el mismo día del
        # mes siguiente) y `dias_credito_internos` (= el mismo plazo).
        nulos = [
            k for k, v in cambios.items()
            if v is None and k not in ("dias_credito", "dias_credito_internos")
        ]
        if nulos:
            raise svc.ErrorPreliminar(f"Estos campos no pueden quedar vacíos: {', '.join(nulos)}")
        nuevo_ruc = cambios.get("ruc")
        if nuevo_ruc and nuevo_ruc != cliente.ruc:
            otro = await svc.cliente_por_ruc(db, usuario.id, nuevo_ruc)
            if otro is not None:
                raise svc.ErrorPreliminar(f"Ya existe un cliente con RUC {nuevo_ruc}.", codigo=409)
        for campo, valor in cambios.items():
            setattr(cliente, campo, valor)
        await db.commit()
        await db.refresh(cliente)
        return cliente
    except svc.ErrorPreliminar as exc:
        raise _http(exc) from exc


@router.delete(
    "/clientes/{cliente_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def borrar_cliente(cliente_id: int, usuario: Usuario, db: Sesion) -> Response:
    """Borra el cliente. Las preliminares ya generadas conservan su copia del cliente."""
    try:
        cliente = await svc.obtener_cliente(db, usuario.id, cliente_id)
    except svc.ErrorPreliminar as exc:
        raise _http(exc) from exc
    await db.delete(cliente)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ───────────────────────────── armado común ─────────────────────────────


async def _cliente_de(
    payload: PreliminarSolicitud | DesdeCalendarioSolicitud, usuario: User, db: AsyncSession,
    *, guardar: bool,
) -> tuple[Cliente, ClienteFacturacion | None]:
    """Cliente de la solicitud: guardado, existente por RUC o nuevo (se guarda si se pide)."""
    if payload.cliente_id is not None:
        guardado = await svc.obtener_cliente(db, usuario.id, payload.cliente_id)
        return svc.cliente_a_modelo(guardado), guardado
    datos = payload.cliente
    assert datos is not None
    existente = await svc.cliente_por_ruc(db, usuario.id, datos.ruc)
    if existente is None and guardar and payload.guardar_cliente:
        existente = await svc.crear_cliente(db, usuario.id, **datos.model_dump())
    cliente = svc.modelo_cliente(datos.ruc, datos.razon_social, datos.direccion)
    return cliente, existente


def _modo_detraccion(
    payload: PreliminarSolicitud | DesdeCalendarioSolicitud,
    guardado: ClienteFacturacion | None,
) -> str:
    """Solicitud > datos escritos en `cliente` > cliente guardado > 'auto'."""
    det = payload.detraccion
    if det is not None and det.aplica:
        return det.aplica
    escrito = payload.cliente
    if escrito is not None and "detraccion" in escrito.model_fields_set:
        return escrito.detraccion
    if guardado is not None and guardado.detraccion in ("auto", "si", "no"):
        return guardado.detraccion
    return "auto"


def _dias_credito(
    payload: PreliminarSolicitud | DesdeCalendarioSolicitud,
    guardado: ClienteFacturacion | None,
    tipo: str | None,
) -> int | None:
    """Solicitud > datos escritos en `cliente` > cliente guardado > mes siguiente.

    `None` = la cuota vence el mismo día del mes siguiente. Un `dias_credito`
    en null explícito en la solicitud también es "mes siguiente". Con la fecha
    de vencimiento o las cuotas escritas a mano no se usa el plazo del cliente.
    Con viajes internos se usa el plazo de internos del cliente si lo tiene.
    """
    if "dias_credito" in payload.model_fields_set:
        return payload.dias_credito
    if payload.fecha_vencimiento is not None or payload.cuotas:
        return None
    escrito = payload.cliente
    if escrito is not None:
        fijados = escrito.model_fields_set
        if tipo == "internos" and "dias_credito_internos" in fijados \
                and escrito.dias_credito_internos:
            return escrito.dias_credito_internos
        if "dias_credito" in fijados:
            return escrito.dias_credito
    return svc.dias_credito_de(guardado, tipo)


def _condiciones(
    payload: PreliminarSolicitud | DesdeCalendarioSolicitud,
    guardado: ClienteFacturacion | None,
    tipo: str | None = None,
) -> dict:
    """Condiciones de la preliminar. `/calcular` y la generación usan esta misma
    función, así la vista previa y el documento generado dan los mismos montos."""
    det = payload.detraccion
    return {
        "formato": payload.formato,
        "fecha_emision": payload.fecha_emision,
        "forma_pago": payload.forma_pago,
        "dias_credito": _dias_credito(payload, guardado, tipo),
        "fecha_vencimiento": payload.fecha_vencimiento,
        "cuotas": payload.cuotas,
        "observacion": payload.observacion,
        "detraccion_modo": _modo_detraccion(payload, guardado),
        "detraccion_porcentaje": det.porcentaje if det else None,
        "igv_porcentaje": payload.igv_porcentaje,
    }


def _resumen(reg: PreliminarFactura) -> dict:
    return {
        "id": reg.id,
        "numero": reg.numero,
        "numero_texto": numero_preliminar_texto(reg.numero),
        "formato": (reg.entrada or {}).get("formato") or FORMATO_DEFECTO,
        "cliente_id": reg.cliente_id,
        "cliente_ruc": reg.cliente_ruc,
        "cliente_razon_social": reg.cliente_razon_social,
        "fecha_emision": reg.fecha_emision,
        "descripcion": reg.descripcion,
        "valor_venta": reg.valor_venta,
        "igv": reg.igv,
        "importe_total": reg.importe_total,
        "detraccion_monto": reg.detraccion_monto,
        "neto_pendiente": reg.neto_pendiente,
        "origen": reg.origen,
        "created_at": reg.created_at,
        "pdf_url": f"/api/preliminares/{reg.id}/pdf",
    }


def _generada(
    guardada: svc.PreliminarGuardada, calendario: dict | None = None
) -> PreliminarGenerada:
    reg, meta = guardada.registro, guardada.descarga
    return PreliminarGenerada(
        **_resumen(reg),
        entrada=reg.entrada,
        calculo=guardada.calculo,
        download_id=meta.download_id,
        download_url=f"/api/documents/{meta.download_id}/download",
        filename=meta.filename,
        size_bytes=meta.size_bytes,
        calendario=calendario,
    )


async def _calculo(entrada) -> tuple[PreliminarCalculado, list[str]]:  # noqa: ANN001
    # El diagramado (revisar que entre en el formato) corre fuera del bucle de eventos.
    return await svc.validar_sin_bloquear(entrada)


# ───────────────────────────── preliminares ─────────────────────────────


@router.post("/calcular", response_model=CalculoRespuesta, dependencies=[Depends(require_csrf)])
async def calcular_preliminar(
    payload: PreliminarSolicitud, usuario: Usuario, db: Sesion
) -> CalculoRespuesta:
    """Calcula la preliminar (montos, letras, detracción, cuotas) sin guardar ni numerar."""
    try:
        cliente, guardado = await _cliente_de(payload, usuario, db, guardar=False)
        emisor = await svc.cargar_datos_emisor(db, usuario.id)
        entrada = svc.armar_entrada(
            emisor, cliente, items=payload.items, **_condiciones(payload, guardado),
        )
        calc, faltantes = await _calculo(entrada)
    except svc.ErrorPreliminar as exc:
        raise _http(exc) from exc
    return CalculoRespuesta(
        entrada=entrada.model_dump(mode="json"), calculo=calc, faltantes=faltantes
    )


@router.post(
    "",
    response_model=PreliminarGenerada,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def generar_preliminar(
    payload: PreliminarSolicitud, usuario: Usuario, db: Sesion
) -> PreliminarGenerada:
    """Genera la preliminar: asigna el número, la guarda y deja el PDF descargable."""
    try:
        cliente, guardado = await _cliente_de(payload, usuario, db, guardar=True)
        emisor = await svc.cargar_datos_emisor(db, usuario.id)
        entrada = svc.armar_entrada(
            emisor, cliente, items=payload.items, **_condiciones(payload, guardado),
        )
        guardada = await svc.generar_y_guardar(
            db, usuario.id, entrada, cliente_id=guardado.id if guardado else None,
            origen="manual",
        )
    except svc.ErrorPreliminar as exc:
        raise _http(exc) from exc
    return _generada(guardada)


async def _entrada_desde_calendario(
    payload: DesdeCalendarioSolicitud, usuario: User, db: AsyncSession, *, guardar: bool,
) -> tuple[PreliminarEntrada, svc.ResultadoCalendario, ClienteFacturacion | None]:
    """Rango, monto del calendario, ítem y entrada de una preliminar desde el calendario.

    La comparten la generación, el cálculo (`solo_calculo`) y la vista previa,
    así las tres dan los mismos montos y la misma descripción.
    """
    rango = svc.resolver_rango(payload.desde, payload.hasta, payload.semanas, payload.anio)
    resultado = await svc.calcular_desde_calendario(
        db, usuario.id, rango, payload.tipo, payload.bus_ids,
        excluir_ingresos=payload.excluir_ingresos,
    )
    if payload.monto is not None:
        resultado.usar_monto(payload.monto)
    item = svc.item_de_calendario(resultado, payload.descripcion)
    cliente, guardado = await _cliente_de(payload, usuario, db, guardar=guardar)
    emisor = await svc.cargar_datos_emisor(db, usuario.id)
    entrada = svc.armar_entrada(
        emisor, cliente, items=[item], **_condiciones(payload, guardado, payload.tipo),
    )
    return entrada, resultado, guardado


def _respuesta_vista_previa(pdf: bytes, entrada: PreliminarEntrada) -> Response:
    """El PDF de la vista previa para verlo en el navegador (no se guarda en caché)."""
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": content_disposition(
                svc.nombre_archivo_vista_previa(entrada), inline=True
            ),
            "Cache-Control": "no-store",
        },
    )


_RESPUESTA_PDF = {200: {"content": {"application/pdf": {}}, "description": "El PDF."}}


@router.post(
    "/vista-previa",
    response_class=Response,
    responses=_RESPUESTA_PDF,
    dependencies=[Depends(require_csrf)],
)
async def vista_previa_preliminar(
    payload: PreliminarSolicitud, usuario: Usuario, db: Sesion
) -> Response:
    """PDF de una preliminar con ítems escritos a mano, sin guardar ni consumir número.

    Recibe lo mismo que `POST /api/preliminares` y falla igual que la
    generación (422 con el mensaje claro). No guarda el cliente nuevo.
    """
    try:
        cliente, guardado = await _cliente_de(payload, usuario, db, guardar=False)
        emisor = await svc.cargar_datos_emisor(db, usuario.id)
        entrada = svc.armar_entrada(
            emisor, cliente, items=payload.items, **_condiciones(payload, guardado),
        )
        pdf = await svc.pdf_vista_previa(entrada)
    except svc.ErrorPreliminar as exc:
        raise _http(exc) from exc
    return _respuesta_vista_previa(pdf, entrada)


@router.post(
    "/desde-calendario/vista-previa",
    response_class=Response,
    responses=_RESPUESTA_PDF,
    dependencies=[Depends(require_csrf)],
)
async def vista_previa_desde_calendario(
    payload: DesdeCalendarioSolicitud, usuario: Usuario, db: Sesion
) -> Response:
    """PDF de una preliminar desde el calendario, sin guardar ni consumir número.

    Recibe lo mismo que `POST /api/preliminares/desde-calendario` (se ignora
    `solo_calculo`) y falla igual que la generación. No guarda el cliente nuevo.
    """
    try:
        entrada, _, _ = await _entrada_desde_calendario(payload, usuario, db, guardar=False)
        pdf = await svc.pdf_vista_previa(entrada)
    except svc.ErrorPreliminar as exc:
        raise _http(exc) from exc
    return _respuesta_vista_previa(pdf, entrada)


@router.post(
    "/desde-calendario",
    response_model=PreliminarGenerada | CalculoRespuesta,
    dependencies=[Depends(require_csrf)],
)
async def generar_desde_calendario(
    payload: DesdeCalendarioSolicitud, usuario: Usuario, db: Sesion, response: Response
) -> PreliminarGenerada | CalculoRespuesta:
    """Preliminar con el monto del calendario (viajes principales o internos).

    Con `solo_calculo=true` devuelve el cálculo sin guardar (para revisar antes).
    En viajes internos, `calendario.ingresos_incluidos` lista cada ingreso extra
    sumado; los que no son del cliente se quitan con `excluir_ingresos`. Con
    `monto` se reemplaza el monto del calendario (`calendario.monto_calendario`
    conserva el calculado y `calendario.avisos` dice la diferencia).
    """
    try:
        entrada, resultado, guardado = await _entrada_desde_calendario(
            payload, usuario, db, guardar=not payload.solo_calculo
        )
        if payload.solo_calculo:
            calc, faltantes = await _calculo(entrada)
            return CalculoRespuesta(
                entrada=entrada.model_dump(mode="json"), calculo=calc, faltantes=faltantes,
                calendario=resultado.como_dict(),
            )
        guardada = await svc.generar_y_guardar(
            db, usuario.id, entrada, cliente_id=guardado.id if guardado else None,
            origen="calendario",
        )
    except svc.ErrorPreliminar as exc:
        raise _http(exc) from exc
    response.status_code = status.HTTP_201_CREATED
    return _generada(guardada, resultado.como_dict())


@router.get("", response_model=list[PreliminarResumen])
async def listar_preliminares(
    usuario: Usuario,
    db: Sesion,
    limite: int = Query(50, ge=1, le=200),
    desplazamiento: int = Query(0, ge=0),
) -> list[dict]:
    """Historial de preliminares del usuario, de la más reciente a la más antigua."""
    registros = await svc.listar_preliminares(
        db, usuario.id, limite=limite, desplazamiento=desplazamiento
    )
    return [_resumen(r) for r in registros]


@router.get("/{preliminar_id}", response_model=PreliminarDetalle)
async def leer_preliminar(preliminar_id: int, usuario: Usuario, db: Sesion) -> PreliminarDetalle:
    try:
        reg = await svc.obtener_preliminar(db, usuario.id, preliminar_id)
    except svc.ErrorPreliminar as exc:
        raise _http(exc) from exc
    return PreliminarDetalle(
        **_resumen(reg), entrada=reg.entrada, calculo=calcular(svc.entrada_de_registro(reg))
    )


@router.get("/{preliminar_id}/pdf")
async def descargar_preliminar(
    preliminar_id: int,
    usuario: Usuario,
    db: Sesion,
    inline: bool = Query(False, description="true: para verla en el navegador."),
) -> Response:
    """Vuelve a dibujar el PDF desde la entrada guardada (no expira)."""
    try:
        reg = await svc.obtener_preliminar(db, usuario.id, preliminar_id)
        pdf = await svc.pdf_de_registro(reg)
    except svc.ErrorPreliminar as exc:
        raise _http(exc) from exc
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": content_disposition(svc.nombre_archivo(reg), inline=inline),
            "Cache-Control": "private, max-age=300",
        },
    )
