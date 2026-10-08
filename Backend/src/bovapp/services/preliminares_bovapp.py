"""Integración del generador de preliminares con BovApp.

El núcleo `bovapp.services.preliminares` es puro (sin BD): recibe una
`PreliminarEntrada` y devuelve el cálculo y el PDF. Este módulo es la capa que
lo conecta con los datos de BovApp:

- Datos del emisor: `business_profiles` (razón social, RUC, dirección,
  provincia y distrito = `ciudad`) + `facturacion_emisor` (departamento,
  urbanización, establecimiento y cuenta de detracciones).
- Clientes de facturación guardados (`facturacion_clientes`), con su plazo
  (`dias_credito`: NULL = el mismo día del mes siguiente) y su detracción
  (auto | si | no).
- Monto desde el calendario: VIAJES PRINCIPALES = suma de la tarifa aplicada
  de cada día trabajado (misma regla que el calendario); VIAJES INTERNOS =
  suma de los ingresos extra del rango, menos los que se excluyen a mano y
  los que se registraron desde una factura (ya facturados y con IGV). Los
  ingresos sumados se devuelven uno por uno para revisarlos. El monto se
  puede reemplazar a mano (`monto`); la respuesta conserva el del calendario.
- Rango pedido por semanas: del primer al último día trabajado de los buses
  dentro de lunes..domingo de esas semanas (lunes a sábado si no hay ninguno).
  Las fechas `desde`/`hasta` explícitas se respetan tal cual, también junto
  con las semanas (el domingo que el cliente cobra con la semana siguiente).
- Las placas van en el orden de la flota (el de la lista de buses de BovApp).
- Historial con correlativo por usuario (`preliminares_factura`) y el PDF
  como documento descargable (`generated_docs`, el mismo mecanismo que usan
  los documentos que genera Sia).
- La herramienta de Sia `generar_preliminar_factura`.

Todo filtra por `user_id`: un usuario nunca ve ni usa datos de otro.
"""
from __future__ import annotations

import asyncio
import logging
import re
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from bovapp.api.calendar import _tarifa_vigente
from bovapp.models import (
    Bus,
    BusinessProfile,
    ClienteFacturacion,
    DailyRecord,
    ExtraIncome,
    FacturacionEmisor,
    PreliminarFactura,
    Tarifa,
)
from bovapp.services.generated_docs import GeneratedDoc, save_generated
from bovapp.services.preliminares import (
    FORMATO_DEFECTO,
    FORMATOS_PDF,
    Cliente,
    CuotaEntrada,
    Detraccion,
    Emisor,
    ErrorCalculo,
    ErrorDiagramacion,
    FormatoPdf,
    Item,
    PreliminarCalculado,
    PreliminarEntrada,
    anio_del_rango,
    anio_por_defecto,
    calcular,
    comprobar_diagramacion,
    descripcion_servicio,
    errores_legibles,
    lunes_a_domingo,
    normalizar_cuenta_detracciones,
    ordenar_semanas,
    renderizar_pdf,
    semanas_sin_tocar,
)
from bovapp.services.preliminares.errores import explicar_error
from bovapp.services.preliminares.formato import (
    fecha_corta,
    monto_miles,
    numero_preliminar_texto,
    redondear,
)
from bovapp.services.timezone import today_lima
from bovapp.services.tool_schemas import TOOLS

logger = logging.getLogger(__name__)

TipoServicio = Literal["principales", "internos"]
NOMBRE_HERRAMIENTA = "generar_preliminar_factura"
MAX_DIAS_RANGO = 400
_REINTENTOS_CORRELATIVO = 5
_RE_RUC = re.compile(r"^\d{11}$")
# Ingresos extra creados al registrar una factura subida: ese monto ya está
# facturado (y trae IGV), así que no se vuelve a cobrar en una preliminar.
_ORIGEN_FACTURA = "factura"

NOMBRES_CAMPOS_EMISOR = {
    "razon_social": "razón social",
    "ruc": "RUC (11 dígitos)",
    "direccion": "dirección fiscal",
    "cuenta_detracciones": "cuenta de detracciones del Banco de la Nación",
}

# Cada dato del emisor (modelo `Emisor`) con el nombre que ve el usuario, para
# decirle cuál no entra en el PDF. En "Mi empresa" el distrito se llama Ciudad.
NOMBRES_EMISOR_EN_PANTALLA = {
    "razon_social": "la razón social",
    "ruc": "el RUC",
    "direccion": "la dirección",
    "urbanizacion": "la urbanización o sector",
    "departamento": "el departamento",
    "provincia": "la provincia",
    "distrito": "el distrito (la ciudad en 'Mi empresa')",
    "establecimiento": "el establecimiento del emisor",
}


class ErrorPreliminar(Exception):
    """Error con un mensaje claro para el usuario (lo transmiten la API y Sia).

    `instruccion` es, aparte, lo que debe hacer la IA que llamó la herramienta
    (no se le muestra al usuario tal cual).
    """

    def __init__(
        self,
        mensaje: str,
        *,
        faltantes: Sequence[str] = (),
        codigo: int = 422,
        instruccion: str | None = None,
    ):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.faltantes = list(faltantes)
        self.codigo = codigo
        self.instruccion = instruccion


def _frase(texto: str) -> str:
    """Mensaje del núcleo ("el año ...") como frase: mayúscula inicial y punto final."""
    texto = (texto or "").strip()
    if not texto:
        return texto
    texto = texto[0].upper() + texto[1:]
    return texto if texto.endswith((".", "?", "!")) else texto + "."


