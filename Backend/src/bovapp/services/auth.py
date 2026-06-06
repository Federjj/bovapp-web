"""Helpers de autenticación: resolver el `current_user` desde la request.

Dos transportes de token soportados:
  - **Web (cookies httpOnly)**: el access token viaja en la cookie `bov_access`.
    Para mutations exige double-submit CSRF (cookie `bov_csrf` == header `X-CSRF-Token`).
  - **Mobile (Authorization Bearer)**: el access token viaja en
    `Authorization: Bearer <jwt>`. NO requiere CSRF — los tokens en header son
    inherentemente CSRF-safe (un atacante cross-origin no puede setear headers
    custom, solo cookies).

Si no hay token (ninguno de los dos) o es inválido, levantamos 401.

Compatibilidad con código viejo (Fase 5.6): la función `get_current_user_id(db)`
sigue existiendo como fallback durante la transición — devuelve el user
`is_default` si no hay sesión.
"""
from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import Cookie, Depends, Header, HTTPException, Request, WebSocket, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import User
from bovapp.services.security import (
    COOKIE_ACCESS,
    COOKIE_CSRF,
    HEADER_CSRF,
    TokenError,
    get_user_id_from_token,
    verify_csrf,
)


def _extract_bearer_token(authorization: str | None) -> str | None:
    """Saca el JWT de un header `Authorization: Bearer <jwt>`. None si no aplica."""
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None

# UUID hardcodeado del user "Ramiro" (Fase 5.6). Sigue como fallback durante la
# transición — se elimina cuando todos los endpoints usen Depends(get_current_user).
DEFAULT_USER_ID = UUID("00000000-0000-4000-8000-000000000001")


# ─────────── Dependencies FastAPI ───────────


async def get_current_user_optional(
    bov_access: Annotated[str | None, Cookie()] = None,
    authorization: Annotated[str | None, Header()] = None,
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """Devuelve el User actual o None si no hay token válido. NO levanta excepción.

    Acepta token por dos vías (en este orden):
      1. Header `Authorization: Bearer <jwt>` (mobile)
      2. Cookie `bov_access` (web)
    """
    token = _extract_bearer_token(authorization) or bov_access
    if not token:
        return None
    try:
        user_id = get_user_id_from_token(token, expected_kind="access")
    except TokenError:
        return None
    user = await db.get(User, user_id)
    return user


async def get_current_user(
    user: Annotated[User | None, Depends(get_current_user_optional)],
) -> User:
    """Igual que get_current_user_optional pero levanta 401 si no hay sesión válida."""
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Sesión inválida o expirada",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


async def require_superadmin(
    user: Annotated[User, Depends(get_current_user)],
) -> User:
    """Dependency para endpoints que solo el superadmin puede llamar."""
    if not user.is_superadmin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Requiere permisos de superadmin")
    return user


async def require_csrf(
    request: Request,
    bov_csrf: Annotated[str | None, Cookie()] = None,
    x_csrf_token: Annotated[str | None, Header()] = None,
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """Dependency que valida double-submit CSRF para clientes que usan cookies.

    Reglas:
      - GET/HEAD/OPTIONS: pasa transparente (idempotente, sin riesgo CSRF).
      - Si la request viene autenticada por `Authorization: Bearer` (cliente
        mobile), saltea el check: los tokens en headers son inherentemente
        CSRF-safe (un atacante cross-origin no puede setear headers custom).
      - Resto (cliente web con cookies): exige el match cookie↔header.
    """
    method = request.method.upper()
    if method in {"GET", "HEAD", "OPTIONS"}:
        return
    if _extract_bearer_token(authorization) is not None:
        return  # Cliente mobile autenticado por Bearer — no aplica CSRF.
    if not verify_csrf(bov_csrf, x_csrf_token):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"CSRF token inválido o faltante (cookie {COOKIE_CSRF} y header {HEADER_CSRF} deben matchear)",
        )


# ─────────── Helper especial para WebSockets ───────────
# Los WebSockets en FastAPI no soportan Depends() de Cookie/Header igual que
# los endpoints HTTP. Hay que leer las cookies del scope manualmente.


async def get_user_from_ws(ws: WebSocket, db: AsyncSession) -> User | None:
    """Extrae el access token del WS handshake y devuelve el User. None si falla.

    Soporta 3 vías (en este orden de preferencia):
      1. Header `Authorization: Bearer <jwt>` — clientes nativos que pueden
         setear headers en el upgrade HTTP (algunas libs Android sí pueden).
      2. Query param `?token=<jwt>` — fallback universal para clientes que
         NO pueden setear headers en WebSocket (browser nativo + algunos
         clientes OkHttp). El cliente arma la URL `wss://.../api/chat/ws?token=...`.
      3. Cookie `bov_access` — clientes web (browser manda la cookie sola
         en el handshake).
    """
    # 1) Authorization header (raro en browsers, posible en clientes nativos)
    auth_header = ws.headers.get("authorization")
    token = _extract_bearer_token(auth_header)
    # 2) Query param ?token= (universal — cualquier cliente puede armar la URL)
    if not token:
        token = ws.query_params.get("token")
    # 3) Cookie (web)
    if not token:
        token = ws.cookies.get(COOKIE_ACCESS)
    if not token:
        return None
    try:
        user_id = get_user_id_from_token(token, expected_kind="access")
    except TokenError:
        return None
    return await db.get(User, user_id)


# ─────────── Compatibilidad con código viejo (Fase 5.6) ───────────


async def get_current_user_id(db: AsyncSession) -> UUID:
    """Devuelve el UUID del user actual.

    HOY (transición Fase 7.1 → 7.2): si no hay sesión en este contexto (porque
    todavía no refactorizamos el endpoint), devolvemos el user `is_default` como
    fallback. Cuando todos los endpoints usen `Depends(get_current_user)` esta
    función queda obsoleta y la sacamos.
    """
    result = await db.execute(
        select(User.id).where(User.is_default.is_(True)).limit(1)
    )
    user_id = result.scalar_one_or_none()
    return user_id if user_id is not None else DEFAULT_USER_ID
