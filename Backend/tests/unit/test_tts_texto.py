"""Pruebas unitarias de las funciones puras de texto de `bovapp.services.tts`.

Antes de mandar la respuesta de Sia a ElevenLabs, `numbers_to_spoken` pasa
los montos en soles, fechas y porcentajes a palabras, y `humanize_for_voice`
limpia el markdown (tablas, listas, negritas, abreviaciones). Cubre:
- Montos "S/ 1,500.50" en palabras: singular "un sol", céntimos, "veintiún",
  miles, millones y los distintos formatos de "S/" (S/400, S/.50, s/ 5).
- Textos sin montos que deben quedar intactos (placas, códigos de bus, horas).
- Fechas dd/mm, dd/mm/aaaa y aaaa-mm-dd, y porcentajes (enteros y con
  decimales), también dentro de una frase típica de Sia con código de bus.
- Limpieza de markdown para voz.

NO se llama a ElevenLabs: solo se prueban funciones puras.

Varios casos están marcados como xfail estricto porque revelan errores reales
del conversor (ver la razón de cada marca).
"""
from __future__ import annotations

import re

import pytest

from bovapp.services.tts import humanize_for_voice, numbers_to_spoken

# ─────────────────────────── Marcas de errores conocidos ───────────────────────────

BUG_DIEZ = pytest.mark.xfail(
    strict=True,
    reason="BUG: _int_to_words(10) devuelve 'cero' (el 10 cae en la rama de unidades), "
    "así que S/ 10 se lee 'cero soles' y S/ 10,000 'cero mil soles'.",
)
BUG_CIENTO = pytest.mark.xfail(
    strict=True,
    reason="BUG: las centenas 101-199 usan 'cien' en vez de 'ciento' "
    "(S/ 120 se lee 'cien veinte soles').",
)
BUG_SIN_SEPARADOR = pytest.mark.xfail(
    strict=True,
    reason="BUG: _MONTO_RE prueba primero la alternativa con separador de miles y "
    "corta en 3 dígitos los montos sin coma: 'S/ 5000' se lee 'quinientos soles0'.",
)
BUG_MILLONES_DE = pytest.mark.xfail(
    strict=True,
    reason="BUG: con millones redondos falta la preposición 'de' "
    "('dos millones soles' en vez de 'dos millones de soles').",
)
BUG_UNO_EN_FECHAS = pytest.mark.xfail(
    strict=True,
    reason="BUG: en fechas se usa la forma apocopada 'un'/'veintiún' "
    "('el un de mayo', 'dos mil veintiún') en vez de 'uno'/'veintiuno'.",
)
BUG_ARTICULO_DOBLE = pytest.mark.xfail(
    strict=True,
    reason="BUG: la conversión de fechas antepone 'el' aunque el texto ya lo tenga: "
    "'vence el 15/03/2026' se lee 'vence el el quince de marzo...'.",
)
BUG_PORCENTAJE_DECIMAL = pytest.mark.xfail(
    strict=True,
    raises=AssertionError,
    reason="BUG: la regex de porcentajes solo toma los dígitos después del punto "
    "decimal: '12.5%' se lee '12.cinco por ciento'.",
)
BUG_COMA_PUNTO = pytest.mark.xfail(
    strict=True,
    reason="BUG: 'Etiqueta:' al final de línea se convierte en coma y luego el salto "
    "de línea en punto, dejando ',.' en el texto que lee el TTS.",
)


