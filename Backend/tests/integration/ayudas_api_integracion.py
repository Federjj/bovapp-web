"""Ayudas compartidas por las pruebas de integración de la API.

No contiene pruebas: define la sesión web de prueba (`SesionWeb`), que manda la
cabecera CSRF como el frontend, y atajos para crear buses, tarifas y días
trabajados por la API real. Las fixtures que las usan están en `conftest.py`.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any
from uuid import UUID

import httpx

from bovapp.services.security import HEADER_CSRF

CONTRASENA_PRUEBA = "clave-de-prueba-123"


def dec(valor: Any) -> Decimal:
    """Convierte un monto del JSON (string o número) a Decimal comparable."""
    return Decimal(str(valor))


@dataclass
class SesionWeb:
    """Sesión web abierta con el login real (cookies + token CSRF).

    Los métodos de mutación (`post`, `put`, `patch`, `delete`) agregan la
    cabecera `X-CSRF-Token` como hace el frontend; pasa `csrf=False` para
    omitirla y comprobar el rechazo.
    """

    cliente: httpx.AsyncClient
    usuario_id: UUID
    email: str
    csrf: str

    def _cabeceras(self, extra: dict[str, str] | None, csrf: bool) -> dict[str, str]:
        cabeceras: dict[str, str] = {}
        if csrf:
            cabeceras[HEADER_CSRF] = self.csrf
        if extra:
            cabeceras.update(extra)
        return cabeceras

    async def get(self, url: str, **kw: Any) -> httpx.Response:
        return await self.cliente.get(url, **kw)

    async def post(
        self, url: str, *, csrf: bool = True, headers: dict[str, str] | None = None, **kw: Any
    ) -> httpx.Response:
        return await self.cliente.post(url, headers=self._cabeceras(headers, csrf), **kw)

    async def put(
        self, url: str, *, csrf: bool = True, headers: dict[str, str] | None = None, **kw: Any
    ) -> httpx.Response:
        return await self.cliente.put(url, headers=self._cabeceras(headers, csrf), **kw)

    async def patch(
        self, url: str, *, csrf: bool = True, headers: dict[str, str] | None = None, **kw: Any
    ) -> httpx.Response:
        return await self.cliente.patch(url, headers=self._cabeceras(headers, csrf), **kw)

    async def delete(
        self, url: str, *, csrf: bool = True, headers: dict[str, str] | None = None, **kw: Any
    ) -> httpx.Response:
        return await self.cliente.delete(url, headers=self._cabeceras(headers, csrf), **kw)


async def crear_bus(sesion: SesionWeb, placa: str, alias: str, **extra: Any) -> dict[str, Any]:
    """Crea un bus por la API y devuelve el JSON de respuesta."""
    resp = await sesion.post("/api/buses", json={"placa": placa, "alias": alias, **extra})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def crear_tarifa(
    sesion: SesionWeb,
    bus_id: int,
    valor: str,
    fecha_inicio: str,
    fecha_fin: str | None = None,
) -> dict[str, Any]:
    """Crea una tarifa por la API (POST /api/tarifas)."""
    resp = await sesion.post(
        "/api/tarifas",
        json={
            "bus_id": bus_id,
            "valor": valor,
            "fecha_inicio": fecha_inicio,
            "fecha_fin": fecha_fin,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def cambiar_tarifa(
    sesion: SesionWeb,
    bus_id: int,
    nuevo_valor: str,
    fecha_inicio: str,
    fecha_fin: str | None,
    **extra: Any,
) -> dict[str, Any]:
    """Aplica un cambio de tarifa por rango (POST /api/tarifas/change)."""
    resp = await sesion.post(
        "/api/tarifas/change",
        json={
            "bus_id": bus_id,
            "nuevo_valor": nuevo_valor,
            "fecha_inicio": fecha_inicio,
            "fecha_fin": fecha_fin,
            **extra,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def marcar_dia(
    sesion: SesionWeb,
    bus_id: int,
    fecha: str,
    trabajado: bool,
    tarifa_id: int | None = None,
) -> dict[str, Any]:
    """Marca un día como lo hace la web: con la tarifa del día del calendario."""
    resp = await sesion.post(
        "/api/records",
        json={
            "bus_id": bus_id,
            "fecha": fecha,
            "trabajado": trabajado,
            "tarifa_aplicada_id": tarifa_id,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def crear_gasto(sesion: SesionWeb, **datos: Any) -> dict[str, Any]:
    """POST /api/expenses verificando 201."""
    resp = await sesion.post("/api/expenses", json=datos)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def crear_ingreso(sesion: SesionWeb, **datos: Any) -> dict[str, Any]:
    """POST /api/extra-incomes verificando 201."""
    resp = await sesion.post("/api/extra-incomes", json=datos)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def calendario(sesion: SesionWeb, bus_id: int, year: int, month: int) -> dict[str, Any]:
    """GET /api/calendar del mes, verificando que responda 200."""
    resp = await sesion.get(
        "/api/calendar", params={"bus_id": bus_id, "year": year, "month": month}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def dashboard(
    sesion: SesionWeb, desde: str, hasta: str, bus_ids: str | None = None
) -> dict[str, Any]:
    """GET /api/dashboard del rango, verificando que responda 200."""
    params: dict[str, str] = {"desde": desde, "hasta": hasta}
    if bus_ids is not None:
        params["bus_ids"] = bus_ids
    resp = await sesion.get("/api/dashboard", params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


def dia(calendario_json: dict[str, Any], fecha: str) -> dict[str, Any]:
    """Devuelve el día `fecha` (YYYY-MM-DD) de la respuesta del calendario."""
    for d in calendario_json["days"]:
        if d["fecha"] == fecha:
            return d
    raise AssertionError(f"El calendario no trae el día {fecha}")
