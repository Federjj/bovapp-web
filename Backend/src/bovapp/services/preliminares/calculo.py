"""Cálculo de una preliminar: totales, IGV, detracción, neto, cuotas y letras.

Todo con `Decimal` y redondeo a 2 decimales HALF_UP; nunca `float`.

Reglas (verificadas con las facturas reales del negocio):

- Valor de venta de cada ítem = cantidad x valor unitario (redondeado).
- Sub Total Ventas = Valor Venta = suma de los ítems.
- Anticipos, Descuentos, ISC, ICBPER, Otros Cargos, Otros Tributos y Monto de
  redondeo = 0.00 (se muestran igual que en el original).
- IGV = 18 % del valor de venta. Importe Total = valor de venta + IGV.
- Detracción (SPOT, 026 transporte de personas): 10 % del importe total;
  con `aplica='auto'` solo si el importe total SUPERA S/ 700.00.
- Monto neto pendiente de pago = importe total - detracción.
- Crédito: por defecto una cuota por el neto que vence el MISMO DÍA DEL MES
  SIGUIENTE a la emisión, con tope en el último día del mes (05/10 -> 05/11,
  31/08 -> 30/09, 31/01 -> 28/02 o 29/02); con `dias_credito` vence a esos
  días de la emisión; con `fecha_vencimiento`, en esa fecha. O las cuotas
  escritas a mano, que deben sumar exactamente el neto. Toda cuota vence
  DESPUÉS de la fecha de emisión (si vence el mismo día, SUNAT no acepta la
  factura al crédito).
- El importe total no puede pasar de `MAX_IMPORTE` (S/ 9,999,999,999.99):
  un monto así es casi siempre un error de tipeo.

Ejemplos: 16,380.00 -> IGV 2,948.40, total 19,328.40, detracción
1,932.84, neto 17,395.56; y 660.00 -> IGV 118.80, total 778.80, detracción
77.88, neto 700.92.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from decimal import Decimal

from .formato import fecha_corta, monto_miles, numero_preliminar_texto, redondear
from .letras import monto_en_letras
from .modelo import (
    CuotaCalculada,
    DetraccionCalculada,
    ItemCalculado,
    PreliminarCalculado,
    PreliminarEntrada,
)

CERO = Decimal("0.00")
MAX_IMPORTE = Decimal("9999999999.99")
_NOMBRE_MONEDA = {"PEN": "SOLES"}


class ErrorCalculo(ValueError):
    """La entrada es válida en forma pero no cuadra (p. ej. las cuotas no suman el neto)."""


def _porcentaje(base: Decimal, porcentaje: Decimal) -> Decimal:
    return redondear(base * porcentaje / Decimal("100"))


def mismo_dia_mes_siguiente(dia: date) -> date:
    """El mismo día del mes siguiente; si no existe, el último día de ese mes.

    `05/10/2026` -> `05/11/2026`; `31/08/2026` -> `30/09/2026`;
    `31/01/2026` -> `28/02/2026`; `31/01/2028` -> `29/02/2028` (bisiesto);
    `15/12/2026` -> `15/01/2027`.
    """
    anio, mes = (dia.year + 1, 1) if dia.month == 12 else (dia.year, dia.month + 1)
    ultimo = calendar.monthrange(anio, mes)[1]
    return date(anio, mes, min(dia.day, ultimo))


def vencimiento_por_defecto(fecha_emision: date, dias_credito: int | None) -> date:
    """Vencimiento de la cuota única: mes siguiente (sin días) o emisión + días."""
    if dias_credito is None:
        return mismo_dia_mes_siguiente(fecha_emision)
    return fecha_emision + timedelta(days=dias_credito)


def detraccion_aplica(entrada: PreliminarEntrada, importe_total: Decimal) -> bool:
    """Si corresponde detracción según `entrada.detraccion.aplica`."""
    modo = entrada.detraccion.aplica
    if modo == "si":
        return True
    if modo == "no":
        return False
    return importe_total > entrada.detraccion.monto_minimo


def calcular(entrada: PreliminarEntrada) -> PreliminarCalculado:
    """Calcula todos los montos de la preliminar a partir de los datos de entrada."""
    items: list[ItemCalculado] = []
    for i, item in enumerate(entrada.items, start=1):
        items.append(
            ItemCalculado(
                numero=i,
                cantidad=item.cantidad,
                unidad=item.unidad,
                descripcion=item.descripcion,
                valor_unitario=item.valor_unitario,
                valor_venta=redondear(item.cantidad * item.valor_unitario),
            )
        )

    valor_venta = redondear(sum((it.valor_venta for it in items), CERO))
    igv = _porcentaje(valor_venta, entrada.igv_porcentaje)
    importe_total = redondear(valor_venta + igv)
    if importe_total > MAX_IMPORTE:
        raise ErrorCalculo(
            f"el importe total (S/ {monto_miles(importe_total)}) pasa del máximo que admite "
            f"la preliminar (S/ {monto_miles(MAX_IMPORTE)}); revisa los montos"
        )
    avisos: list[str] = []

    detraccion: DetraccionCalculada | None = None
    if detraccion_aplica(entrada, importe_total):
        cfg = entrada.detraccion
        detraccion = DetraccionCalculada(
            porcentaje=cfg.porcentaje,
            monto=_porcentaje(importe_total, cfg.porcentaje),
            codigo_bien_servicio=cfg.codigo_bien_servicio,
            bien_servicio=cfg.bien_servicio,
            codigo_medio_pago=cfg.codigo_medio_pago,
            medio_pago=cfg.medio_pago,
            cuenta_banco_nacion=cfg.cuenta_banco_nacion,
            leyenda=cfg.leyenda,
        )
        if not cfg.cuenta_banco_nacion:
            avisos.append(
                "Falta la cuenta de detracciones del Banco de la Nación del emisor."
            )

    neto = redondear(importe_total - (detraccion.monto if detraccion else CERO))

    cuotas: list[CuotaCalculada] = []
    if entrada.forma_pago == "credito":
        if entrada.cuotas:
            ordenadas = sorted(entrada.cuotas, key=lambda c: c.fecha_vencimiento)
            suma = redondear(sum((c.monto for c in ordenadas), CERO))
            if suma != neto:
                raise ErrorCalculo(
                    f"las cuotas suman {suma} pero el monto neto pendiente es {neto}"
                )
            for i, c in enumerate(ordenadas, start=1):
                if c.fecha_vencimiento <= entrada.fecha_emision:
                    raise ErrorCalculo(
                        f"la cuota {i} vence el {fecha_corta(c.fecha_vencimiento)} y debe "
                        "vencer después de la fecha de emisión "
                        f"({fecha_corta(entrada.fecha_emision)})"
                    )
                cuotas.append(
                    CuotaCalculada(
                        numero=i, fecha_vencimiento=c.fecha_vencimiento,
                        monto=redondear(c.monto),
                    )
                )
        else:
            if entrada.fecha_vencimiento is not None:
                vence = entrada.fecha_vencimiento
                if vence <= entrada.fecha_emision:
                    raise ErrorCalculo(
                        f"la fecha de vencimiento ({fecha_corta(vence)}) debe ser posterior "
                        f"a la fecha de emisión ({fecha_corta(entrada.fecha_emision)})"
                    )
            else:
                if entrada.dias_credito is not None and entrada.dias_credito < 1:
                    raise ErrorCalculo(
                        "con forma de pago crédito la cuota debe vencer después de la fecha "
                        "de emisión: usa al menos 1 día de crédito, o la forma de pago contado"
                    )
                vence = vencimiento_por_defecto(entrada.fecha_emision, entrada.dias_credito)
            cuotas.append(CuotaCalculada(numero=1, fecha_vencimiento=vence, monto=neto))

    return PreliminarCalculado(
        numero_texto=numero_preliminar_texto(entrada.numero_preliminar),
        fecha_emision=entrada.fecha_emision,
        moneda=entrada.moneda,
        items=items,
        sub_total_ventas=valor_venta,
        anticipos=CERO,
        descuentos=CERO,
        valor_venta=valor_venta,
        isc=CERO,
        igv_porcentaje=entrada.igv_porcentaje,
        igv=igv,
        icbper=CERO,
        otros_cargos=CERO,
        otros_tributos=CERO,
        monto_redondeo=CERO,
        importe_total=importe_total,
        valor_venta_gratuitas=CERO,
        total_en_letras=monto_en_letras(importe_total, _NOMBRE_MONEDA[entrada.moneda]),
        detraccion=detraccion,
        forma_pago=entrada.forma_pago,
        monto_neto_pendiente=neto,
        cuotas=cuotas,
        avisos=avisos,
    )