def _normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y con espacios simples (para buscar por nombre)."""
    sin_tildes = unicodedata.normalize("NFKD", texto or "")
    sin_tildes = "".join(c for c in sin_tildes if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", " ", sin_tildes.lower()).split())


def _errores_legibles(exc: ValidationError) -> str:
    return "; ".join(errores_legibles(exc))


# ───────────────────────────── emisor ─────────────────────────────


@dataclass
class DatosEmisor:
    """Datos del emisor combinados del perfil del negocio y de `facturacion_emisor`."""

    razon_social: str | None = None
    ruc: str | None = None
    direccion: str | None = None
    urbanizacion: str | None = None
    distrito: str | None = None
    provincia: str | None = None
    departamento: str | None = None
    establecimiento: str | None = None
    cuenta_detracciones: str | None = None

    def faltantes(self, *, con_detraccion: bool = False) -> list[str]:
        """Campos obligatorios que faltan (claves de `NOMBRES_CAMPOS_EMISOR`)."""
        faltan = []
        if not (self.razon_social or "").strip():
            faltan.append("razon_social")
        if not _RE_RUC.match((self.ruc or "").strip()):
            faltan.append("ruc")
        if not (self.direccion or "").strip():
            faltan.append("direccion")
        if con_detraccion and not (self.cuenta_detracciones or "").strip():
            faltan.append("cuenta_detracciones")
        return faltan

    def a_emisor(self) -> Emisor:
        """El emisor del PDF. Si un dato guardado no entra, `ValidationError`
        (ver `emisor_para_pdf`, que lo explica con los nombres de la pantalla)."""
        return Emisor(
            razon_social=(self.razon_social or "").strip(),
            ruc=(self.ruc or "").strip(),
            direccion=(self.direccion or "").strip(),
            urbanizacion=self.urbanizacion or None,
            departamento=self.departamento or None,
            provincia=self.provincia or None,
            distrito=self.distrito or None,
            establecimiento=self.establecimiento or None,
        )

    def como_dict(self) -> dict[str, Any]:
        return {
            "razon_social": self.razon_social,
            "ruc": self.ruc,
            "direccion": self.direccion,
            "urbanizacion": self.urbanizacion,
            "distrito": self.distrito,
            "provincia": self.provincia,
            "departamento": self.departamento,
            "establecimiento": self.establecimiento,
            "cuenta_detracciones": self.cuenta_detracciones,
        }


def mensaje_faltantes_emisor(faltantes: Sequence[str]) -> str:
    """Qué falta del emisor, en palabras del usuario (sin pantallas que no existen)."""
    partes = []
    del_perfil = [f for f in faltantes if f != "cuenta_detracciones"]
    if del_perfil:
        nombres = ", ".join(NOMBRES_CAMPOS_EMISOR.get(f, f) for f in del_perfil)
        partes.append(
            f"Faltan datos del emisor para la preliminar: {nombres}. Se completan en "
            "'Mi empresa'."
        )
    if "cuenta_detracciones" in faltantes:
        partes.append(
            "Falta la cuenta de detracciones del Banco de la Nación del emisor: esta "
            "preliminar lleva detracción y esa cuenta se imprime en el PDF."
        )
    return " ".join(partes)


def emisor_para_pdf(emisor: DatosEmisor) -> Emisor:
    """El emisor del PDF, o un `ErrorPreliminar` que dice qué dato no entra y dónde corregirlo.

    "Mi empresa" ya no admite más de lo que entra en el PDF, pero un perfil
    guardado antes puede tener, p. ej., una razón social de más de 200
    caracteres. Sin esto, el error salía con los nombres internos
    ("razon_social", "distrito").
    """
    try:
        return emisor.a_emisor()
    except ValidationError as exc:
        partes = []
        for err in exc.errors():
            loc = err.get("loc") or ()
            campo = str(loc[0]) if loc else ""
            nombre = NOMBRES_EMISOR_EN_PANTALLA.get(campo, campo or "un dato")
            valor = err.get("input")
            if err.get("type") == "string_too_long" and isinstance(valor, str):
                maximo = (err.get("ctx") or {}).get("max_length")
                partes.append(f"{nombre} tiene {len(valor)} caracteres (máximo {maximo})")
            else:
                partes.append(f"{nombre}: {explicar_error(err)}")
        raise ErrorPreliminar(
            "Hay datos de tu empresa que no entran en la preliminar: "
            + "; ".join(partes)
            + ". Corrígelos en 'Mi empresa' o en 'Mis datos de facturación'.",
            instruccion=(
                "Dile al usuario qué dato de su empresa no entra en la preliminar y que lo "
                "corrija en 'Mi empresa' de la web; luego vuelve a pedir la preliminar."
            ),
        ) from exc


def error_faltantes_emisor(faltantes: Sequence[str]) -> ErrorPreliminar:
    """Error con el mensaje para el usuario y, aparte, qué hacer para la IA."""
    pasos = []
    if any(f != "cuenta_detracciones" for f in faltantes):
        pasos.append(
            "Dile al usuario qué datos de su empresa faltan y que los complete en 'Mi "
            "empresa' de la web; luego vuelve a pedir la preliminar."
        )
    if "cuenta_detracciones" in faltantes:
        pasos.append(
            "Pídele al usuario el número de su cuenta de detracciones del Banco de la "
            "Nación (11 dígitos; no es el CCI) y vuelve a llamar la herramienta con "
            "`cuenta_detracciones`: se guarda en los datos del emisor."
        )
    return ErrorPreliminar(
        mensaje_faltantes_emisor(faltantes), faltantes=faltantes, instruccion=" ".join(pasos)
    )


async def _perfil(db: AsyncSession, user_id: UUID) -> BusinessProfile | None:
    return (
        await db.execute(select(BusinessProfile).where(BusinessProfile.user_id == user_id))
    ).scalar_one_or_none()


async def _config_emisor(db: AsyncSession, user_id: UUID) -> FacturacionEmisor | None:
    return (
        await db.execute(select(FacturacionEmisor).where(FacturacionEmisor.user_id == user_id))
    ).scalar_one_or_none()


async def cargar_datos_emisor(db: AsyncSession, user_id: UUID) -> DatosEmisor:
    bp = await _perfil(db, user_id)
    cfg = await _config_emisor(db, user_id)
    return DatosEmisor(
        razon_social=bp.razon_social if bp else None,
        ruc=bp.ruc if bp else None,
        direccion=bp.direccion if bp else None,
        distrito=bp.ciudad if bp else None,
        provincia=bp.provincia if bp else None,
        urbanizacion=cfg.urbanizacion if cfg else None,
        departamento=cfg.departamento if cfg else None,
        establecimiento=cfg.establecimiento if cfg else None,
        cuenta_detracciones=cfg.cuenta_detracciones if cfg else None,
    )


# Campo de la API -> (tabla, columna). `distrito` se guarda en `ciudad` del perfil.
_CAMPOS_PERFIL = {
    "razon_social": "razon_social",
    "ruc": "ruc",
    "direccion": "direccion",
    "distrito": "ciudad",
    "provincia": "provincia",
}
_CAMPOS_CONFIG = ("departamento", "urbanizacion", "establecimiento", "cuenta_detracciones")


async def guardar_datos_emisor(
    db: AsyncSession, user_id: UUID, cambios: dict[str, Any], *, confirmar: bool = True
) -> DatosEmisor:
    """Actualiza los campos recibidos (parche parcial) y devuelve los datos completos."""
    if any(k in cambios for k in _CAMPOS_PERFIL):
        bp = await _perfil(db, user_id)
        if bp is None:
            bp = BusinessProfile(user_id=user_id)
            db.add(bp)
        for campo, columna in _CAMPOS_PERFIL.items():
            if campo in cambios:
                setattr(bp, columna, cambios[campo])
    if any(k in cambios for k in _CAMPOS_CONFIG):
        cfg = await _config_emisor(db, user_id)
        if cfg is None:
            cfg = FacturacionEmisor(user_id=user_id)
            db.add(cfg)
        for campo in _CAMPOS_CONFIG:
            if campo in cambios:
                setattr(cfg, campo, cambios[campo])
    if confirmar:
        await db.commit()
    else:
        await db.flush()
    return await cargar_datos_emisor(db, user_id)


# ───────────────────────────── clientes ─────────────────────────────


async def listar_clientes(db: AsyncSession, user_id: UUID) -> list[ClienteFacturacion]:
    res = await db.execute(
        select(ClienteFacturacion)
        .where(ClienteFacturacion.user_id == user_id)
        .order_by(ClienteFacturacion.razon_social, ClienteFacturacion.id)
    )
    return list(res.scalars().all())


async def obtener_cliente(
    db: AsyncSession, user_id: UUID, cliente_id: int
) -> ClienteFacturacion:
    cliente = await db.get(ClienteFacturacion, cliente_id)
    if cliente is None or cliente.user_id != user_id:
        raise ErrorPreliminar("Cliente no encontrado", codigo=404)
    return cliente


async def cliente_por_ruc(db: AsyncSession, user_id: UUID, ruc: str) -> ClienteFacturacion | None:
    return (
        await db.execute(
            select(ClienteFacturacion)
            .where(ClienteFacturacion.user_id == user_id)
            .where(ClienteFacturacion.ruc == ruc.strip())
        )
    ).scalar_one_or_none()


def _lista_clientes_texto(clientes: Sequence[ClienteFacturacion]) -> str:
    if not clientes:
        return "No hay clientes de facturación guardados."
    return "Clientes guardados: " + "; ".join(
        f"{c.razon_social} (RUC {c.ruc})" for c in clientes
    ) + "."


def _parece_ruc(texto: str) -> bool:
    """"20888888882" o "20-888888882": 11 dígitos con, a lo más, espacios, puntos o guiones."""
    return len(re.sub(r"\D", "", texto)) == 11 and bool(re.fullmatch(r"[\d\s.-]+", texto))


_INSTRUCCION_CLIENTE_NUEVO = (
    "Si el usuario quiere crear el cliente, pídele el RUC, la razón social y la dirección "
    "y vuelve a llamar la herramienta con `cliente_ruc`, `cliente_razon_social` y "
    "`cliente_direccion`."
)


async def buscar_cliente(db: AsyncSession, user_id: UUID, texto: str) -> ClienteFacturacion:
    """Busca un cliente guardado por RUC (11 dígitos) o por parte de su razón social."""
    texto = (texto or "").strip()
    clientes = await listar_clientes(db, user_id)
    if not texto:
        # Sin cliente: si hay uno solo guardado, es ese.
        if len(clientes) == 1:
            return clientes[0]
        raise ErrorPreliminar(
            "Indica el cliente (RUC o razón social). " + _lista_clientes_texto(clientes),
            faltantes=["cliente"],
            instruccion="Pregúntale al usuario para qué cliente es la preliminar.",
        )
    if _parece_ruc(texto):
        solo_digitos = re.sub(r"\D", "", texto)
        for c in clientes:
            if c.ruc == solo_digitos:
                return c
        raise ErrorPreliminar(
            f"No hay un cliente guardado con RUC {solo_digitos}. Para crearlo hacen falta su "
            "razón social y su dirección. " + _lista_clientes_texto(clientes),
            faltantes=["cliente_razon_social", "cliente_direccion"],
            instruccion=_INSTRUCCION_CLIENTE_NUEVO,
        )
    buscado = _normalizar(texto)
    coinciden = [c for c in clientes if buscado and buscado in _normalizar(c.razon_social)]
    if not coinciden:
        palabras = buscado.split()
        coinciden = [
            c for c in clientes
            if palabras and all(p in _normalizar(c.razon_social) for p in palabras)
        ]
    if len(coinciden) == 1:
        return coinciden[0]
    if len(coinciden) > 1:
        raise ErrorPreliminar(
            f"Hay varios clientes que coinciden con '{texto}': "
            + "; ".join(f"{c.razon_social} (RUC {c.ruc})" for c in coinciden)
            + ". Indica el RUC.",
            faltantes=["cliente"],
            instruccion=(
                "Pregúntale al usuario cuál de esos clientes es y pasa su RUC en `cliente`."
            ),
        )
    raise ErrorPreliminar(
        f"No encontré un cliente guardado que coincida con '{texto}'. Para crearlo hacen "
        "falta su RUC, razón social y dirección. " + _lista_clientes_texto(clientes),
        faltantes=["cliente_ruc", "cliente_razon_social", "cliente_direccion"],
        instruccion=_INSTRUCCION_CLIENTE_NUEVO,
    )


def modelo_cliente(ruc: str, razon_social: str, direccion: str) -> Cliente:
    """Valida los datos de un cliente (RUC de 11 dígitos, largos máximos)."""
    try:
        return Cliente(ruc=ruc, razon_social=razon_social, direccion=direccion)
    except ValidationError as exc:
        raise ErrorPreliminar(
            f"Los datos del cliente no son válidos: {_errores_legibles(exc)}"
        ) from exc


async def crear_cliente(
    db: AsyncSession,
    user_id: UUID,
    *,
    ruc: str,
    razon_social: str,
    direccion: str,
    dias_credito: int | None = None,
    dias_credito_internos: int | None = None,
    detraccion: str = "auto",
    confirmar: bool = True,
) -> ClienteFacturacion:
    datos = modelo_cliente(ruc.strip(), razon_social.strip(), direccion.strip())
    if await cliente_por_ruc(db, user_id, datos.ruc) is not None:
        raise ErrorPreliminar(f"Ya existe un cliente con RUC {datos.ruc}.", codigo=409)
    cliente = ClienteFacturacion(
        user_id=user_id,
        ruc=datos.ruc,
        razon_social=datos.razon_social,
        direccion=datos.direccion,
        dias_credito=dias_credito,
        dias_credito_internos=dias_credito_internos,
        detraccion=detraccion,
    )
    # Punto de guardado: si otro pedido creó el mismo RUC a la vez, solo se
    # deshace este INSERT (no lo que la sesión tenga pendiente, p. ej. el
    # mensaje del chat que está en curso).
    try:
        async with db.begin_nested():
            db.add(cliente)
    except IntegrityError as exc:
        raise ErrorPreliminar(f"Ya existe un cliente con RUC {datos.ruc}.", codigo=409) from exc
    if confirmar:
        await db.commit()
        await db.refresh(cliente)
    return cliente


def cliente_a_modelo(cliente: ClienteFacturacion) -> Cliente:
    return modelo_cliente(cliente.ruc, cliente.razon_social, cliente.direccion)


def dias_credito_de(cliente: ClienteFacturacion | None, tipo: str | None) -> int | None:
    """Plazo por defecto del cliente guardado (y su plazo de viajes internos).

    `None` = la cuota vence el mismo día del mes siguiente a la emisión (lo
    habitual, y lo que se usa sin cliente guardado); un número = esos días.
    """
    if cliente is None:
        return None
    if tipo == "internos" and cliente.dias_credito_internos:
        return cliente.dias_credito_internos
    return cliente.dias_credito


# ───────────────────────────── calendario ─────────────────────────────


@dataclass(frozen=True)
class RangoPedido:
    """Rango que se pidió para una preliminar desde el calendario.

    - Por fechas (`semanas` vacío): `desde` y `hasta` se respetan tal cual.
    - Por semanas: `desde`..`hasta` es la ventana donde se buscan los días
      trabajados (lunes de la primera semana a domingo de la última, salvo los
      extremos que el usuario fijó a mano: `desde_fijo` / `hasta_fijo`).
    """

    desde: date
    hasta: date
    semanas: tuple[tuple[int, int], ...] = ()
    desde_fijo: bool = True
    hasta_fijo: bool = True

    @property
    def por_semanas(self) -> bool:
        return bool(self.semanas)

    @property
    def numeros_semana(self) -> list[int] | None:
        return [n for _, n in self.semanas] or None


@dataclass
class ResultadoCalendario:
    """Monto calculado desde el calendario para un rango y un tipo de viaje."""

    tipo: TipoServicio
    desde: date
    hasta: date
    monto: Decimal
    placas: list[str]
    detalle: list[dict[str, Any]] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    # Viajes internos: cada ingreso extra sumado (para que se pueda revisar).
    ingresos: list[dict[str, Any]] = field(default_factory=list)
    # Números de semana pedidos, en orden (None si el rango se pidió por fechas).
    semanas: list[int] | None = None
    # Lo que da el calendario; `monto` puede reemplazarse a mano (`usar_monto`).
    monto_calendario: Decimal | None = None

    def __post_init__(self) -> None:
        if self.monto_calendario is None:
            self.monto_calendario = self.monto

    @property
    def monto_manual(self) -> bool:
        return self.monto != self.monto_calendario

    def usar_monto(self, monto: Decimal) -> None:
        """Reemplaza el monto del calendario por uno indicado a mano (sin IGV)."""
        calendario = self.monto_calendario or Decimal("0")
        self.monto = redondear(monto)
        diferencia = self.monto - calendario
        if diferencia:
            sentido = "menos" if diferencia < 0 else "más"
            self.avisos.append(
                f"Se usó el monto indicado, S/ {monto_miles(self.monto)}, en lugar del que da "
                f"el calendario, S/ {monto_miles(calendario)} (S/ {monto_miles(abs(diferencia))} "
                f"{sentido})."
            )

    def como_dict(self) -> dict[str, Any]:
        datos = {
            "tipo": self.tipo,
            "desde": self.desde.isoformat(),
            "hasta": self.hasta.isoformat(),
            "semanas": self.semanas,
            "monto": str(self.monto),
            "monto_calendario": str(self.monto_calendario),
            "unidades": self.placas,
            "detalle_por_bus": self.detalle,
            "avisos": self.avisos,
        }
        if self.tipo == "internos":
            datos["ingresos_incluidos"] = self.ingresos
        return datos


async def buses_del_usuario(db: AsyncSession, user_id: UUID) -> list[Bus]:
    """Buses del usuario en el orden de la flota (el mismo de la lista de buses y
    del calendario de BovApp: orden de alta)."""
    res = await db.execute(select(Bus).where(Bus.user_id == user_id).order_by(Bus.id))
    return list(res.scalars().all())


async def resolver_buses(db: AsyncSession, user_id: UUID, textos: Sequence[str]) -> list[Bus]:
    """Buses por alias o placa (sin distinguir mayúsculas), en el orden de la flota."""
    buses = await buses_del_usuario(db, user_id)
    por_clave: dict[str, Bus] = {}
    for b in buses:
        por_clave[b.alias.strip().lower()] = b
        por_clave[b.placa.strip().lower()] = b
        por_clave[b.placa.replace("-", "").strip().lower()] = b
    elegidos: set[int] = set()
    desconocidos: list[str] = []
    for t in textos:
        clave = str(t).strip().lower()
        bus = por_clave.get(clave) or por_clave.get(clave.replace("-", ""))
        if bus is None:
            desconocidos.append(str(t))
        else:
            elegidos.add(bus.id)
    if desconocidos:
        disponibles = ", ".join(f"{b.alias} ({b.placa})" for b in buses) or "ninguno"
        raise ErrorPreliminar(
            f"No reconozco los buses {', '.join(desconocidos)}. Buses disponibles: {disponibles}."
        )
    return [b for b in buses if b.id in elegidos]


async def calcular_desde_calendario(
    db: AsyncSession,
    user_id: UUID,
    rango: RangoPedido,
    tipo: TipoServicio,
    bus_ids: Sequence[int] | None = None,
    *,
    excluir_ingresos: Sequence[int] | None = None,
) -> ResultadoCalendario:
    """Suma del rango: tarifas de los días trabajados o ingresos extra.

    - Rango por semanas (`rango.por_semanas`): va del primer al último día con
      trabajo dentro de la ventana (lunes..domingo de las semanas): días
      trabajados de los buses elegidos (o de todos) y, en viajes internos,
      también los días con ingresos sumados. Así un feriado al inicio hace
      empezar el rango el martes, una semana corta termina el jueves y un
      domingo trabajado al final se incluye (con aviso). Sin ningún día con
      trabajo, el rango es de lunes a sábado. Los extremos fijados a mano
      (`desde_fijo`, `hasta_fijo`) se respetan tal cual.
    - Rango por fechas: exactamente `desde`..`hasta`.
    - `excluir_ingresos` (solo internos): ids de ingresos extra que no son de
      este cliente. Los ingresos creados desde una factura nunca se suman.
    - Las placas y el detalle van en el orden de la flota.
    """
    ventana_desde, ventana_hasta = rango.desde, rango.hasta
    if ventana_hasta < ventana_desde:
        raise ErrorPreliminar("La fecha 'hasta' es anterior a 'desde'.")
    if (ventana_hasta - ventana_desde).days > MAX_DIAS_RANGO:
        raise ErrorPreliminar(f"El rango no puede pasar de {MAX_DIAS_RANGO} días.")
    if tipo not in ("principales", "internos"):
        raise ErrorPreliminar("El tipo debe ser 'principales' o 'internos'.")
    if excluir_ingresos and tipo != "internos":
        raise ErrorPreliminar("`excluir_ingresos` solo se usa con viajes internos.")

    todos = await buses_del_usuario(db, user_id)
    if bus_ids:
        por_id = {b.id: b for b in todos}
        faltan = [i for i in dict.fromkeys(bus_ids) if i not in por_id]
        if faltan:
            raise ErrorPreliminar(f"Buses no encontrados: {faltan}", codigo=404)
        pedidos = set(bus_ids)
        # Orden de la flota, no el orden en que llegaron los ids.
        buses = [b for b in todos if b.id in pedidos]
    else:
        buses = todos
    if not buses:
        raise ErrorPreliminar("No hay buses registrados.")
    ids = [b.id for b in buses]
    alias = {b.id: b.alias for b in buses}
    placa = {b.id: b.placa for b in buses}

    monto_bus: dict[int, Decimal] = {b.id: Decimal("0") for b in buses}
    cuenta_bus: dict[int, int] = {b.id: 0 for b in buses}
    avisos: list[str] = []
    ingresos: list[dict[str, Any]] = []
    fechas_ingresos: set[date] = set()

    # Días trabajados de los buses en la ventana (misma regla que el calendario:
    # `DailyRecord.trabajado` en verdadero). Definen el rango pedido por semanas
    # y, en viajes principales, el monto.
    registros = (
        await db.execute(
            select(DailyRecord)
            .options(selectinload(DailyRecord.tarifa_aplicada))
            .where(DailyRecord.user_id == user_id)
            .where(DailyRecord.bus_id.in_(ids))
            .where(DailyRecord.fecha >= ventana_desde)
            .where(DailyRecord.fecha <= ventana_hasta)
            .where(DailyRecord.trabajado.is_(True))
            .order_by(DailyRecord.fecha, DailyRecord.bus_id)
        )
    ).scalars().all()
    dias_trabajados = {r.fecha for r in registros}

    if tipo == "principales":
        tarifas = (
            await db.execute(
                select(Tarifa)
                .where(Tarifa.user_id == user_id)
                .where(Tarifa.bus_id.in_(ids))
                .where(Tarifa.fecha_inicio <= ventana_hasta)
                .where(or_(Tarifa.fecha_fin.is_(None), Tarifa.fecha_fin >= ventana_desde))
                .order_by(Tarifa.fecha_inicio.desc())
            )
        ).scalars().all()
        tarifas_bus: dict[int, list[Tarifa]] = {i: [] for i in ids}
        for t in tarifas:
            tarifas_bus[t.bus_id].append(t)
        for r in registros:
            # Misma regla que el calendario (api/calendar.py): la tarifa guardada en
            # el día y, si no hay, la tarifa vigente del bus en esa fecha.
            if r.tarifa_aplicada is not None:
                tarifa = r.tarifa_aplicada
            else:
                tarifa = _tarifa_vigente(tarifas_bus[r.bus_id], r.fecha)
            if tarifa is None:
                avisos.append(
                    f"El {fecha_corta(r.fecha)} el bus {alias[r.bus_id]} figura como "
                    "trabajado pero no tiene tarifa: no se sumó."
                )
                continue
            monto_bus[r.bus_id] += tarifa.valor
            cuenta_bus[r.bus_id] += 1
    else:
        extras = (
            await db.execute(
                select(ExtraIncome)
                .where(ExtraIncome.user_id == user_id)
                .where(ExtraIncome.bus_id.in_(ids))
                .where(ExtraIncome.fecha >= ventana_desde)
                .where(ExtraIncome.fecha <= ventana_hasta)
                .order_by(ExtraIncome.fecha, ExtraIncome.id)
            )
        ).scalars().all()
        excluir = set(excluir_ingresos or [])
        no_encontrados = excluir - {e.id for e in extras}
        if no_encontrados:
            raise ErrorPreliminar(
                "No hay ingresos extra con id "
                f"{', '.join(str(i) for i in sorted(no_encontrados))} en el rango y los buses "
                "elegidos."
            )
        for e in extras:
            if e.id in excluir:
                continue
            if e.created_by == _ORIGEN_FACTURA:
                avisos.append(
                    f"No se sumó el ingreso extra del {fecha_corta(e.fecha)} del bus "
                    f"{alias[e.bus_id]} ('{e.descripcion}', S/ {monto_miles(e.monto)}) porque "
                    "se registró desde una factura: ya está facturado y su monto incluye IGV."
                )
                continue
            monto_bus[e.bus_id] += e.monto
            cuenta_bus[e.bus_id] += 1
            fechas_ingresos.add(e.fecha)
            ingresos.append({
                "id": e.id,
                "fecha": e.fecha.isoformat(),
                "bus": alias[e.bus_id],
                "placa": placa[e.bus_id],
                "descripcion": e.descripcion,
                "monto": str(Decimal(e.monto).quantize(Decimal("0.01"))),
            })

    desde, hasta = ventana_desde, ventana_hasta
    if rango.por_semanas:
        desde, hasta = _ajustar_al_trabajo(rango, dias_trabajados, fechas_ingresos, avisos)

    clave_cuenta = "dias_trabajados" if tipo == "principales" else "ingresos_extra"
    detalle = [
        {
            "bus_id": b.id,
            "alias": b.alias,
            "placa": b.placa,
            clave_cuenta: cuenta_bus[b.id],
            "monto": str(monto_bus[b.id].quantize(Decimal("0.01"))),
        }
        for b in buses
        if cuenta_bus[b.id] > 0
    ]
    total = sum(monto_bus.values(), Decimal("0")).quantize(Decimal("0.01"))
    placas = [b.placa for b in buses if cuenta_bus[b.id] > 0]
    return ResultadoCalendario(
        tipo, desde, hasta, total, placas, detalle, avisos, ingresos,
        semanas=rango.numeros_semana,
    )


def _ajustar_al_trabajo(
    rango: RangoPedido,
    dias_trabajados: set[date],
    fechas_ingresos: set[date],
    avisos: list[str],
) -> tuple[date, date]:
    """Rango por semanas: del primer al último día con trabajo de la ventana.

    Días con trabajo = días trabajados de los buses (y, en viajes internos,
    los días con ingresos sumados). Sin ninguno: de lunes a sábado (o desde el
    extremo fijado a mano). Revisa que el rango final corresponda a las
    semanas pedidas: un día de otra semana es un error; una semana pedida sin
    días es un error si las dos fechas se fijaron a mano y, si no, un aviso.
    """
    dias_con_trabajo = dias_trabajados | fechas_ingresos
    sabado = rango.hasta - timedelta(days=1)
    if rango.desde_fijo:
        desde = rango.desde
    else:
        desde = min(dias_con_trabajo) if dias_con_trabajo else rango.desde
    if rango.hasta_fijo:
        hasta = rango.hasta
    else:
        hasta = max(dias_con_trabajo) if dias_con_trabajo else max(sabado, desde)
    if hasta < desde:
        raise ErrorPreliminar("La fecha 'hasta' es anterior a 'desde'.")

    try:
        sin_tocar = semanas_sin_tocar(desde, hasta, rango.semanas)
    except ValueError as exc:
        raise ErrorPreliminar(_frase(str(exc))) from exc
    if sin_tocar:
        numeros = [str(n) for _, n in sin_tocar]
        if len(numeros) == 1:
            cuales, tiene, pidio = f"la semana {numeros[0]}", "tiene", "se pidió"
        else:
            cuales = f"las semanas {', '.join(numeros[:-1])} y {numeros[-1]}"
            tiene, pidio = "tienen", "se pidieron"
        if rango.desde_fijo and rango.hasta_fijo:
            raise ErrorPreliminar(
                f"El rango del {fecha_corta(desde)} al {fecha_corta(hasta)} no toca "
                f"{cuales}, que {pidio} en la preliminar."
            )
        if dias_con_trabajo:
            avisos.append(
                f"{cuales[0].upper()}{cuales[1:]} no {tiene} días trabajados en el "
                f"calendario de los buses elegidos: el rango va del {fecha_corta(desde)} al "
                f"{fecha_corta(hasta)}."
            )

    if not rango.hasta_fijo and hasta.weekday() == 6 and hasta in dias_con_trabajo:
        que = "días trabajados" if hasta in dias_trabajados else "ingresos extra"
        avisos.append(
            f"Se incluyó el domingo {fecha_corta(hasta)} porque tiene {que}: el rango "
            f"va hasta el {fecha_corta(hasta)}."
        )
    return desde, hasta


def _texto_semanas(orden: Sequence[tuple[int, int]]) -> str:
    """`[(2026, 52)]` -> "la semana 52 de 2026"; `[(2026, 53), (2027, 1)]` ->
    "las semanas 53 de 2026 y 1 de 2027"."""
    anios = {a for a, _ in orden}
    partes = ([str(n) for _, n in orden] if len(anios) == 1
              else [f"{n} de {a}" for a, n in orden])
    lista = partes[0] if len(partes) == 1 else f"{', '.join(partes[:-1])} y {partes[-1]}"
    cola = f" de {orden[0][0]}" if len(anios) == 1 else ""
    return f"{'la semana' if len(orden) == 1 else 'las semanas'} {lista}{cola}"


def _revisar_anio_de_la_fecha(
    clave: str, fecha: date, orden: Sequence[tuple[int, int]], lunes: date, domingo: date
) -> None:
    """Error claro si `desde`/`hasta` cae en esas semanas pero de otro año.

    Pasa cuando el año (`anio`) no es el de las fechas (p. ej. la IA manda el
    año actual con una fecha del año anterior): sin esto la ventana abarcaba
    un año entero y el error decía que la semana 52 no era la semana 52.
    """
    def en_las_semanas(dia: date) -> bool:
        return lunes - timedelta(days=1) <= dia <= domingo

    if en_las_semanas(fecha):
        return
    for anio in sorted({lunes.year, domingo.year} - {fecha.year}):
        try:
            movida = fecha.replace(year=anio)
        except ValueError:  # 29 de febrero en un año que no es bisiesto
            movida = fecha.replace(year=anio, day=28)
        if en_las_semanas(movida):
            break
    else:
        return  # no es cosa del año: lo revisan los demás controles
    if fecha.weekday() == 6:
        anio_f, semana_f, _ = (fecha + timedelta(days=1)).isocalendar()
        de_que = f"es el domingo anterior a la semana {semana_f} de {anio_f}"
    else:
        anio_f, semana_f, _ = fecha.isocalendar()
        de_que = f"es de la semana {semana_f} de {anio_f}"
    raise ErrorPreliminar(
        f"La fecha '{clave}' ({fecha_corta(fecha)}) {de_que}, pero se pidió "
        f"{_texto_semanas(orden)} (del {fecha_corta(lunes)} al {fecha_corta(domingo)}): "
        "revisa el año.",
        instruccion=(
            "Confirma con el usuario el año de las semanas; si no lo dijo, omite `anio` "
            "(se toma el de las fechas)."
        ),
    )


def resolver_rango(
    desde: date | None,
    hasta: date | None,
    semanas: Sequence[int] | None,
    anio: int | None,
) -> RangoPedido:
    """Rango pedido por fechas, por semanas ISO o por semanas con fechas fijadas a mano.

    - Por semanas: la ventana va del lunes de la primera al domingo de la
      última; `calcular_desde_calendario` la ajusta a los días trabajados.
      Las semanas deben ser seguidas y pueden cruzar el año (`anio` es el de
      la primera semana; si se omite, el de las fechas indicadas o el de su
      aparición más reciente).
    - Semanas con `desde` y/o `hasta`: esas fechas se respetan tal cual (p. ej.
      `desde` = domingo 21/12/2025 con `semanas=[52]`, el domingo que el
      cliente cobra con la semana siguiente) y el texto usa las semanas.
    - Solo fechas: `desde` y `hasta`, tal cual.
    """
    if semanas:
        try:
            if anio:
                anio_real = anio
            elif desde is not None:
                anio_real = anio_del_rango(desde)
            else:
                anio_real = anio_por_defecto(semanas, hasta or today_lima())
            orden = ordenar_semanas(anio_real, semanas)
            lunes, domingo = lunes_a_domingo(orden)
        except ValueError as exc:
            raise ErrorPreliminar(_frase(str(exc))) from exc
        for clave, fecha in (("desde", desde), ("hasta", hasta)):
            if fecha is not None:
                _revisar_anio_de_la_fecha(clave, fecha, orden, lunes, domingo)
        if desde is not None and desde > domingo:
            raise ErrorPreliminar(
                f"La fecha 'desde' ({fecha_corta(desde)}) es posterior a las semanas pedidas "
                f"(terminan el {fecha_corta(domingo)})."
            )
        if hasta is not None and hasta < lunes - timedelta(days=1):
            raise ErrorPreliminar(
                f"La fecha 'hasta' ({fecha_corta(hasta)}) es anterior a las semanas pedidas "
                f"(empiezan el {fecha_corta(lunes)})."
            )
        return RangoPedido(
            desde or lunes, hasta or domingo, tuple(orden),
            desde_fijo=desde is not None, hasta_fijo=hasta is not None,
        )
    if desde is None or hasta is None:
        raise ErrorPreliminar("Indica el rango: 'desde' y 'hasta', o las semanas.")
    return RangoPedido(desde, hasta)


# ───────────────────────────── armado y generación ─────────────────────────────


def armar_entrada(
    emisor: DatosEmisor,
    cliente: Cliente,
    *,
    items: Sequence[Item],
    fecha_emision: date | None = None,
    forma_pago: Literal["credito", "contado"] = "credito",
    dias_credito: int | None = None,
    fecha_vencimiento: date | None = None,
    cuotas: Sequence[CuotaEntrada] | None = None,
    observacion: str | None = None,
    detraccion_modo: Literal["auto", "si", "no"] = "auto",
    detraccion_porcentaje: Decimal | None = None,
    igv_porcentaje: Decimal | None = None,
    numero: int | None = None,
    formato: FormatoPdf = FORMATO_DEFECTO,
) -> PreliminarEntrada:
    """Arma la entrada del núcleo con los datos del emisor guardados.

    Sin `dias_credito` ni `fecha_vencimiento`, la cuota vence el mismo día del
    mes siguiente a la emisión. La fecha de emisión por defecto es hoy en Lima.
    """
    faltan = emisor.faltantes()
    if faltan:
        raise error_faltantes_emisor(faltan)
    emisor_pdf = emisor_para_pdf(emisor)
    try:
        opciones: dict[str, Any] = {
            "aplica": detraccion_modo,
            "cuenta_banco_nacion": emisor.cuenta_detracciones or None,
        }
        if detraccion_porcentaje is not None:
            opciones["porcentaje"] = detraccion_porcentaje
        det = Detraccion.model_validate(opciones)
        datos: dict[str, Any] = {
            "numero_preliminar": numero,
            "formato": formato,
            "emisor": emisor_pdf,
            "cliente": cliente,
            "fecha_emision": fecha_emision or today_lima(),
            "items": list(items),
            "detraccion": det,
            "forma_pago": forma_pago,
            "dias_credito": dias_credito,
            "fecha_vencimiento": fecha_vencimiento,
            "cuotas": list(cuotas) if cuotas else None,
            "observacion": observacion or None,
        }
        if igv_porcentaje is not None:
            datos["igv_porcentaje"] = igv_porcentaje
        return PreliminarEntrada.model_validate(datos)
    except ValidationError as exc:
        raise ErrorPreliminar(f"Datos no válidos: {_errores_legibles(exc)}") from exc


def calcular_y_validar(
    entrada: PreliminarEntrada, *, diagramar: bool = True
) -> tuple[PreliminarCalculado, list[str]]:
    """Calcula, verifica que entra en el formato y devuelve los datos que faltan.

    Nunca deja escapar un `ValueError`: todo error sale como `ErrorPreliminar`
    (422) con un mensaje claro, antes de guardar o numerar nada. Con
    `diagramar=False` solo hace las cuentas (es instantáneo): sirve cuando a
    continuación se dibuja el PDF, que ya revisa que el contenido entre.
    Diagramar mide miles de textos: desde una ruta async, usa
    `validar_sin_bloquear`.
    """
    try:
        calc = calcular(entrada)
        if diagramar:
            comprobar_diagramacion(entrada, calc)
    except ErrorCalculo as exc:
        raise ErrorPreliminar(f"La preliminar no cuadra: {exc}.") from exc
    except ErrorDiagramacion as exc:
        raise ErrorPreliminar(_frase(str(exc))) from exc
    except ValueError as exc:
        raise ErrorPreliminar(f"No se pudo calcular la preliminar: {exc}.") from exc
    faltantes = []
    if calc.detraccion is not None and not calc.detraccion.cuenta_banco_nacion:
        faltantes.append("cuenta_detracciones")
    return calc, faltantes


async def _en_hilo[T](funcion: Callable[..., T], *args: Any) -> T:
    """Corre el diagramado o el dibujo del PDF fuera del bucle de eventos.

    Con muchos ítems largos tardan segundos; dentro del bucle frenarían todas
    las demás solicitudes del proceso. Con PyMuPDF es seguro: cada llamada
    crea y usa su propio documento en un solo hilo, PyMuPDF no suelta el GIL
    mientras trabaja MuPDF (dos hilos nunca están dentro de MuPDF a la vez) y
    sus ligaduras usan un contexto de MuPDF por hilo.
    """
    return await asyncio.to_thread(funcion, *args)


async def validar_sin_bloquear(
    entrada: PreliminarEntrada,
) -> tuple[PreliminarCalculado, list[str]]:
    """`calcular_y_validar` (con el diagramado) fuera del bucle de eventos."""
    return await _en_hilo(calcular_y_validar, entrada)


def _dibujar(entrada: PreliminarEntrada, calc: PreliminarCalculado | None = None) -> bytes:
    try:
        return renderizar_pdf(entrada, calc)
    except ValueError as exc:  # ErrorDiagramacion (no entra) o ErrorCalculo (no cuadra)
        raise ErrorPreliminar(_frase(str(exc))) from exc


async def _siguiente_numero(db: AsyncSession, user_id: UUID) -> int:
    actual = (
        await db.execute(
            select(func.max(PreliminarFactura.numero)).where(PreliminarFactura.user_id == user_id)
        )
    ).scalar_one_or_none()
    return int(actual or 0) + 1


@dataclass
class PreliminarGuardada:
    registro: PreliminarFactura
    calculo: PreliminarCalculado
    pdf: bytes
    descarga: GeneratedDoc


async def generar_y_guardar(
    db: AsyncSession,
    user_id: UUID,
    entrada: PreliminarEntrada,
    *,
    cliente_id: int | None,
    origen: str,
) -> PreliminarGuardada:
    """Asigna el correlativo, dibuja el PDF, guarda el historial y lo deja descargable.

    Antes de guardar verifica que no falte nada (p. ej. la cuenta de
    detracciones cuando la detracción aplica) y dibuja el PDF (fuera del bucle
    de eventos), que también revisa que el contenido entre en el formato: si
    algo falla, no se guarda nada ni se usa el número. Se diagrama una sola
    vez, al dibujar.
    """
    _, faltantes = calcular_y_validar(entrada, diagramar=False)
    if faltantes:
        raise error_faltantes_emisor(faltantes)

    for intento in range(_REINTENTOS_CORRELATIVO):
        numero = await _siguiente_numero(db, user_id)
        con_numero = entrada.model_copy(update={"numero_preliminar": numero})
        calc, _ = calcular_y_validar(con_numero, diagramar=False)
        pdf = await _en_hilo(_dibujar, con_numero, calc)
        registro = PreliminarFactura(
            user_id=user_id,
            numero=numero,
            cliente_id=cliente_id,
            cliente_ruc=con_numero.cliente.ruc,
            cliente_razon_social=con_numero.cliente.razon_social,
            fecha_emision=con_numero.fecha_emision,
            descripcion=con_numero.items[0].descripcion,
            valor_venta=calc.valor_venta,
            igv=calc.igv,
            importe_total=calc.importe_total,
            detraccion_monto=calc.detraccion.monto if calc.detraccion else None,
            neto_pendiente=calc.monto_neto_pendiente,
            entrada=con_numero.model_dump(mode="json"),
            origen=origen,
        )
        # Punto de guardado: si otro pedido tomó el mismo número, solo se deshace
        # este INSERT y se reintenta; lo demás pendiente en la sesión (p. ej. la
        # conversación y el mensaje del chat en curso) se conserva.
        try:
            async with db.begin_nested():
                db.add(registro)
        except IntegrityError:
            logger.info("Correlativo %s ocupado (intento %s), reintento", numero, intento + 1)
            continue
        await db.commit()
        await db.refresh(registro)
        descarga = save_generated(pdf, filename=nombre_archivo(registro), format="pdf")
        return PreliminarGuardada(registro, calc, pdf, descarga)
    raise ErrorPreliminar("No se pudo asignar el número de la preliminar. Inténtalo de nuevo.",
                          codigo=409)


def entrada_de_registro(registro: PreliminarFactura) -> PreliminarEntrada:
    return PreliminarEntrada.model_validate(registro.entrada)


async def pdf_de_registro(registro: PreliminarFactura) -> bytes:
    """Vuelve a dibujar el PDF desde la entrada guardada (mismo resultado).

    El PDF no se guarda: se dibuja cada vez, fuera del bucle de eventos (ver
    `_en_hilo`). Si la entrada guardada ya no se puede leer o dibujar (por
    ejemplo, tras un cambio del formato), lanza `ErrorPreliminar` (422) con el
    motivo, nunca un error interno.
    """
    try:
        entrada = entrada_de_registro(registro)
    except ValidationError as exc:
        raise ErrorPreliminar(
            f"La preliminar guardada ya no es válida: {_errores_legibles(exc)}"
        ) from exc
    return await _en_hilo(_dibujar, entrada)


def nombre_archivo(registro: PreliminarFactura) -> str:
    cliente = _normalizar(registro.cliente_razon_social).replace(" ", "_")[:40] or "cliente"
    return f"preliminar_{numero_preliminar_texto(registro.numero)}_{cliente}.pdf"


async def pdf_vista_previa(entrada: PreliminarEntrada) -> bytes:
    """PDF de la preliminar SIN número y sin guardar nada (vista previa de la web).

    Hace las mismas revisiones que `generar_y_guardar` antes de dibujar (datos
    del emisor que faltan, como la cuenta de detracciones cuando la detracción
    aplica; que el cálculo cuadre; que el contenido entre en el formato), así
    la vista previa falla igual que fallaría la generación. No asigna el
    correlativo ni toca la base de datos. El dibujo corre fuera del bucle de
    eventos (ver `_en_hilo`).
    """
    if entrada.numero_preliminar is not None:
        entrada = entrada.model_copy(update={"numero_preliminar": None})
    calc, faltantes = calcular_y_validar(entrada, diagramar=False)
    if faltantes:
        raise error_faltantes_emisor(faltantes)
    return await _en_hilo(_dibujar, entrada, calc)


def nombre_archivo_vista_previa(entrada: PreliminarEntrada) -> str:
    """`preliminar_vista_previa_<cliente>.pdf` (sin número: aún no se generó)."""
    cliente = _normalizar(entrada.cliente.razon_social).replace(" ", "_")[:40] or "cliente"
    return f"preliminar_vista_previa_{cliente}.pdf"


async def obtener_preliminar(
    db: AsyncSession, user_id: UUID, preliminar_id: int
) -> PreliminarFactura:
    reg = await db.get(PreliminarFactura, preliminar_id)
    if reg is None or reg.user_id != user_id:
        raise ErrorPreliminar("Preliminar no encontrada", codigo=404)
    return reg


async def listar_preliminares(
    db: AsyncSession, user_id: UUID, *, limite: int = 50, desplazamiento: int = 0
) -> list[PreliminarFactura]:
    res = await db.execute(
        select(PreliminarFactura)
        .where(PreliminarFactura.user_id == user_id)
        .order_by(PreliminarFactura.numero.desc())
        .limit(limite)
        .offset(desplazamiento)
    )
    return list(res.scalars().all())


def item_de_calendario(
    resultado: ResultadoCalendario, descripcion: str | None = None
) -> Item:
    """Ítem único del servicio: 1 UNIDAD por el monto (del calendario o el indicado).

    La descripción estándar usa las semanas pedidas (o las deducidas de las
    fechas), las placas en el orden de la flota y el monto final.
    """
    if (resultado.monto_calendario or Decimal("0")) <= 0:
        que = "días trabajados con tarifa" if resultado.tipo == "principales" else "ingresos extra"
        raise ErrorPreliminar(
            f"No hay {que} entre el {fecha_corta(resultado.desde)} y el "
            f"{fecha_corta(resultado.hasta)} para los buses elegidos."
        )
    try:
        texto = (descripcion or "").strip() or descripcion_servicio(
            resultado.desde, resultado.hasta, resultado.placas, resultado.tipo,
            resultado.monto, resultado.semanas,
        )
    except ValueError as exc:
        raise ErrorPreliminar(_frase(str(exc))) from exc
    try:
        return Item(cantidad=Decimal("1"), unidad="UNIDAD", descripcion=texto,
                    valor_unitario=resultado.monto)
    except ValidationError as exc:
        raise ErrorPreliminar(f"Datos no válidos: {_errores_legibles(exc)}") from exc


# ───────────────────────────── herramienta de Sia ─────────────────────────────


def parametros_herramienta() -> frozenset[str]:
    """Parámetros que declara el esquema de la herramienta (`tool_schemas.TOOLS`)."""
    for tool in TOOLS:
        funcion = tool.get("function", {})
        if funcion.get("name") == NOMBRE_HERRAMIENTA:
            return frozenset(funcion.get("parameters", {}).get("properties", {}))
    return frozenset()


def _vacio(valor: Any) -> bool:
    return valor is None or (isinstance(valor, str) and not valor.strip())


def _fecha_arg(args: dict, clave: str) -> date | None:
    valor = args.get(clave)
    if _vacio(valor):
        return None
    try:
        return date.fromisoformat(str(valor).strip()[:10])
    except ValueError as exc:
        raise ErrorPreliminar(f"La fecha '{clave}' no es válida (usa AAAA-MM-DD).") from exc


def _entero_arg(args: dict, clave: str, minimo: int, maximo: int) -> int | None:
    valor = args.get(clave)
    if _vacio(valor):
        return None
    try:
        n = int(valor)
    except (TypeError, ValueError) as exc:
        raise ErrorPreliminar(f"'{clave}' debe ser un número entero.") from exc
    if not minimo <= n <= maximo:
        raise ErrorPreliminar(f"'{clave}' debe estar entre {minimo} y {maximo}.")
    return n


def _lista_enteros_arg(args: dict, clave: str) -> list[int] | None:
    """Lista de enteros: `[29, 30]`, `29` o un texto como "29 y 30" / "29,30"."""
    valor = args.get(clave)
    if _vacio(valor) or valor == []:
        return None
    if isinstance(valor, str):
        valor = re.findall(r"\d+", valor)
    elif not isinstance(valor, list):
        valor = [valor]
    try:
        return [int(v) for v in valor]
    except (TypeError, ValueError) as exc:
        raise ErrorPreliminar(f"'{clave}' debe ser una lista de números.") from exc


def _opcion_arg(args: dict, clave: str, opciones: Sequence[str]) -> str | None:
    valor = args.get(clave)
    if _vacio(valor):
        return None
    texto = _normalizar(str(valor))
    if texto not in opciones:
        raise ErrorPreliminar(f"'{clave}' debe ser {' o '.join(repr(o) for o in opciones)}.")
    return texto


# Monto escrito como texto: con punto decimal y, si se quiere, comas de miles.
_RE_MONTO_TEXTO = re.compile(r"\d+(?:\.\d{1,2})?|\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?")


def _monto_arg(args: dict, clave: str) -> Decimal | None:
    """Monto en soles: `3520`, `3520.5` o un texto como "S/ 3,520.00".

    Un texto con punto de miles o coma decimal ("8.640", "8.640,00", "8,64")
    es ambiguo: se rechaza en vez de leerlo mal (8.640 no son 8 soles con 64).
    """
    valor = args.get(clave)
    if _vacio(valor):
        return None
    if isinstance(valor, bool):
        raise ErrorPreliminar(f"'{clave}' debe ser un monto en soles (por ejemplo 3520.00).")
    if isinstance(valor, int | float | Decimal):
        texto = str(valor)
    else:
        texto = re.sub(r"(?i)s/|\s", "", str(valor))
        if _RE_MONTO_TEXTO.fullmatch(texto):
            texto = texto.replace(",", "")
        elif re.fullmatch(r"[\d.,]+", texto):
            raise ErrorPreliminar(
                f"'{clave}' no es claro ('{valor}'): escríbelo con punto decimal y, si "
                "quieres, comas de miles, por ejemplo 8640.00 o 8,640.00.",
                instruccion=(
                    "Pregúntale al usuario el monto exacto y pásalo como número con punto "
                    "decimal (por ejemplo 8640.00)."
                ),
            )
    try:
        monto = Decimal(texto)
    except ArithmeticError as exc:
        raise ErrorPreliminar(
            f"'{clave}' debe ser un monto en soles (por ejemplo 3520.00)."
        ) from exc
    if not monto.is_finite() or monto <= 0:
        raise ErrorPreliminar(f"'{clave}' debe ser un monto mayor que 0.")
    if monto != monto.quantize(Decimal("0.01")):
        raise ErrorPreliminar(f"'{clave}' admite como máximo 2 decimales.")
    return monto


def _bool_arg(args: dict, clave: str) -> bool:
    valor = args.get(clave)
    if isinstance(valor, str):
        return valor.strip().lower() in ("true", "si", "sí", "1", "yes")
    return bool(valor)


def _f(valor: Decimal | None) -> float | None:
    return float(valor) if valor is not None else None


async def herramienta_generar_preliminar(args: dict, db: AsyncSession, user_id: UUID) -> dict:
    """Ejecuta `generar_preliminar_factura`: arma, calcula, guarda y deja el PDF."""
    try:
        return await _herramienta(args or {}, db, user_id)
    except ErrorPreliminar as exc:
        salida: dict[str, Any] = {"error": exc.mensaje}
        if exc.faltantes:
            salida["faltantes"] = exc.faltantes
        if exc.instruccion:
            salida["instruccion"] = exc.instruccion
        return salida


async def _cliente_de_args(
    args: dict, db: AsyncSession, user_id: UUID, *, guardar: bool
) -> tuple[ClienteFacturacion | None, Cliente]:
    """Cliente guardado (por RUC o nombre) o nuevo (con RUC, razón social y dirección).

    Con `guardar=False` (solo calcular) un cliente nuevo no se guarda.
    """
    texto_cliente = str(args.get("cliente") or "").strip()
    ruc_texto = str(args.get("cliente_ruc") or "").strip()
    razon = str(args.get("cliente_razon_social") or "").strip()
    direccion = str(args.get("cliente_direccion") or "").strip()

    ruc = re.sub(r"\D", "", ruc_texto)
    if ruc_texto and len(ruc) != 11:
        raise ErrorPreliminar("El RUC del cliente debe tener 11 dígitos.",
                              faltantes=["cliente_ruc"])
    if not ruc and _parece_ruc(texto_cliente):
        ruc = re.sub(r"\D", "", texto_cliente)

    if not ruc:
        guardado = await buscar_cliente(db, user_id, texto_cliente)
        return guardado, cliente_a_modelo(guardado)

    guardado = await cliente_por_ruc(db, user_id, ruc)
    if guardado is not None:
        return guardado, cliente_a_modelo(guardado)
    if not (razon and direccion):
        clientes = await listar_clientes(db, user_id)
        raise ErrorPreliminar(
            f"No hay un cliente guardado con RUC {ruc}. Para crearlo hacen falta su razón "
            "social y su dirección. " + _lista_clientes_texto(clientes),
            faltantes=[c for c, v in (("cliente_razon_social", razon),
                                      ("cliente_direccion", direccion)) if not v],
            instruccion=_INSTRUCCION_CLIENTE_NUEVO,
        )
    if not guardar:
        return None, modelo_cliente(ruc, razon, direccion)
    nuevo = await crear_cliente(db, user_id, ruc=ruc, razon_social=razon, direccion=direccion)
    return nuevo, cliente_a_modelo(nuevo)


async def _herramienta(args: dict, db: AsyncSession, user_id: UUID) -> dict:
    # Un parámetro mal escrito no se ignora: se avisa y no se genera nada.
    desconocidos = sorted(set(args) - parametros_herramienta())
    if desconocidos:
        raise ErrorPreliminar(
            f"Parámetros no reconocidos: {', '.join(desconocidos)}. No se generó nada.",
            instruccion=(
                "Vuelve a llamar la herramienta solo con los parámetros de su esquema; si "
                "el usuario pidió algo que la herramienta no permite, díselo."
            ),
        )

    tipo = str(args.get("tipo") or "").strip().lower()
    if tipo not in ("principales", "internos"):
        raise ErrorPreliminar(
            "Indica el tipo de servicio: 'principales' o 'internos'.", faltantes=["tipo"],
            instruccion="Pregúntale al usuario si son viajes principales o internos.",
        )

    semanas = _lista_enteros_arg(args, "semanas")
    anio = _entero_arg(args, "anio", 2000, 2100)
    rango = resolver_rango(_fecha_arg(args, "desde"), _fecha_arg(args, "hasta"), semanas, anio)
    forma_pago = _opcion_arg(args, "forma_pago", ("credito", "contado")) or "credito"
    detraccion_arg = _opcion_arg(args, "detraccion", ("auto", "si", "no"))
    formato = _opcion_arg(args, "formato", FORMATOS_PDF) or FORMATO_DEFECTO
    observacion = str(args.get("observacion") or "").strip() or None
    excluir = _lista_enteros_arg(args, "excluir_ingresos")
    dias_arg = _entero_arg(args, "dias_credito", 1, 365)
    fecha_emision = _fecha_arg(args, "fecha_emision")
    fecha_vencimiento = _fecha_arg(args, "fecha_vencimiento")
    mes_siguiente = _bool_arg(args, "vence_mes_siguiente")
    monto = _monto_arg(args, "monto")
    solo_calculo = _bool_arg(args, "solo_calculo")
    # Antes de tocar nada (p. ej. crear el cliente): condiciones que no se combinan.
    plazos = [nombre for nombre, dado in (
        ("los días de crédito", dias_arg is not None),
        ("la fecha de vencimiento", fecha_vencimiento is not None),
        ("el vencimiento el mismo día del mes siguiente", mes_siguiente),
    ) if dado]
    if len(plazos) > 1:
        raise ErrorPreliminar(
            f"Indica {' o '.join(plazos)}, no los dos." if len(plazos) == 2 else
            f"Indica solo una forma de vencimiento ({', '.join(plazos)}), no varias.",
            instruccion="Pregúntale al usuario cuál quiere usar.",
        )
    if forma_pago == "contado" and (fecha_vencimiento is not None or mes_siguiente):
        que = "La fecha de vencimiento" if fecha_vencimiento is not None else "El vencimiento"
        raise ErrorPreliminar(
            f"{que} solo se usa con forma de pago crédito.",
            instruccion="Pregúntale al usuario si es al crédito o al contado.",
        )

    # Datos del emisor (y la cuenta de detracciones si el usuario la dictó).
    cuenta_texto = str(args.get("cuenta_detracciones") or "").strip()
    if cuenta_texto:
        try:
            cuenta = normalizar_cuenta_detracciones(cuenta_texto)
        except ValueError as exc:
            raise ErrorPreliminar(
                _frase(str(exc)), faltantes=["cuenta_detracciones"],
                instruccion="Pídele al usuario que revise el número de la cuenta de detracciones.",
            ) from exc
        emisor = await guardar_datos_emisor(db, user_id, {"cuenta_detracciones": cuenta})
    else:
        emisor = await cargar_datos_emisor(db, user_id)
    faltan = emisor.faltantes()
    if faltan:
        raise error_faltantes_emisor(faltan)

    # Cliente guardado (o nuevo, si vienen RUC, razón social y dirección).
    cliente_db, cliente = await _cliente_de_args(args, db, user_id, guardar=not solo_calculo)

    # Buses (alias o placas) opcionales.
    buses_raw = args.get("buses") or []
    if isinstance(buses_raw, str):
        buses_raw = [b for b in re.split(r"[,\s/]+", buses_raw) if b]
    bus_ids = None
    if buses_raw:
        bus_ids = [b.id for b in await resolver_buses(db, user_id, buses_raw)]

    resultado = await calcular_desde_calendario(
        db, user_id, rango, tipo, bus_ids,  # type: ignore[arg-type]
        excluir_ingresos=excluir,
    )
    if monto is not None:
        resultado.usar_monto(monto)
    item = item_de_calendario(resultado, str(args.get("descripcion") or ""))

    # Plazo: el que dice el usuario (días, la fecha o el mes siguiente aunque el
    # cliente tenga otro plazo); si no dice nada, el del cliente (por defecto, el
    # mismo día del mes siguiente).
    if dias_arg is not None or fecha_vencimiento is not None or mes_siguiente:
        dias_credito = dias_arg
    else:
        dias_credito = dias_credito_de(cliente_db, tipo)
    modo_cliente = cliente_db.detraccion if cliente_db is not None else "auto"
    entrada = armar_entrada(
        emisor,
        cliente,
        items=[item],
        fecha_emision=fecha_emision,
        forma_pago=forma_pago,  # type: ignore[arg-type]
        dias_credito=dias_credito,
        fecha_vencimiento=fecha_vencimiento,
        observacion=observacion,
        detraccion_modo=(detraccion_arg or (  # type: ignore[arg-type]
            modo_cliente if modo_cliente in ("auto", "si", "no") else "auto"
        )),
        formato=formato,  # type: ignore[arg-type]
    )
    if solo_calculo:
        calc, faltantes = await validar_sin_bloquear(entrada)
    else:
        # Que entre en el formato lo revisa el dibujo de `generar_y_guardar`.
        calc, faltantes = calcular_y_validar(entrada, diagramar=False)

    salida: dict[str, Any] = {
        "ok": True,
        "es_preliminar": True,
        "nota": (
            "Es una PRELIMINAR para que el cliente la revise y apruebe; no es la factura "
            "electrónica ni tiene validez tributaria."
        ),
        "formato": entrada.formato,
        "cliente": {"ruc": cliente.ruc, "razon_social": cliente.razon_social},
        "fecha_emision": calc.fecha_emision.isoformat(),
        "tipo": tipo,
        "semanas": resultado.semanas,
        "desde": resultado.desde.isoformat(),
        "hasta": resultado.hasta.isoformat(),
        "unidades": resultado.placas,
        "detalle_por_bus": resultado.detalle,
        "descripcion": item.descripcion,
        "monto_calendario": _f(resultado.monto_calendario),
        "valor_venta": _f(calc.valor_venta),
        "igv": _f(calc.igv),
        "importe_total": _f(calc.importe_total),
        "total_en_letras": calc.total_en_letras,
        "detraccion": (
            {"porcentaje": _f(calc.detraccion.porcentaje), "monto": _f(calc.detraccion.monto)}
            if calc.detraccion else None
        ),
        "forma_pago": calc.forma_pago,
        "monto_neto_pendiente": _f(calc.monto_neto_pendiente),
        "cuotas": [
            {"numero": c.numero, "fecha_vencimiento": c.fecha_vencimiento.isoformat(),
             "monto": _f(c.monto)}
            for c in calc.cuotas
        ],
        "avisos": resultado.avisos + calc.avisos,
    }
    if tipo == "internos":
        salida["ingresos_incluidos"] = resultado.ingresos

    if solo_calculo:
        # Vista previa: no guarda, no numera y no genera el PDF.
        salida.update({"solo_calculo": True, "numero": None, "faltantes": faltantes})
        return salida

    if faltantes:
        raise error_faltantes_emisor(faltantes)
    guardada = await generar_y_guardar(
        db, user_id, entrada, cliente_id=cliente_db.id if cliente_db else None, origen="sia"
    )
    reg, meta = guardada.registro, guardada.descarga
    salida.update({
        "preliminar_id": reg.id,
        "numero": guardada.calculo.numero_texto,
        "downloads": [{
            "format": "pdf",
            "download_id": meta.download_id,
            "download_url": f"/api/documents/{meta.download_id}/download",
            "filename": meta.filename,
            "size_bytes": meta.size_bytes,
            "expires_at": meta.expires_at,
        }],
    })
    return salida
