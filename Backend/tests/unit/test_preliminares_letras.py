"""Montos en letras de las preliminares (services/preliminares/letras.py).

Cubre la leyenda "SON: ..." con el formato de SUNAT ("... Y NN/100 SOLES",
también "Y 00/100") y los casos del español que suelen fallar: UNO/UN,
VEINTIUNO/VEINTIÚN, las tildes de 16, 22, 23 y 26, CIEN/CIENTO, MIL sin "UN",
UN MILLÓN, MILLONES y MIL MILLONES. La conversión es propia: no usa
services/tts.py, que tiene errores conocidos con 10, 101-199 y los millones.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from bovapp.services.preliminares.letras import entero_en_letras, monto_en_letras


@pytest.mark.parametrize(
    ("numero", "esperado"),
    [
        (0, "CERO"),
        (1, "UNO"),
        (2, "DOS"),
        (9, "NUEVE"),
        (10, "DIEZ"),
        (11, "ONCE"),
        (15, "QUINCE"),
        (16, "DIECISÉIS"),
        (19, "DIECINUEVE"),
        (20, "VEINTE"),
        (21, "VEINTIUNO"),
        (22, "VEINTIDÓS"),
        (23, "VEINTITRÉS"),
        (26, "VEINTISÉIS"),
        (29, "VEINTINUEVE"),
        (30, "TREINTA"),
        (31, "TREINTA Y UNO"),
        (45, "CUARENTA Y CINCO"),
        (99, "NOVENTA Y NUEVE"),
        (100, "CIEN"),
        (101, "CIENTO UNO"),
        (110, "CIENTO DIEZ"),
        (115, "CIENTO QUINCE"),
        (121, "CIENTO VEINTIUNO"),
        (199, "CIENTO NOVENTA Y NUEVE"),
        (200, "DOSCIENTOS"),
        (500, "QUINIENTOS"),
        (600, "SEISCIENTOS"),
        (700, "SETECIENTOS"),
        (608, "SEISCIENTOS OCHO"),
        (900, "NOVECIENTOS"),
        (999, "NOVECIENTOS NOVENTA Y NUEVE"),
        (1000, "MIL"),
        (1001, "MIL UNO"),
        (1100, "MIL CIEN"),
        (1101, "MIL CIENTO UNO"),
        (1021, "MIL VEINTIUNO"),
        (2000, "DOS MIL"),
        (10000, "DIEZ MIL"),
        (16380, "DIECISÉIS MIL TRESCIENTOS OCHENTA"),
        (19328, "DIECINUEVE MIL TRESCIENTOS VEINTIOCHO"),
        (21000, "VEINTIÚN MIL"),
        (21021, "VEINTIÚN MIL VEINTIUNO"),
        (31000, "TREINTA Y UN MIL"),
        (100000, "CIEN MIL"),
        (100100, "CIEN MIL CIEN"),
        (101000, "CIENTO UN MIL"),
        (121000, "CIENTO VEINTIÚN MIL"),
        (200001, "DOSCIENTOS MIL UNO"),
        (999999, "NOVECIENTOS NOVENTA Y NUEVE MIL NOVECIENTOS NOVENTA Y NUEVE"),
        (1000000, "UN MILLÓN"),
        (1000001, "UN MILLÓN UNO"),
        (1001000, "UN MILLÓN MIL"),
        (1500000, "UN MILLÓN QUINIENTOS MIL"),
        (2000000, "DOS MILLONES"),
        (21000000, "VEINTIÚN MILLONES"),
        (101000000, "CIENTO UN MILLONES"),
        (1000000000, "MIL MILLONES"),
        (2001000000, "DOS MIL UN MILLONES"),
        (
            999999999999,
            "NOVECIENTOS NOVENTA Y NUEVE MIL NOVECIENTOS NOVENTA Y NUEVE MILLONES "
            "NOVECIENTOS NOVENTA Y NUEVE MIL NOVECIENTOS NOVENTA Y NUEVE",
        ),
    ],
)
def test_entero_en_letras(numero, esperado):
    assert entero_en_letras(numero) == esperado


@pytest.mark.parametrize(
    ("monto", "esperado"),
    [
        # Los dos ejemplos reales (formato de la representación impresa de SUNAT).
        (Decimal("19328.40"), "DIECINUEVE MIL TRESCIENTOS VEINTIOCHO Y 40/100 SOLES"),
        (Decimal("608.00"), "SEISCIENTOS OCHO Y 00/100 SOLES"),
        (Decimal("608"), "SEISCIENTOS OCHO Y 00/100 SOLES"),
        ("1.00", "UNO Y 00/100 SOLES"),
        ("1.5", "UNO Y 50/100 SOLES"),
        ("21.07", "VEINTIUNO Y 07/100 SOLES"),
        ("0.99", "CERO Y 99/100 SOLES"),
        ("1000000.10", "UN MILLÓN Y 10/100 SOLES"),
        (Decimal("118"), "CIENTO DIECIOCHO Y 00/100 SOLES"),
        # Redondeo HALF_UP a céntimos antes de escribir.
        (Decimal("0.005"), "CERO Y 01/100 SOLES"),
        (Decimal("1.995"), "DOS Y 00/100 SOLES"),
        (Decimal("10.994"), "DIEZ Y 99/100 SOLES"),
        (12, "DOCE Y 00/100 SOLES"),
    ],
)
def test_monto_en_letras(monto, esperado):
    assert monto_en_letras(monto) == esperado


def test_moneda_configurable():
    assert monto_en_letras(Decimal("5"), "DÓLARES AMERICANOS") == (
        "CINCO Y 00/100 DÓLARES AMERICANOS"
    )


@pytest.mark.parametrize("valor", [-1, 10**12])
def test_entero_fuera_de_rango(valor):
    with pytest.raises(ValueError):
        entero_en_letras(valor)


def test_entero_rechaza_no_enteros():
    with pytest.raises(TypeError):
        entero_en_letras(1.0)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        entero_en_letras(True)  # type: ignore[arg-type]


def test_monto_rechaza_float_y_negativos():
    with pytest.raises(TypeError):
        monto_en_letras(1.5)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        monto_en_letras(Decimal("-0.01"))