# ─────────────────────────── Montos en soles ───────────────────────────


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("S/ 1,500.50", "mil quinientos soles con cincuenta céntimos"),
        ("S/ 1", "un sol"),
        ("S/ 1.00", "un sol"),
        ("S/ 1.01", "un sol con un céntimo"),
        ("S/ 1.5", "un sol con cincuenta céntimos"),
        ("S/ 0.50", "cincuenta céntimos"),
        ("S/ 0.01", "un céntimo"),
        ("S/ 0", "cero soles"),
        ("S/ 0.00", "cero soles"),
        ("S/ 16", "dieciséis soles"),
        ("S/ 21", "veintiún soles"),
        ("S/ 0.21", "veintiún céntimos"),
        ("S/ 22.23", "veintidós soles con veintitrés céntimos"),
        ("S/ 31", "treinta y un soles"),
        ("S/ 41.31", "cuarenta y un soles con treinta y un céntimos"),
        ("S/ 100", "cien soles"),
        ("S/ 200", "doscientos soles"),
        ("S/ 500", "quinientos soles"),
        ("S/ 999.99", "novecientos noventa y nueve soles con noventa y nueve céntimos"),
    ],
)
def test_montos_menores_a_mil(texto, esperado):
    assert numbers_to_spoken(texto) == esperado


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("S/ 1,000", "mil soles"),
        ("S/ 1,100", "mil cien soles"),
        ("S/ 2,219.75", "dos mil doscientos diecinueve soles con setenta y cinco céntimos"),
        ("S/ 5,274.01", "cinco mil doscientos setenta y cuatro soles con un céntimo"),
        ("S/ 21,000", "veintiún mil soles"),
        ("S/ 100,000", "cien mil soles"),
        ("S/ 1,500,000", "un millón quinientos mil soles"),
        (
            "S/ 1,234,567",
            "un millón doscientos treinta y cuatro mil quinientos sesenta y siete soles",
        ),
    ],
)
def test_montos_con_miles_y_millones(texto, esperado):
    assert numbers_to_spoken(texto) == esperado


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("S/ 10", "diez soles"),
        ("S/ 0.10", "diez céntimos"),
        ("S/ 510", "quinientos diez soles"),
        ("S/ 1,010", "mil diez soles"),
        ("S/ 10,000", "diez mil soles"),
    ],
)
@BUG_DIEZ
def test_montos_con_diez(texto, esperado):
    assert numbers_to_spoken(texto) == esperado


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("S/ 101", "ciento un soles"),
        ("S/ 120", "ciento veinte soles"),
        ("S/ 150", "ciento cincuenta soles"),
        ("S/ 1,199.99", "mil ciento noventa y nueve soles con noventa y nueve céntimos"),
        ("S/ 115,000", "ciento quince mil soles"),
    ],
)
@BUG_CIENTO
def test_montos_entre_ciento_uno_y_ciento_noventa_y_nueve(texto, esperado):
    assert numbers_to_spoken(texto) == esperado


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("S/ 1234", "mil doscientos treinta y cuatro soles"),
        ("S/ 5000", "cinco mil soles"),
        ("S/ 2500.50", "dos mil quinientos soles con cincuenta céntimos"),
    ],
)
@BUG_SIN_SEPARADOR
def test_montos_de_cuatro_o_mas_cifras_sin_separador_de_miles(texto, esperado):
    assert numbers_to_spoken(texto) == esperado


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("S/ 1,000,000", "un millón de soles"),
        ("S/ 2,000,000", "dos millones de soles"),
    ],
)
@BUG_MILLONES_DE
def test_millones_redondos_llevan_de(texto, esperado):
    assert numbers_to_spoken(texto) == esperado


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("S/400", "cuatrocientos soles"),
        ("S/.50", "cincuenta soles"),  # notación antigua "S/." = soles, no céntimos
        ("S/. 50", "cincuenta soles"),
        ("s/ 5", "cinco soles"),
        ("S /  30", "treinta soles"),
    ],
)
def test_formatos_de_simbolo_de_soles(texto, esperado):
    assert numbers_to_spoken(texto) == esperado


def test_monto_dentro_de_una_frase_conserva_el_resto_del_texto():
    assert numbers_to_spoken("Total: S/ 1,215.") == "Total: mil doscientos quince soles."


def test_varios_montos_en_el_mismo_texto():
    assert (
        numbers_to_spoken("Ingresos S/ 500 y gastos S/ 200.40")
        == "Ingresos quinientos soles y gastos doscientos soles con cuarenta céntimos"
    )


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "Hoy no hubo gastos.",
        "el bus K1R hizo 3 viajes",
        "Llevo 76 galones",
        "Placa ABC-123 y buses P2R, G5S",
        "Hora 10:30",
        "Salió el sol",
        "Monto en S/ pendiente",
    ],
)
def test_textos_sin_montos_ni_fechas_quedan_intactos(texto):
    assert numbers_to_spoken(texto) == texto


# ─────────────────────────── Fechas y porcentajes ───────────────────────────


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("04/01", "el cuatro de enero"),
        ("04/01/2026", "el cuatro de enero de dos mil veintiséis"),
        ("2026-01-04", "el cuatro de enero de dos mil veintiséis"),
        ("28/09/2026", "el veintiocho de septiembre de dos mil veintiséis"),
    ],
)
def test_fechas_se_leen_en_palabras(texto, esperado):
    assert numbers_to_spoken(texto) == esperado


@pytest.mark.parametrize("texto", ["15/13", "32/01", "2026-13-01", "2026-01-32"])
def test_fechas_imposibles_quedan_intactas(texto):
    assert numbers_to_spoken(texto) == texto


@BUG_DIEZ
def test_fecha_del_dia_diez():
    assert numbers_to_spoken("2026-01-10") == "el diez de enero de dos mil veintiséis"


@pytest.mark.parametrize(
    "texto, aceptados",
    [
        ("01/05", {"el uno de mayo", "el primero de mayo"}),
        ("31/12", {"el treinta y uno de diciembre"}),
        ("15/03/2021", {"el quince de marzo de dos mil veintiuno"}),
    ],
)
@BUG_UNO_EN_FECHAS
def test_fechas_con_uno_no_usan_la_forma_apocopada(texto, aceptados):
    assert numbers_to_spoken(texto) in aceptados


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("Vence el 15/03/2026", "Vence el quince de marzo de dos mil veintiséis"),
        ("Vence el 2026-03-15", "Vence el quince de marzo de dos mil veintiséis"),
        ("del 04/01 al 06/01", "del cuatro de enero al seis de enero"),
    ],
)
@BUG_ARTICULO_DOBLE
def test_fecha_precedida_de_articulo_no_lo_duplica(texto, esperado):
    assert numbers_to_spoken(texto) == esperado


