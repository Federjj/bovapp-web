"""Esquema de entrada y salida del generador de preliminares de factura.

Una PRELIMINAR (pre-factura) es el borrador que el emisor le manda al cliente
para que lo apruebe ANTES de emitir la factura electrónica en SUNAT. No tiene
validez tributaria. El PDF se dibuja en uno de dos formatos (`formato`):

- `preliminar_sunat` (por defecto): la pantalla "PRELIMINAR DE FACTURA
  ELECTRÓNICA" del portal SUNAT SOL impresa en A4, que es lo que los
  clientes ya reciben.
- `factura_sunat`: la representación impresa de la factura (SEE-SOL), marcada
  como preliminar (número P-0001, marca de agua y aviso al pie).

Reglas de diseño:

- La entrada (`PreliminarEntrada`) solo trae DATOS: quién emite, a quién, qué
  se cobra y cómo se paga. Ninguna cuenta (IGV, total, detracción, neto,
  cuotas, monto en letras) viene en la entrada: las hace `calculo.calcular`
  con `Decimal` y redondeo HALF_UP. Así una IA (Sia u otra) solo
  arma el JSON y nunca calcula montos.
- La salida (`PreliminarCalculado`) trae todos los montos ya calculados,
  listos para mostrar o para dibujar el PDF.
- Este módulo no depende de la base de datos ni de FastAPI: el paquete
  `preliminares` se puede copiar tal cual a otro sistema (siresu).

Los montos se pueden escribir como número (`16380` o `16380.5`) o como texto
(`"16380.50"`); se convierten a `Decimal`. Las fechas van en formato ISO
(`AAAA-MM-DD`).
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# Umbral de la regla SPOT para el servicio de transporte de personas: la
# detracción aplica cuando el importe total SUPERA este monto.
UMBRAL_DETRACCION_DEFECTO = Decimal("700.00")

# Formatos del PDF (ver la explicación al inicio del módulo).
FormatoPdf = Literal["preliminar_sunat", "factura_sunat"]
FORMATOS_PDF: tuple[str, ...] = ("preliminar_sunat", "factura_sunat")
FORMATO_DEFECTO: FormatoPdf = "preliminar_sunat"

_RE_RUC = r"^\d{11}$"


def normalizar_cuenta_detracciones(texto: str | None) -> str | None:
    """Valida la cuenta de detracciones del Banco de la Nación: 11 dígitos.

    Acepta guiones entre los dígitos ("00-123-456789") y los conserva; quita
    los espacios. Vacía -> None. Una cuenta más larga suele ser un error (el
    CCI de 20 dígitos u otra cuenta) y además no entra en su casilla del PDF.
    """
    if texto is None:
        return None
    limpio = re.sub(r"\s+", "", texto)
    if not limpio:
        return None
    if not re.fullmatch(r"\d+(-\d+)*", limpio) or len(limpio.replace("-", "")) != 11:
        raise ValueError(
            "la cuenta de detracciones del Banco de la Nación tiene 11 dígitos (por "
            "ejemplo 00-123-456789); no es el CCI de 20 dígitos ni otra cuenta bancaria"
        )
    return limpio


class _Estricto(BaseModel):
    """Base con `extra="forbid"`: un campo mal escrito es un error, no se ignora.

    Así, si una IA escribe `dias_de_credito` en vez de `dias_credito`, la
    validación lo dice en lugar de usar el valor por defecto en silencio.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ───────────────────────────── Entrada ─────────────────────────────


class Emisor(_Estricto):
    """Quien emite la preliminar (el negocio del usuario).

    Cómo se arma el texto en el PDF:
    - Cabecera: `razon_social`; luego `direccion` + `urbanizacion`; luego
      `departamento - provincia - distrito`.
    - "Establecimiento del Emisor": `establecimiento` si viene; si no,
      `direccion-urbanizacion departamento-provincia-distrito`.
    """

    razon_social: str = Field(
        ..., min_length=1, max_length=200,
        description="Razón social tal como figura en SUNAT. Ej.: 'TRANSPORTES EJEMPLO S.A.C.'.",
    )
    ruc: str = Field(..., pattern=_RE_RUC, description="RUC del emisor (11 dígitos).")
    direccion: str = Field(
        ..., min_length=1, max_length=250,
        description="Dirección fiscal (calle, número, referencia). Ej.: 'AV. LOS PINOS 123'.",
    )
    urbanizacion: str | None = Field(
        default=None, max_length=120,
        description="Urbanización, sector o zona que sigue a la dirección (opcional).",
    )
    departamento: str | None = Field(default=None, max_length=80, description="Departamento.")
    provincia: str | None = Field(default=None, max_length=80, description="Provincia.")
    distrito: str | None = Field(default=None, max_length=80, description="Distrito.")
    establecimiento: str | None = Field(
        default=None, max_length=300,
        description=(
            "Texto completo del establecimiento que emite. Si se omite, se arma con la "
            "dirección fiscal."
        ),
    )

    def ubicacion(self, separador: str) -> str:
        """`departamento<sep>provincia<sep>distrito`, sin las partes vacías."""
        partes = [p for p in (self.departamento, self.provincia, self.distrito) if p]
        return separador.join(partes)

    def linea_direccion(self) -> str:
        """Dirección de la cabecera: dirección fiscal + urbanización."""
        return " ".join(p for p in (self.direccion, self.urbanizacion) if p)

    def texto_establecimiento(self) -> str:
        """Texto de "Establecimiento del Emisor"."""
        if self.establecimiento:
            return self.establecimiento
        base = "-".join(p for p in (self.direccion, self.urbanizacion) if p)
        return " ".join(p for p in (base, self.ubicacion("-")) if p)


