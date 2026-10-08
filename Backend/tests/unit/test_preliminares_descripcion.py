"""Descripción del servicio y semanas ISO (services/preliminares/descripcion.py).

La plantilla reproduce el texto que el cliente ya recibe (con placas
ficticias en estas pruebas): "... CORRESPONDIENTE AL SERVICIO PRINCIPAL POR
S/3,520.00" (o "SERVICIO DE VIAJES INTERNOS"), "S/" pegado al monto, coma
tras el paréntesis, "/" entre placas y "EN LA UNIDAD" con una sola placa.
Las semanas son ISO; el texto es "SEMANA 30", "SEMANA 29 Y 30" o "SEMANAS
28, 29 Y 30".

Número de semana: el del pedido si lo trae; si solo hay fechas, las semanas
de los días que no son domingo (21/12/2025-27/12/2025 es la SEMANA 52 y no
"51 Y 52"; 13/09/2026-19/09/2026 es la 38; 03/11/2025-09/11/2025, con el
domingo final, la 45).

Un pedido por semanas nunca cobra semanas que no se pidieron: deben ser
seguidas (como mucho 6), pueden cruzar el año ([53, 1] con el año de la 53)
y, sin año, se toma la aparición más reciente de la primera semana. Un rango
escrito a mano junto con las semanas debe corresponder a ellas
(`semanas_sin_tocar`).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from bovapp.services.preliminares import (
    MAX_SEMANAS,
    anio_del_rango,
    anio_por_defecto,
    descripcion_servicio,
    lunes_a_domingo,
    ordenar_semanas,
    rango_de_semanas,
    semanas_del_servicio,
    semanas_iso,
    semanas_sin_tocar,
    texto_semanas,
)
from bovapp.services.preliminares.descripcion import unidades_texto
from bovapp.services.preliminares.formato import (
    fecha_corta,
    monto_miles,
    monto_simple,
    numero_flexible,
)

PLACAS = ["ABC-123", "DEF-456", "GHI-789"]


def test_semanas_iso_del_rango():
    assert semanas_iso(date(2026, 7, 13), date(2026, 7, 25)) == [(2026, 29), (2026, 30)]
    assert semanas_iso(date(2026, 7, 20), date(2026, 7, 25)) == [(2026, 30)]
    # El domingo pertenece a la misma semana ISO que el lunes anterior.
    assert semanas_iso(date(2026, 7, 13), date(2026, 7, 19)) == [(2026, 29)]


def test_semanas_iso_cruzando_el_anio():
    # 2026 tiene 53 semanas ISO: la 53 va del 28/12/2026 al 03/01/2027.
    assert semanas_iso(date(2026, 12, 28), date(2027, 1, 9)) == [(2026, 53), (2027, 1)]


def test_semanas_iso_rango_invalido():
    with pytest.raises(ValueError):
        semanas_iso(date(2026, 7, 25), date(2026, 7, 13))
    with pytest.raises(ValueError):
        semanas_iso(date(2026, 1, 1), date(2027, 6, 1))


@pytest.mark.parametrize(
    ("numeros", "esperado"),
    [
        ([30], "SEMANA 30"),
        ([29, 30], "SEMANA 29 Y 30"),
        ([28, 29, 30], "SEMANAS 28, 29 Y 30"),
        ([27, 28, 29, 30], "SEMANAS 27, 28, 29 Y 30"),
        ([53, 1], "SEMANA 53 Y 1"),
    ],
)
def test_texto_semanas(numeros, esperado):
    assert texto_semanas(numeros) == esperado


def test_texto_semanas_vacio():
    with pytest.raises(ValueError):
        texto_semanas([])


@pytest.mark.parametrize(
    ("anio", "semanas", "desde", "hasta"),
    [
        (2026, [29, 30], date(2026, 7, 13), date(2026, 7, 25)),
        (2026, [30], date(2026, 7, 20), date(2026, 7, 25)),
        (2026, [30, 29, 30], date(2026, 7, 13), date(2026, 7, 25)),
        (2026, [1], date(2025, 12, 29), date(2026, 1, 3)),
        (2026, [53], date(2026, 12, 28), date(2027, 1, 2)),
        # En el orden que vengan.
        (2026, [30, 29], date(2026, 7, 13), date(2026, 7, 25)),
        # Cruzando el año: 2026 tiene 53 semanas; la 1 es de 2027.
        (2026, [53, 1], date(2026, 12, 28), date(2027, 1, 9)),
        (2026, [1, 53], date(2026, 12, 28), date(2027, 1, 9)),
        (2026, [52, 53, 1, 2], date(2026, 12, 21), date(2027, 1, 16)),
        # 2025 tiene 52 semanas: después de la 52 viene la 1 de 2026.
        (2025, [52, 1], date(2025, 12, 22), date(2026, 1, 3)),
    ],
)
def test_rango_de_semanas_lunes_a_sabado(anio, semanas, desde, hasta):
    assert rango_de_semanas(anio, semanas) == (desde, hasta)


def test_semanas_que_cruzan_el_anio_dan_el_texto_correcto():
    assert ordenar_semanas(2026, [1, 53]) == [(2026, 53), (2027, 1)]
    desde, hasta = rango_de_semanas(2026, [53, 1])
    texto = descripcion_servicio(desde, hasta, ["ABC-123"], "principales", Decimal("100"))
    assert "EN LA SEMANA 53 Y 1 (DESDE EL 28/12/2026 HASTA EL 09/01/2027)" in texto


@pytest.mark.parametrize(
    ("anio", "semanas", "mensaje"),
    [
        (2026, [0], "fuera de rango"),
        (2026, [54], "fuera de rango"),
        (2027, [53], "no tiene la semana 53"),
        (2026, [], "no hay semanas"),
        # Antes [28, 30] cobraba también la 29 sin avisar.
        (2026, [28, 30], "falta la semana 29"),
        (2026, [27, 31], "faltan las semanas 28, 29 y 30"),
        (2026, [1, 30], "faltan 28 semanas"),
        # Antes [52, 1] o [53, 1] cobraban casi todo el año.
        (2026, [52, 1], "está la semana 53 de 2026"),
        (2027, [53, 1], "no tiene la semana 53"),
        (2026, list(range(20, 21 + MAX_SEMANAS)), f"como máximo {MAX_SEMANAS} semanas"),
    ],
)
def test_rango_de_semanas_invalido(anio, semanas, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        rango_de_semanas(anio, semanas)


@pytest.mark.parametrize(
    ("semanas", "hoy", "anio"),
    [
        ([29, 30], date(2026, 10, 7), 2026),
        ([1], date(2026, 7, 1), 2026),
        # En enero de 2027 la 53 y la 52 todavía son de 2026.
        ([53, 1], date(2027, 1, 5), 2026),
        ([1, 53], date(2027, 1, 12), 2026),
        ([52], date(2027, 1, 12), 2026),
        # El 1/1/2027 es de la semana 53 de 2026 (año ISO 2026).
        ([52, 53], date(2027, 1, 1), 2026),
        # La semana en curso es del año actual.
        ([41], date(2026, 10, 7), 2026),
    ],
)
def test_anio_por_defecto_es_el_de_la_semana_mas_reciente(semanas, hoy, anio):
    assert anio_por_defecto(semanas, hoy) == anio


def test_descripcion_viajes_principales():
    texto = descripcion_servicio(
        date(2026, 7, 13), date(2026, 7, 25), PLACAS, "principales", Decimal("16380")
    )
    assert texto == (
        "POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LA SEMANA 29 Y 30 "
        "(DESDE EL 13/07/2026 HASTA EL 25/07/2026), EN LAS UNIDADES ABC-123/DEF-456/GHI-789 "
        "CORRESPONDIENTE AL SERVICIO PRINCIPAL POR S/16,380.00"
    )


def test_descripcion_viajes_internos():
    texto = descripcion_servicio(
        date(2026, 7, 20), date(2026, 7, 25), ["ghi-789", " ABC-123 "], "internos", Decimal("660")
    )
    assert texto == (
        "POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LA SEMANA 30 "
        "(DESDE EL 20/07/2026 HASTA EL 25/07/2026), EN LAS UNIDADES GHI-789/ABC-123 "
        "CORRESPONDIENTE AL SERVICIO DE VIAJES INTERNOS POR S/660.00"
    )


def test_descripcion_con_una_sola_unidad_y_tres_semanas():
    texto = descripcion_servicio(
        date(2026, 7, 6), date(2026, 7, 25), ["ABC-123"], "principales", Decimal("1234567.5")
    )
    assert "TRABAJADORES EN LAS SEMANAS 28, 29 Y 30 (DESDE EL 06/07/2026" in texto
    assert "EN LA UNIDAD ABC-123 CORRESPONDIENTE" in texto
    assert texto.endswith("POR S/1,234,567.50")


def test_descripcion_validaciones():
    with pytest.raises(ValueError):
        descripcion_servicio(date(2026, 7, 13), date(2026, 7, 25), PLACAS, "otro", Decimal("1"))  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        descripcion_servicio(date(2026, 7, 13), date(2026, 7, 25), [" "], "principales",
                             Decimal("1"))


def test_unidades_texto():
    assert unidades_texto(["abc-123", "", "def-456"]) == "ABC-123/DEF-456"


def test_formatos_de_numeros_y_fechas():
    assert monto_miles(Decimal("16380")) == "16,380.00"
    assert monto_miles(Decimal("1234567.005")) == "1,234,567.01"
    assert monto_simple(Decimal("1932.84")) == "1932.84"
    assert monto_simple(Decimal("12345.675")) == "12345.68"
    assert numero_flexible(Decimal("16380")) == "16380.00"
    assert numero_flexible(Decimal("1")) == "1.00"
    assert numero_flexible(Decimal("0.125")) == "0.125"
    assert fecha_corta(date(2026, 9, 7)) == "07/09/2026"


# ───────────────────────────── semanas sin domingo inicial ─────────────────────────────


@pytest.mark.parametrize(
    ("desde", "hasta", "semanas"),
    [
        # Un domingo suelto al inicio se cobra con la semana del lunes siguiente.
        (date(2025, 12, 21), date(2025, 12, 27), [(2025, 52)]),
        (date(2026, 9, 13), date(2026, 9, 19), [(2026, 38)]),
        # El domingo final ya es de la misma semana ISO.
        (date(2025, 11, 3), date(2025, 11, 9), [(2025, 45)]),
        # Lunes a sábado de dos semanas (el domingo del medio no cambia nada).
        (date(2026, 7, 13), date(2026, 7, 25), [(2026, 29), (2026, 30)]),
        # Feriado al inicio (empieza martes) y semana corta (lunes a jueves).
        (date(2025, 7, 29), date(2025, 8, 2), [(2025, 31)]),
        (date(2025, 3, 3), date(2025, 3, 6), [(2025, 10)]),
        # Un único domingo: su semana ISO.
        (date(2026, 7, 19), date(2026, 7, 19), [(2026, 29)]),
        # Cruzando el año.
        (date(2026, 12, 27), date(2027, 1, 9), [(2026, 53), (2027, 1)]),
    ],
)
def test_semanas_del_servicio_no_cuentan_el_domingo(desde, hasta, semanas):
    assert semanas_del_servicio(desde, hasta) == semanas


def test_semanas_del_servicio_rango_invalido():
    with pytest.raises(ValueError, match="anterior"):
        semanas_del_servicio(date(2026, 7, 25), date(2026, 7, 13))


@pytest.mark.parametrize(
    ("desde", "hasta", "texto"),
    [
        (date(2025, 12, 21), date(2025, 12, 27),
         "EN LA SEMANA 52 (DESDE EL 21/12/2025 HASTA EL 27/12/2025),"),
        (date(2026, 9, 13), date(2026, 9, 19),
         "EN LA SEMANA 38 (DESDE EL 13/09/2026 HASTA EL 19/09/2026),"),
        (date(2025, 11, 3), date(2025, 11, 9),
         "EN LA SEMANA 45 (DESDE EL 03/11/2025 HASTA EL 09/11/2025),"),
    ],
)
def test_descripcion_con_semanas_deducidas_de_las_fechas(desde, hasta, texto):
    descripcion = descripcion_servicio(desde, hasta, ["ABC-123"], "principales",
                                       Decimal("3520"))
    assert texto in descripcion
    # Antes salía "SEMANA 51 Y 52", "SEMANA 37 Y 38"...
    assert " Y " not in descripcion.split("(")[0]


def test_descripcion_usa_las_semanas_del_pedido():
    # El domingo 21/12/2025 que el cliente cobra con la semana 52.
    texto = descripcion_servicio(
        date(2025, 12, 21), date(2025, 12, 27), ["DEF-456", "ABC-123"], "principales",
        Decimal("3520"), semanas=[52],
    )
    assert texto == (
        "POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LA SEMANA 52 "
        "(DESDE EL 21/12/2025 HASTA EL 27/12/2025), EN LAS UNIDADES DEF-456/ABC-123 "
        "CORRESPONDIENTE AL SERVICIO PRINCIPAL POR S/3,520.00"
    )
    # Las semanas del pedido mandan, en el orden recibido (cruce de año).
    cruce = descripcion_servicio(date(2026, 12, 28), date(2027, 1, 9), ["ABC-123"],
                                 "internos", Decimal("660"), semanas=[53, 1])
    assert "EN LA SEMANA 53 Y 1 (DESDE EL 28/12/2026" in cruce
    tres = descripcion_servicio(date(2026, 7, 6), date(2026, 7, 25), ["ABC-123"],
                                "principales", Decimal("1"), semanas=[28, 29, 30])
    assert "EN LAS SEMANAS 28, 29 Y 30 (DESDE" in tres
    with pytest.raises(ValueError, match="fuera de rango"):
        descripcion_servicio(date(2026, 7, 6), date(2026, 7, 25), ["ABC-123"],
                             "principales", Decimal("1"), semanas=[54])


def test_descripcion_servicio_principal_con_una_unidad():
    texto = descripcion_servicio(date(2026, 9, 28), date(2026, 10, 3), ["abc-123"],
                                 "principales", Decimal("3520"))
    assert texto == (
        "POR LA PRESTACIÓN DEL SERVICIO DE TRANSPORTE DE TRABAJADORES EN LA SEMANA 40 "
        "(DESDE EL 28/09/2026 HASTA EL 03/10/2026), EN LA UNIDAD ABC-123 "
        "CORRESPONDIENTE AL SERVICIO PRINCIPAL POR S/3,520.00"
    )
    assert "VIAJES PRINCIPALES" not in texto


def test_anio_del_rango_y_semana_lunes_a_domingo():
    assert anio_del_rango(date(2025, 12, 21)) == 2025  # domingo: semana 52 de 2025
    assert anio_del_rango(date(2025, 12, 28)) == 2026  # domingo: semana 1 de 2026
    assert anio_del_rango(date(2026, 12, 28)) == 2026  # lunes de la semana 53
    assert anio_del_rango(date(2027, 1, 1)) == 2026
    assert lunes_a_domingo([(2026, 29), (2026, 30)]) == (date(2026, 7, 13), date(2026, 7, 26))
    assert lunes_a_domingo([(2026, 53), (2027, 1)]) == (date(2026, 12, 28), date(2027, 1, 10))
    with pytest.raises(ValueError):
        lunes_a_domingo([])


@pytest.mark.parametrize(
    ("desde", "hasta", "semanas", "sin_tocar"),
    [
        (date(2025, 12, 21), date(2025, 12, 27), [(2025, 52)], []),
        (date(2025, 11, 3), date(2025, 11, 9), [(2025, 45)], []),
        (date(2026, 7, 13), date(2026, 7, 25), [(2026, 29), (2026, 30)], []),
        # Solo trabajaron la primera semana: la 30 queda sin tocar.
        (date(2026, 7, 13), date(2026, 7, 18), [(2026, 29), (2026, 30)], [(2026, 30)]),
        # Un único domingo al inicio puede ir con cualquiera de las dos semanas.
        (date(2025, 12, 21), date(2025, 12, 21), [(2025, 52)], []),
        (date(2025, 12, 21), date(2025, 12, 21), [(2025, 51)], []),
        # La 1 de 2026 no se toca: no es un error aquí (quien llama decide).
        (date(2025, 12, 21), date(2025, 12, 27), [(2025, 52), (2026, 1)], [(2026, 1)]),
    ],
)
def test_semanas_sin_tocar(desde, hasta, semanas, sin_tocar):
    assert semanas_sin_tocar(desde, hasta, semanas) == sin_tocar


@pytest.mark.parametrize(
    ("desde", "hasta", "semanas", "mensaje"),
    [
        (date(2026, 7, 13), date(2026, 7, 25), [(2026, 29)], "incluye días de la semana 30"),
        # El domingo inicial no es de la semana pedida ni de la siguiente.
        (date(2026, 7, 12), date(2026, 7, 12), [(2026, 30)], "el domingo 12/07/2026"),
        # Un domingo al final no se cobra con la semana siguiente.
        (date(2025, 11, 3), date(2025, 11, 9), [(2025, 46)], "incluye días de la semana 45"),
    ],
)
def test_semanas_sin_tocar_errores(desde, hasta, semanas, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        semanas_sin_tocar(desde, hasta, semanas)
