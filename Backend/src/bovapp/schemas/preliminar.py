"""Esquemas de la API de preliminares de factura (`/api/preliminares`)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from bovapp.schemas.texto import MENSAJE_CARACTERES_NO_VALIDOS, tiene_caracteres_de_control
from bovapp.services.preliminares import (
    FORMATO_DEFECTO,
    CuotaEntrada,
    FormatoPdf,
    Item,
    PreliminarCalculado,
    normalizar_cuenta_detracciones,
)

_RUC = r"^\d{11}$"
ModoDetraccion = Literal["auto", "si", "no"]
_DESC_DIAS_CREDITO = (
    "Plazo de la cuota: null = el mismo día del mes siguiente a la emisión (31/08 -> "
    "30/09); un número = esos días después de la emisión."
)


# ───────────────────────────── emisor ─────────────────────────────


class EmisorLeer(BaseModel):
    """Datos del emisor que usan las preliminares.

    `razon_social`, `ruc`, `direccion`, `provincia` y `distrito` son los del
    perfil del negocio ("Mi empresa"; `distrito` es su campo `ciudad`); el
    resto es propio de la facturación. `faltantes` lista lo obligatorio que
    aún no está (la cuenta de detracciones solo hace falta si la detracción
    aplica).
    """

    razon_social: str | None
    ruc: str | None
    direccion: str | None
    urbanizacion: str | None
    distrito: str | None
    provincia: str | None
    departamento: str | None
    establecimiento: str | None
    cuenta_detracciones: str | None
    faltantes: list[str]


class EmisorActualizar(BaseModel):
    """Parche parcial: solo se cambian los campos enviados (null borra el valor).

    Vacío (o solo espacios) también borra el valor, como en "Mi empresa". Los
    largos máximos son los del PDF (`bovapp.services.preliminares.Emisor`) y
    nunca pasan el largo de la columna donde se guarda cada campo
    (`business_profiles` o `facturacion_emisor`): así un dato largo da 422 y
    no un error de la base (lo comprueba `test_largos_perfil_negocio.py`).
    Tampoco se admiten el carácter nulo ni otros caracteres de control
    (PostgreSQL no guarda el nulo).
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    razon_social: str | None = Field(default=None, max_length=200)
    ruc: str | None = Field(default=None, pattern=_RUC)
    direccion: str | None = Field(default=None, max_length=250)
    urbanizacion: str | None = Field(default=None, max_length=120)
    distrito: str | None = Field(default=None, max_length=80)
    provincia: str | None = Field(default=None, max_length=80)
    departamento: str | None = Field(default=None, max_length=80)
    establecimiento: str | None = Field(default=None, max_length=300)
    cuenta_detracciones: str | None = Field(
        default=None, max_length=30,
        description="Cuenta de detracciones del Banco de la Nación: 11 dígitos, con o sin guiones.",
    )

    @field_validator("*", mode="before")
    @classmethod
    def _vacio_a_nulo(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v

    @field_validator("*")
    @classmethod
    def _sin_caracteres_de_control(cls, v: Any) -> Any:
        # Sin el nombre del campo: la web lo muestra junto al campo y lo antepone
        # en el resumen ("Razón social: tiene caracteres no válidos").
        if isinstance(v, str) and tiene_caracteres_de_control(v):
            raise ValueError(MENSAJE_CARACTERES_NO_VALIDOS)
        return v

    @field_validator("cuenta_detracciones")
    @classmethod
    def _cuenta_valida(cls, v: str | None) -> str | None:
        return normalizar_cuenta_detracciones(v)


# ───────────────────────────── clientes ─────────────────────────────


class ClienteCrear(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    ruc: str = Field(..., pattern=_RUC)
    razon_social: str = Field(..., min_length=1, max_length=200)
    direccion: str = Field(..., min_length=1, max_length=300)
    dias_credito: int | None = Field(default=None, ge=1, le=365, description=_DESC_DIAS_CREDITO)
    dias_credito_internos: int | None = Field(
        default=None, ge=1, le=365,
        description="Plazo de los viajes internos si es distinto; null = el mismo `dias_credito`.",
    )
    detraccion: ModoDetraccion = Field(
        default="auto",
        description="'auto' (solo si el total supera S/ 700), 'si' (siempre) o 'no' (nunca).",
    )


class ClienteActualizar(BaseModel):
    """Parche parcial. `dias_credito` y `dias_credito_internos` aceptan null."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    ruc: str | None = Field(default=None, pattern=_RUC)
    razon_social: str | None = Field(default=None, min_length=1, max_length=200)
    direccion: str | None = Field(default=None, min_length=1, max_length=300)
    dias_credito: int | None = Field(default=None, ge=1, le=365, description=_DESC_DIAS_CREDITO)
    dias_credito_internos: int | None = Field(
        default=None, ge=1, le=365, description="null = el mismo `dias_credito`."
    )
    detraccion: ModoDetraccion | None = None


class ClienteLeer(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ruc: str
    razon_social: str
    direccion: str
    dias_credito: int | None
    dias_credito_internos: int | None
    detraccion: str
    created_at: datetime
    updated_at: datetime


# ───────────────────────────── solicitudes ─────────────────────────────


class DetraccionOpciones(BaseModel):
    model_config = ConfigDict(extra="forbid")

    aplica: ModoDetraccion | None = Field(
        default=None, description="Si se omite, se usa la del cliente (por defecto 'auto')."
    )
    porcentaje: Decimal | None = Field(default=None, gt=0, le=100, decimal_places=2)


class _ConCliente(BaseModel):
    """Cliente guardado (`cliente_id`) o datos de un cliente (se crea si `guardar_cliente`).

    Condiciones (plazo y detracción), de mayor a menor prioridad: las de la
    solicitud (`dias_credito`, `fecha_vencimiento`, `detraccion.aplica`); las
    que vienen escritas en `cliente`; las del cliente guardado con ese RUC; y
    por defecto el mismo día del mes siguiente y detracción 'auto'. Así
    `/calcular` y la generación dan lo mismo.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    cliente_id: int | None = None
    cliente: ClienteCrear | None = None
    guardar_cliente: bool = Field(
        default=True,
        description="Con `cliente` y un RUC nuevo, lo guarda como cliente de facturación.",
    )

    @model_validator(mode="after")
    def _un_cliente(self) -> _ConCliente:
        if (self.cliente_id is None) == (self.cliente is None):
            raise ValueError("indica `cliente_id` o `cliente` (uno de los dos)")
        return self


class _Condiciones(BaseModel):
    formato: FormatoPdf = Field(
        default=FORMATO_DEFECTO,
        description=(
            "Formato del PDF: 'preliminar_sunat' (la pantalla de la preliminar del portal "
            "SUNAT SOL) o 'factura_sunat' (la representación impresa de la factura)."
        ),
    )
    fecha_emision: date | None = Field(default=None, description="Por defecto, hoy (Lima).")
    forma_pago: Literal["credito", "contado"] = "credito"
    dias_credito: int | None = Field(
        default=None, ge=1, le=365,
        description=(
            "Días de crédito. Si se omite, el plazo del cliente (por defecto, el mismo día "
            "del mes siguiente); null explícito = el mismo día del mes siguiente."
        ),
    )
    fecha_vencimiento: date | None = Field(
        default=None,
        description=(
            "Vencimiento de la cuota única fijado a mano (posterior a la emisión). No se "
            "combina con `cuotas` ni con `dias_credito`."
        ),
    )
    cuotas: list[CuotaEntrada] | None = Field(default=None, max_length=36)
    observacion: str | None = Field(default=None, max_length=500)
    detraccion: DetraccionOpciones | None = None
    igv_porcentaje: Decimal | None = Field(default=None, ge=0, le=100)


class PreliminarSolicitud(_ConCliente, _Condiciones):
    """Preliminar con ítems escritos a mano. Los datos del emisor salen del perfil."""

    items: list[Item] = Field(..., min_length=1, max_length=200)


class DesdeCalendarioSolicitud(_ConCliente, _Condiciones):
    """Preliminar con el monto calculado desde el calendario.

    El rango va por fechas (`desde` y `hasta`, tal cual) o por semanas ISO
    (`semanas` y `anio`): del primer al último día trabajado de los buses
    dentro de lunes..domingo de esas semanas (lunes a sábado si no hay
    ninguno); las semanas deben ser seguidas y pueden cruzar el año (`anio` es
    el de la primera semana). Con semanas también se puede fijar `desde` y/o
    `hasta` (p. ej. el domingo que el cliente cobra con la semana siguiente):
    esas fechas se respetan y deben tocar las semanas pedidas. El texto de la
    descripción usa las semanas pedidas.
    """

    tipo: Literal["principales", "internos"]
    desde: date | None = None
    hasta: date | None = None
    semanas: list[int] | None = Field(default=None, min_length=1, max_length=53)
    anio: int | None = Field(default=None, ge=2000, le=2100)
    bus_ids: list[int] | None = Field(
        default=None,
        description=(
            "Por defecto, todos los buses con movimientos en el rango. Las placas se "
            "imprimen en el orden de la flota."
        ),
    )
    monto: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2,
        description=(
            "Valor de venta SIN IGV escrito a mano: reemplaza al del calendario (la "
            "respuesta trae `calendario.monto_calendario` y un aviso con la diferencia)."
        ),
    )
    excluir_ingresos: list[int] | None = Field(
        default=None, max_length=200,
        description=(
            "Solo viajes internos: ids de ingresos extra que no son de este cliente "
            "(ver `calendario.ingresos_incluidos` del cálculo)."
        ),
    )
    descripcion: str | None = Field(
        default=None, max_length=2000,
        description="Descripción escrita a mano; si se omite, se usa la plantilla.",
    )
    solo_calculo: bool = Field(
        default=False, description="Solo calcula (no guarda ni consume número)."
    )

    @model_validator(mode="after")
    def _rango(self) -> DesdeCalendarioSolicitud:
        if self.semanas is None and (self.desde is None or self.hasta is None):
            raise ValueError("indica `desde` y `hasta`, o `semanas`")
        return self


# ───────────────────────────── respuestas ─────────────────────────────


class CalculoRespuesta(BaseModel):
    """Resultado sin guardar: la entrada armada, el cálculo y lo que falta."""

    entrada: dict[str, Any]
    calculo: PreliminarCalculado
    faltantes: list[str]
    calendario: dict[str, Any] | None = None


class PreliminarResumen(BaseModel):
    id: int
    numero: int
    numero_texto: str
    formato: FormatoPdf = Field(description="Formato del PDF (guardado en la entrada).")
    cliente_id: int | None
    cliente_ruc: str
    cliente_razon_social: str
    fecha_emision: date
    descripcion: str
    valor_venta: Decimal
    igv: Decimal
    importe_total: Decimal
    detraccion_monto: Decimal | None
    neto_pendiente: Decimal
    origen: str
    created_at: datetime
    pdf_url: str


class PreliminarDetalle(PreliminarResumen):
    entrada: dict[str, Any]
    calculo: PreliminarCalculado


class PreliminarGenerada(PreliminarDetalle):
    download_id: str
    download_url: str
    filename: str
    size_bytes: int
    calendario: dict[str, Any] | None = None