class Cliente(_Estricto):
    """A quién se le factura (el receptor de la factura)."""

    ruc: str = Field(..., pattern=_RE_RUC, description="RUC del cliente (11 dígitos).")
    razon_social: str = Field(..., min_length=1, max_length=200, description="Razón social.")
    direccion: str = Field(
        ..., min_length=1, max_length=300,
        description=(
            "Dirección completa del receptor, tal como debe aparecer (incluye "
            "departamento, provincia y distrito si se quieren mostrar)."
        ),
    )


class Item(_Estricto):
    """Una línea de la preliminar. Lo habitual es un único ítem por servicio."""

    cantidad: Decimal = Field(default=Decimal("1"), gt=0, description="Cantidad. Por defecto 1.")
    unidad: str = Field(
        default="UNIDAD", min_length=1, max_length=20,
        description="Unidad de medida como se imprime. Por defecto 'UNIDAD'.",
    )
    descripcion: str = Field(
        ..., min_length=1, max_length=2000,
        description="Descripción del servicio. Se imprime tal cual, con ajuste de línea.",
    )
    valor_unitario: Decimal = Field(
        ..., gt=0, description="Valor unitario SIN IGV (en soles).",
    )

    @field_validator("cantidad", "valor_unitario")
    @classmethod
    def _max_decimales(cls, v: Decimal) -> Decimal:
        exp = v.as_tuple().exponent
        if isinstance(exp, int) and exp < -6:
            raise ValueError("como máximo 6 decimales")
        return v


class Detraccion(_Estricto):
    """Configuración de la detracción (SPOT).

    `aplica`:
    - `auto` (por defecto): aplica si el importe total supera `monto_minimo`
      (S/ 700.00 para el transporte de personas).
    - `si`: aplica siempre.
    - `no`: no aplica nunca.
    """

    aplica: Literal["auto", "si", "no"] = "auto"
    # Con 2 decimales como máximo (como las tasas de SUNAT): el porcentaje impreso
    # es exactamente el que se usa en el cálculo del monto.
    porcentaje: Decimal = Field(
        default=Decimal("10"), gt=0, le=100, decimal_places=2, description="Porcentaje.",
    )
    monto_minimo: Decimal = Field(
        default=UMBRAL_DETRACCION_DEFECTO, ge=0,
        description="Con `aplica='auto'`, la detracción aplica si el total SUPERA este monto.",
    )
    codigo_bien_servicio: str = Field(default="026", max_length=10)
    bien_servicio: str = Field(default="Servicio de transporte de personas", max_length=120)
    codigo_medio_pago: str = Field(default="003", max_length=10)
    medio_pago: str = Field(default="Transferencia de fondos", max_length=120)
    cuenta_banco_nacion: str | None = Field(
        default=None, max_length=30,
        description=(
            "Cuenta de detracciones del emisor en el Banco de la Nación: 11 dígitos, "
            "con o sin guiones (ej. '00-123-456789')."
        ),
    )
    leyenda: str = Field(
        default=(
            "Operación sujeta al Sistema de Pago de Obligaciones Tributarias con el "
            "Gobierno Central"
        ),
        max_length=200,
    )

    @field_validator("cuenta_banco_nacion")
    @classmethod
    def _cuenta_valida(cls, v: str | None) -> str | None:
        return normalizar_cuenta_detracciones(v)


class CuotaEntrada(_Estricto):
    """Una cuota del crédito escrita a mano (fecha y monto).

    El monto va en soles con 2 decimales como máximo: así lo que se imprime es
    exactamente lo que se escribió y las cuotas suman el neto al céntimo (con
    350.465 + 350.455 se imprimirían 350.47 + 350.46 = 700.93 para un neto de
    700.92).
    """

    fecha_vencimiento: date
    monto: Decimal = Field(..., gt=0, max_digits=12, decimal_places=2)


