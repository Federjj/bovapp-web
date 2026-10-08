"""Errores de validación de pydantic explicados en español.

Pydantic describe los errores en inglés ("String should have at most 2000
characters"). Este módulo los traduce a frases cortas en español para que
las vean una persona o una IA (la línea de comandos, la API y Sia usan lo
mismo):

    items[1].descripcion: es demasiado largo (máximo 2000 caracteres)
    emisor.ruc: debe tener 11 dígitos
    dias_de_credito: campo no reconocido (revisa cómo está escrito)
"""
from __future__ import annotations

from typing import Any

from pydantic import ValidationError

_RE_RUC = r"^\d{11}$"


def _campo(loc: tuple[Any, ...]) -> str:
    """`("items", 0, "descripcion")` -> `"items[1].descripcion"`."""
    texto = ""
    for parte in loc:
        if isinstance(parte, int):
            texto += f"[{parte + 1}]"
        else:
            texto += f".{parte}" if texto else str(parte)
    return texto


def _mensaje(err: dict[str, Any]) -> str:
    tipo = err.get("type", "")
    ctx = err.get("ctx") or {}
    if tipo == "missing":
        return "falta este dato"
    if tipo == "extra_forbidden":
        return "campo no reconocido (revisa cómo está escrito)"
    if tipo == "string_too_long":
        return f"es demasiado largo (máximo {ctx.get('max_length')} caracteres)"
    if tipo == "string_too_short":
        return "no puede estar vacío"
    if tipo == "string_pattern_mismatch":
        if ctx.get("pattern") == _RE_RUC:
            return "debe tener 11 dígitos"
        return "el formato no es válido"
    if tipo in ("too_long",):
        return f"admite como máximo {ctx.get('max_length')} elementos"
    if tipo in ("too_short",):
        return f"debe tener al menos {ctx.get('min_length')} elemento(s)"
    if tipo == "greater_than":
        return f"debe ser mayor que {ctx.get('gt')}"
    if tipo == "greater_than_equal":
        return f"debe ser mayor o igual que {ctx.get('ge')}"
    if tipo == "less_than":
        return f"debe ser menor que {ctx.get('lt')}"
    if tipo == "less_than_equal":
        return f"no puede pasar de {ctx.get('le')}"
    if tipo == "decimal_max_places" and ctx.get("decimal_places") is not None:
        return f"admite como máximo {ctx.get('decimal_places')} decimales"
    if tipo == "decimal_max_digits" and ctx.get("max_digits") is not None:
        return f"admite como máximo {ctx.get('max_digits')} cifras"
    if tipo in ("decimal_parsing", "decimal_type", "float_parsing", "float_type",
                "int_parsing", "int_type", "int_from_float", "decimal_max_places",
                "decimal_max_digits", "finite_number"):
        return "debe ser un número válido"
    if tipo in ("date_parsing", "date_from_datetime_parsing", "date_from_datetime_inexact",
                "date_type"):
        return "la fecha no es válida (usa AAAA-MM-DD)"
    if tipo in ("string_type", "string_unicode"):
        return "debe ser un texto"
    if tipo in ("list_type",):
        return "debe ser una lista"
    if tipo in ("model_type", "model_attributes_type", "dict_type"):
        return "debe ser un objeto con sus campos"
    if tipo in ("bool_parsing", "bool_type"):
        return "debe ser true o false"
    if tipo in ("literal_error", "enum"):
        return f"debe ser uno de estos valores: {ctx.get('expected')}"
    if tipo in ("value_error", "assertion_error"):
        # Mensajes propios (ya en español) de los validadores del modelo.
        error = ctx.get("error")
        return str(error) if error else str(err.get("msg", ""))
    return str(err.get("msg", "dato no válido"))


def explicar_error(err: dict[str, Any]) -> str:
    """La explicación en español de un error de pydantic, sin el campo."""
    return _mensaje(err)


def errores_legibles(exc: ValidationError) -> list[str]:
    """Una línea por error: `campo: explicación en español`."""
    salida = []
    for err in exc.errors():
        campo = _campo(tuple(err.get("loc", ())))
        mensaje = _mensaje(err)
        salida.append(f"{campo}: {mensaje}" if campo else mensaje)
    return salida
