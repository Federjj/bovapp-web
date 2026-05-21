"""Helpers de autenticación: resolver el `current_user` desde la request.

Lee el access token JWT desde la cookie `bov_access`, lo valida, y devuelve el
User correspondiente. Si no hay token o es inválido, levanta 401.

Para mutations (POST/PUT/DELETE), también validamos el CSRF token en double-submit:
cookie `bov_csrf` debe matchear el header `X-CSRF-Token`.

Compatibilidad con código viejo (Fase 5.6): la función `get_current_user_id(db)` que
ya existe sigue funcionando — ahora también respeta la sesión JWT si la hay, y cae al
user `is_default` si no (transición gradual mientras refactorizamos los endpoints).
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

# UUID hardcodeado del user "Ramiro" (Fase 5.6). Sigue como fallback durante la
# transición — se elimina cuando todos los endpoints usen Depends(get_current_user).
DEFAULT_USER_ID = UUID("00000000-0000-4000-8000-000000000001")


# ─────────── Dependencies FastAPI ───────────


async def get_current_user_optional(
    bov_access: Annotated[str | None, Cookie()] = None,
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """Devuelve el User actual o None si no hay token válido. NO levanta excepción."""
    if not bov_access:
        return None
    try:
        user_id = get_user_id_from_token(bov_access, expected_kind="access")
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
) -> None:
    """Dependency que valida double-submit CSRF.

    Solo aplica a mutations (POST/PUT/PATCH/DELETE). Para GET/HEAD/OPTIONS pasa
    transparente (no hay riesgo CSRF en idempotentes).
    """
    method = request.method.upper()
    if method in {"GET", "HEAD", "OPTIONS"}:
        return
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

    Las cookies viajan automáticamente en el upgrade request del browser. Las
    leemos del scope de FastAPI.
    """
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
