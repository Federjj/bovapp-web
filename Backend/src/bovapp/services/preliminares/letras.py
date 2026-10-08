"""Montos en letras para la leyenda "SON: ..." de la preliminar.

Formato de la representación impresa de SUNAT (verificado en facturas reales):

    19328.40 -> "DIECINUEVE MIL TRESCIENTOS VEINTIOCHO Y 40/100 SOLES"
      778.80 -> "SETECIENTOS SETENTA Y OCHO Y 80/100 SOLES"

Es decir: la parte entera en palabras, en mayúsculas; los céntimos siempre
como `NN/100` (también `00/100`), unidos con "Y"; y al final la moneda.

Reglas del español que se aplican (y que son las que suelen fallar):
- 1 se escribe UNO cuando cierra el número ("CIENTO UNO Y 00/100 SOLES") y UN
  delante de MIL o MILLÓN ("UN MILLÓN", "VEINTIÚN MIL", "CIENTO UN MIL").
- 21 es VEINTIUNO (o VEINTIÚN delante de MIL/MILLONES); 16, 22, 23 y 26
  llevan tilde: DIECISÉIS, VEINTIDÓS, VEINTITRÉS, VEINTISÉIS.
- 100 es CIEN y 101-199 es CIENTO ...; 1000 es MIL (no "UN MIL").
- 1 000 000 es UN MILLÓN; desde 2 000 000, MILLONES; 10^9 es MIL MILLONES.

Implementación propia: no reutiliza `services/tts.py` (tiene errores
conocidos con 10, 101-199 y los millones).
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

_UNIDADES = ["", "UNO", "DOS", "TRES", "CUATRO", "CINCO", "SEIS", "SIETE", "OCHO", "NUEVE"]
_DIEZ_A_VEINTINUEVE = [
    "DIEZ", "ONCE", "DOCE", "TRECE", "CATORCE", "QUINCE", "DIECISÉIS", "DIECISIETE",
    "DIECIOCHO", "DIECINUEVE", "VEINTE", "VEINTIUNO", "VEINTIDÓS", "VEINTITRÉS",
    "VEINTICUATRO", "VEINTICINCO", "VEINTISÉIS", "VEINTISIETE", "VEINTIOCHO", "VEINTINUEVE",
]
_DECENAS = [
    "", "", "", "TREINTA", "CUARENTA", "CINCUENTA", "SESENTA", "SETENTA", "OCHENTA", "NOVENTA",
]
_CENTENAS = [
    "", "CIENTO", "DOSCIENTOS", "TRESCIENTOS", "CUATROCIENTOS", "QUINIENTOS", "SEISCIENTOS",
    "SETECIENTOS", "OCHOCIENTOS", "NOVECIENTOS",
]

# Mayor entero soportado: 999 999 999 999 (menos de un billón).
MAXIMO_ENTERO = 10**12 - 1


def _hasta_99(n: int, apocope: bool) -> str:
    if n == 0:
        return ""
    if n < 10:
        palabra = _UNIDADES[n]
        return "UN" if (apocope and n == 1) else palabra
    if n < 30:
        palabra = _DIEZ_A_VEINTINUEVE[n - 10]
        return "VEINTIÚN" if (apocope and n == 21) else palabra
    decena, unidad = divmod(n, 10)
    if unidad == 0:
        return _DECENAS[decena]
    return f"{_DECENAS[decena]} Y {_hasta_99(unidad, apocope)}"


def _hasta_999(n: int, apocope: bool) -> str:
    if n == 100:
        return "CIEN"
    centena, resto = divmod(n, 100)
    partes = [_CENTENAS[centena], _hasta_99(resto, apocope)]
    return " ".join(p for p in partes if p)


def _menor_que_millon(n: int, apocope: bool) -> str:
    """0 < n < 1 000 000. `apocope`: el número va delante de MILLÓN/MILLONES."""
    miles, resto = divmod(n, 1000)
    partes: list[str] = []
    if miles == 1:
        partes.append("MIL")
    elif miles > 1:
        partes.append(f"{_hasta_999(miles, apocope=True)} MIL")
    if resto:
        partes.append(_hasta_999(resto, apocope))
    return " ".join(partes)


def entero_en_letras(n: int) -> str:
    """Entero no negativo en palabras (mayúsculas). `0` -> `"CERO"`."""
    if isinstance(n, bool) or not isinstance(n, int):
        raise TypeError("se esperaba un entero")
    if n < 0:
        raise ValueError("el número no puede ser negativo")
    if n > MAXIMO_ENTERO:
        raise ValueError("el número es demasiado grande (máximo 999 999 999 999)")
    if n == 0:
        return "CERO"
    millones, resto = divmod(n, 1_000_000)
    partes: list[str] = []
    if millones == 1:
        partes.append("UN MILLÓN")
    elif millones > 1:
        partes.append(f"{_menor_que_millon(millones, apocope=True)} MILLONES")
    if resto:
        partes.append(_menor_que_millon(resto, apocope=False))
    return " ".join(partes)


def monto_en_letras(monto: Decimal | int | str, moneda: str = "SOLES") -> str:
    """Monto con céntimos en el formato de SUNAT.

    >>> monto_en_letras(Decimal("19328.40"))
    'DIECINUEVE MIL TRESCIENTOS VEINTIOCHO Y 40/100 SOLES'
    >>> monto_en_letras(Decimal("778.80"))
    'SETECIENTOS SETENTA Y OCHO Y 80/100 SOLES'
    """
    if isinstance(monto, float):
        raise TypeError("usa Decimal o texto, no float (pierde precisión)")
    valor = Decimal(str(monto)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if valor < 0:
        raise ValueError("el monto no puede ser negativo")
    entero = int(valor)
    centimos = int((valor - entero) * 100)
    return f"{entero_en_letras(entero)} Y {centimos:02d}/100 {moneda}".strip()