@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("50%", "cincuenta por ciento"),
        ("100%", "cien por ciento"),
        ("7 %", "siete por ciento"),
        ("Subió 25% este mes", "Subió veinticinco por ciento este mes"),
    ],
)
def test_porcentajes(texto, esperado):
    assert numbers_to_spoken(texto) == esperado


@BUG_DIEZ
def test_porcentaje_diez():
    assert numbers_to_spoken("10%") == "diez por ciento"


@pytest.mark.parametrize(
    "texto, aceptados",
    [
        (
            "Subió 12.5% este mes",
            {
                "Subió doce punto cinco por ciento este mes",
                "Subió doce coma cinco por ciento este mes",
            },
        ),
        (
            "margen de 37.5%",
            {
                "margen de treinta y siete punto cinco por ciento",
                "margen de treinta y siete coma cinco por ciento",
            },
        ),
    ],
)
@BUG_PORCENTAJE_DECIMAL
def test_porcentajes_con_decimales(texto, aceptados):
    assert numbers_to_spoken(texto) in aceptados


def test_frase_tipica_de_sia_con_codigo_de_bus_montos_y_porcentaje():
    """Respuesta realista: se convierten montos y porcentaje; el código de bus no."""
    assert numbers_to_spoken(
        "Bus K1R: S/ 350 de ingresos y S/ 45.50 de gastos, 13% del total."
    ) == (
        "Bus K1R: trescientos cincuenta soles de ingresos y cuarenta y cinco soles "
        "con cincuenta céntimos de gastos, trece por ciento del total."
    )


# ─────────────────────────── Limpieza de markdown para voz ───────────────────────────


def test_tabla_markdown_se_lee_como_filas_separadas_por_comas():
    tabla = (
        "| Fecha | Descripción | Monto |\n"
        "|---|:---:|---:|\n"
        "| 04/01/2026 | COMBUSTIBLE | S/ 1,215 |\n"
        "| 05/01/2026 | PEAJE | S/ 20 |\n"
        "\n"
        "Total: S/ 1,235"
    )
    assert humanize_for_voice(tabla) == (
        "Fecha, Descripción, Monto. 04/01/2026, combustible, S/ 1,215. "
        "05/01/2026, peaje, S/ 20. Total, S/ 1,235"
    )


def test_negritas_y_dos_puntos_se_limpian():
    assert humanize_for_voice("**Total:** S/ 100") == "Total, S/ 100"


def test_listas_y_saltos_de_linea_se_vuelven_pausas():
    assert humanize_for_voice("- ítem uno\n- ítem dos\n• ítem tres") == "ítem uno. ítem dos. ítem tres"
    assert humanize_for_voice("Resumen\n\n\nFin") == "Resumen. Fin"


def test_abreviaciones_tecnicas_se_expanden():
    assert (
        humanize_for_voice("Cargué 76GL de COMBUSTIBLE y 2 LT de aceite")
        == "Cargué 76 galones de combustible y 2 litros de aceite"
    )
    assert (
        humanize_for_voice("STKER nuevo, DOC del bus, APROX 5 KM")
        == "sticker nuevo, documento del bus, aproximadamente 5 kilómetros"
    )


def test_siglas_cortas_se_conservan_y_palabras_en_mayusculas_se_bajan():
    assert humanize_for_voice("El bus K1R pagó SOAT") == "El bus K1R pagó soat"
    assert humanize_for_voice("P2R y G5S: PEAJE") == "P2R y G5S, peaje"


def test_abreviaciones_no_tocan_palabras_que_las_contienen():
    assert humanize_for_voice("Hablo ingles y GLP") == "Hablo ingles y GLP"
    assert humanize_for_voice("Hora 10:30 ok") == "Hora 10:30 ok"
    assert humanize_for_voice("Hoy recorrí 5 m y 3 meses") == "Hoy recorrí 5 metros y 3 meses"


def test_texto_vacio_queda_vacio():
    assert humanize_for_voice("") == ""


def test_limpieza_seguida_de_conversion_como_en_el_asistente_de_voz():
    texto = humanize_for_voice("**Total:** S/ 1,500.50")
    assert numbers_to_spoken(texto) == "Total, mil quinientos soles con cincuenta céntimos"


@BUG_COMA_PUNTO
def test_etiqueta_al_final_de_linea_no_deja_coma_seguida_de_punto():
    resultado = humanize_for_voice("Ganancia bruta:\nS/ 500")
    assert not re.search(r",\s*\.", resultado), resultado
