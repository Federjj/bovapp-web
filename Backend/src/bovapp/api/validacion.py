"""Errores de validación (422) en español, como un texto en `detail`.

Por defecto FastAPI responde los errores de validación del cuerpo con una
lista en inglés (`[{"type": "string_too_long", "loc": [...], "msg":
"String should have at most 120 characters", ...}]`), y la web los mostraba
tal cual. Los routers que lo necesitan usan como `route_class` la clase que
arma `ruta_con_errores_en_espanol(nombres)`: cualquier error de validación
de la petición sale como `422 {"detail": "<texto en español>"}`, el mismo
formato que los `HTTPException(422, "...")` del resto de la API, que la web
ya muestra con `apiErrorMessage`.

El texto nombra el campo (con el nombre que ve el usuario) y, si es muy
largo, el máximo y cuántos caracteres tiene:
"Cuenta bancaria: máximo 120 caracteres (tiene 154)."
Los `ValueError` de los validadores propios ya son frases completas
("El CCI debe tener 20 dígitos (tiene 18)") y se usan tal cual.
"""
from __future__ import annotations

from collections.abc import Callable, Coroutine, Mapping, Sequence
from typing import Any

from fastapi import HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute


def _campo(err: Mapping[str, Any]) -> str | None:
    """Último tramo del `loc` que nombra un campo (sin "body" ni posiciones)."""
    for parte in reversed(tuple(err.get("loc") or ())):
        if isinstance(parte, str) and parte not in ("body", "query", "path", "header"):
            return parte
    return None


def _largo(valor: Any) -> int | None:
    return len(valor.strip()) if isinstance(valor, str) else None


def explicar_error(err: Mapping[str, Any], nombres: Mapping[str, str]) -> str:
    """Una frase en español (sin punto final) para un error de pydantic."""
    tipo = err.get("type", "")
    ctx = err.get("ctx") or {}
    campo = _campo(err)
    nombre = nombres.get(campo, campo) if campo else None
    sujeto = nombre or "Los datos"

    if tipo == "value_error":
        # Mensaje propio del validador ("El CCI debe tener 20 dígitos (tiene 18)").
        mensaje = str(ctx.get("error") or err.get("msg") or "").strip()
        if mensaje.lower().startswith("value error, "):
            mensaje = mensaje[len("value error, "):]
        return mensaje.rstrip(".") or f"{sujeto}: dato no válido"
    if tipo == "json_invalid":
        return "Los datos enviados no son un JSON válido"
    if tipo in ("model_type", "model_attributes_type", "dict_type") and not nombre:
        return "Los datos enviados no tienen el formato esperado"
    if tipo == "missing" and not nombre:
        return "Faltan los datos de la solicitud"
    if tipo == "string_too_long":
        tiene = _largo(err.get("input"))
        detalle = f" (tiene {tiene})" if tiene is not None else ""
        return f"{sujeto}: máximo {ctx.get('max_length')} caracteres{detalle}"
    if tipo == "string_too_short":
        return f"{sujeto}: mínimo {ctx.get('min_length')} caracteres"
    if tipo == "string_pattern_mismatch":
        return f"{sujeto}: no tiene el formato correcto"
    if tipo == "string_type":
        return f"{sujeto}: debe ser un texto"
    if tipo == "literal_error":
        return f"{sujeto}: no es una opción válida"
    if tipo == "missing":
        return f"{sujeto}: es obligatorio"
    if tipo == "extra_forbidden":
        return f"{sujeto}: campo desconocido"
    return f"{sujeto}: dato no válido"


def mensaje_validacion(
    errores: Sequence[Mapping[str, Any]], nombres: Mapping[str, str]
) -> str:
    """Todas las frases, sin repetir, en un solo texto que termina en punto."""
    frases: list[str] = []
    for err in errores:
        frase = explicar_error(err, nombres)
        if frase not in frases:
            frases.append(frase)
    if not frases:
        return "Los datos enviados no son válidos."
    return ". ".join(frases) + "."


class _RutaConErroresEnEspanol(APIRoute):
    """`APIRoute` que convierte `RequestValidationError` en un 422 con texto."""

    nombres_campos: Mapping[str, str] = {}

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        original = super().get_route_handler()
        nombres = self.nombres_campos

        async def manejador(request: Request) -> Response:
            try:
                return await original(request)
            except RequestValidationError as exc:
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    mensaje_validacion(exc.errors(), nombres),
                ) from exc

        return manejador


def ruta_con_errores_en_espanol(nombres: Mapping[str, str]) -> type[APIRoute]:
    """Clase de ruta para `APIRouter(route_class=...)` con estos nombres de campo."""
    return type(
        "RutaConErroresEnEspanol",
        (_RutaConErroresEnEspanol,),
        {"nombres_campos": dict(nombres)},
    )
