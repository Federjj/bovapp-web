"""Revisiones de texto compartidas por los esquemas de entrada de la API.

PostgreSQL no guarda el carácter nulo (U+0000) en una columna de texto: el
INSERT/UPDATE falla con SQLSTATE 22021 (`CharacterNotInRepertoireError`).
Un JSON con "\\u0000" es válido y pydantic lo acepta, así que sin esta
revisión guardar ese dato respondía 500. Se rechazan también los demás
caracteres de control (C0 y DEL), que nadie escribe a propósito y solo llegan
al pegar texto de otro programa; la tabulación y los saltos de línea se
permiten.
"""
from __future__ import annotations

import re

_RE_CARACTER_DE_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

#: Explicación corta, sin el nombre del campo ("Razón social: tiene ...").
MENSAJE_CARACTERES_NO_VALIDOS = "tiene caracteres no válidos"


def tiene_caracteres_de_control(texto: str) -> bool:
    """¿`texto` trae el carácter nulo u otro carácter de control (salvo tab y saltos)?"""
    return bool(_RE_CARACTER_DE_CONTROL.search(texto))