class PreliminarEntrada(_Estricto):
    """Todo lo que hace falta para calcular y dibujar una preliminar.

    Ejemplo mínimo (JSON):

        {
          "emisor": {"razon_social": "...", "ruc": "...", "direccion": "..."},
          "cliente": {"ruc": "...", "razon_social": "...", "direccion": "..."},
          "fecha_emision": "2026-09-12",
          "items": [{"descripcion": "...", "valor_unitario": 16380}],
          "detraccion": {"cuenta_banco_nacion": "00000000000"}
        }
    """

    numero_preliminar: int | None = Field(
        default=None, ge=1, le=9999,
        description=(
            "Correlativo interno. Lo asigna el sistema. En el formato 'factura_sunat' se "
            "imprime como 'N° P-0001'; en 'preliminar_sunat' va solo en los metadatos y en "
            "el nombre del archivo."
        ),
    )
    formato: FormatoPdf = Field(
        default=FORMATO_DEFECTO,
        description=(
            "Formato del PDF: 'preliminar_sunat' (por defecto, la pantalla de la preliminar "
            "del portal SUNAT SOL) o 'factura_sunat' (la representación impresa de la "
            "factura, marcada como preliminar)."
        ),
    )
    emisor: Emisor
    cliente: Cliente
    fecha_emision: date
    moneda: Literal["PEN"] = Field(default="PEN", description="Solo soles (PEN) por ahora.")
    items: list[Item] = Field(..., min_length=1, max_length=200)
    igv_porcentaje: Decimal = Field(default=Decimal("18"), ge=0, le=100)
    detraccion: Detraccion = Field(default_factory=Detraccion)
    forma_pago: Literal["credito", "contado"] = "credito"
    dias_credito: int | None = Field(
        default=None, ge=0, le=365,
        description=(
            "Plazo de la cuota única. Sin valor (por defecto) vence el MISMO DÍA DEL MES "
            "SIGUIENTE a la fecha de emisión (si ese día no existe, el último día del mes: "
            "31/08 -> 30/09). Con un número, vence a esos días de la emisión (al crédito, "
            "al menos 1)."
        ),
    )
    fecha_vencimiento: date | None = Field(
        default=None,
        description=(
            "Fecha de vencimiento de la cuota única, fijada a mano. Debe ser posterior a "
            "la fecha de emisión. No se combina con `cuotas` ni con `dias_credito`."
        ),
    )
    cuotas: list[CuotaEntrada] | None = Field(
        default=None, max_length=36,
        description=(
            "Cuotas escritas a mano. Si se omiten, hay UNA cuota por el neto pendiente "
            "(ver `dias_credito` y `fecha_vencimiento`). Si se dan, deben sumar el neto "
            "pendiente."
        ),
    )
    observacion: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _condiciones_de_pago(self) -> PreliminarEntrada:
        if self.forma_pago == "contado" and self.cuotas:
            raise ValueError("las cuotas solo se usan con forma_pago='credito'")
        if self.fecha_vencimiento is not None:
            if self.forma_pago == "contado":
                raise ValueError(
                    "la fecha de vencimiento solo se usa con forma_pago='credito'"
                )
            if self.cuotas:
                raise ValueError(
                    "indica la fecha de vencimiento o las cuotas, no las dos: con cuotas "
                    "cada una lleva su fecha"
                )
            if self.dias_credito is not None:
                raise ValueError(
                    "indica la fecha de vencimiento o los días de crédito, no los dos"
                )
        return self


# ───────────────────────────── Salida ─────────────────────────────


class ItemCalculado(BaseModel):
    numero: int
    cantidad: Decimal
    unidad: str
    descripcion: str
    valor_unitario: Decimal
    valor_venta: Decimal


class DetraccionCalculada(BaseModel):
    porcentaje: Decimal
    monto: Decimal
    codigo_bien_servicio: str
    bien_servicio: str
    codigo_medio_pago: str
    medio_pago: str
    cuenta_banco_nacion: str | None
    leyenda: str


class CuotaCalculada(BaseModel):
    numero: int
    fecha_vencimiento: date
    monto: Decimal


class PreliminarCalculado(BaseModel):
    """Montos y textos calculados por el código (nunca por un modelo de lenguaje)."""

    numero_texto: str = Field(description="'P-0001', o 'P-S/N' si aún no tiene número.")
    fecha_emision: date
    moneda: str
    items: list[ItemCalculado]
    sub_total_ventas: Decimal
    anticipos: Decimal
    descuentos: Decimal
    valor_venta: Decimal
    isc: Decimal
    igv_porcentaje: Decimal
    igv: Decimal
    icbper: Decimal
    otros_cargos: Decimal
    otros_tributos: Decimal
    monto_redondeo: Decimal
    importe_total: Decimal
    valor_venta_gratuitas: Decimal
    total_en_letras: str = Field(description="Ej.: 'DIECINUEVE MIL TRESCIENTOS VEINTIOCHO Y 40/100 SOLES'.")
    detraccion: DetraccionCalculada | None
    forma_pago: Literal["credito", "contado"]
    monto_neto_pendiente: Decimal = Field(description="Importe total menos la detracción.")
    cuotas: list[CuotaCalculada]
    avisos: list[str] = Field(
        default_factory=list,
        description="Datos que faltan o detalles a revisar antes de enviar la preliminar.",
    )
