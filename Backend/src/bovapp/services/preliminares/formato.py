"""Formatos de números y fechas tal como aparecen en la representación impresa.

En el original conviven tres formatos de monto, y se respetan:

- `monto_miles`: con separador de miles ("16,380.00"), en los totales, el neto
  pendiente, las cuotas y la descripción.
- `monto_simple`: sin separador de miles ("16380.00", "1932.84"), en el valor
  unitario y en el monto de la detracción.
- Fechas `dd/mm/aaaa`.
"""
from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

CENTIMO = Decimal("0.01")


def redondear(valor: Decimal) -> Decimal:
    """Redondeo a 2 decimales HALF_UP (como se redondean los montos de SUNAT)."""
    return Decimal(valor).quantize(CENTIMO, rounding=ROUND_HALF_UP)


def monto_miles(valor: Decimal) -> str:
    """`Decimal("16380")` -> `"16,380.00"`."""
    return f"{redondear(valor):,.2f}"


def monto_simple(valor: Decimal) -> str:
    """`Decimal("1932.84")` -> `"1932.84"` (sin separador de miles)."""
    return f"{redondear(valor):.2f}"


def numero_flexible(valor: Decimal) -> str:
    """Al menos 2 decimales, más si el valor los tiene (máximo 6): "16380.00", "0.125"."""
    v = Decimal(valor)
    if v == v.quantize(CENTIMO):
        return f"{v:.2f}"
    texto = f"{v.normalize():f}"
    return texto


def fecha_corta(dia: date) -> str:
    """`date(2026, 9, 12)` -> `"12/09/2026"`."""
    return dia.strftime("%d/%m/%Y")


def numero_preliminar_texto(numero: int | None) -> str:
    """`7` -> `"P-0007"`; sin número -> `"P-S/N"`."""
    return f"P-{numero:04d}" if numero else "P-S/N"
