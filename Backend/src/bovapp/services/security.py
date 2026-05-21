"""Helpers de seguridad: hash de passwords (bcrypt), JWT, CSRF tokens.

Diseñado para usar con cookies httpOnly:
- ACCESS TOKEN (JWT): vive en cookie `bov_access`, expira en `auth_access_token_minutes` (8h).
- REFRESH TOKEN (JWT): vive en cookie `bov_refresh`, expira en 7 o 30 días según
  el flag `remember_me` del login.
- CSRF TOKEN: cadena aleatoria. Está en una cookie NO-httpOnly (`bov_csrf`) que el
  frontend lee con JS, y al hacer mutations (POST/PUT/DELETE) lo manda en el header
  `X-CSRF-Token`. El backend valida que el header matchee la cookie (double-submit).

Naming de cookies con prefijo `bov_` para que no choquen con otros sitios en localhost.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from uuid import UUID

import jwt
from passlib.context import CryptContext

from bovapp.config import get_settings

# ─────────── Password hashing ───────────

# `bcrypt__rounds=12` = compromiso bueno entre seguridad y latencia (~250ms por hash
# en hardware moderno). Se puede subir a 14 cuando el hardware mejore.
_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)


def _truncate_to_bcrypt_limit(plain: str) -> bytes:
    """bcrypt tiene un límite hard de 72 BYTES por password. Si pasás más, las
    versiones nuevas tiran ValueError (las viejas truncaban silenciosamente,
    lo que era peor porque "password123456..." y "password123456...XYZ" eran iguales).

    Truncamos a 72 bytes acá explícitamente, así soportamos cualquier password.
    """
    return plain.encode("utf-8")[:72]


def hash_password(plain: str) -> str:
    """Hash bcrypt de un password en texto plano. Devuelve string serializable."""
    return _pwd_context.hash(_truncate_to_bcrypt_limit(plain))


def verify_password(plain: str, hashed: str) -> bool:
    """Verifica un password contra su hash bcrypt. False si no matchea o si el hash
    está corrupto/vacío (no levanta excepción)."""
    if not hashed:
        return False
    try:
        return _pwd_context.verify(_truncate_to_bcrypt_limit(plain), hashed)
    except Exception:  # noqa: BLE001
        return False


# ─────────── JWT (access + refresh) ───────────

TokenKind = Literal["access", "refresh"]

# Nombres de cookies y header CSRF (centralizados para evitar typos)
COOKIE_ACCESS = "bov_access"
COOKIE_REFRESH = "bov_refresh"
COOKIE_CSRF = "bov_csrf"
HEADER_CSRF = "X-CSRF-Token"


class TokenError(Exception):
    """JWT inválido, expirado, o no es del tipo esperado."""


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(user_id: UUID, *, is_superadmin: bool = False) -> tuple[str, datetime]:
    """Genera un access token JWT firmado. Devuelve (token, expiry_dt)."""
    settings = get_settings()
    expire = _now_utc() + timedelta(minutes=settings.auth_access_token_minutes)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "kind": "access",
        "is_superadmin": is_superadmin,
        "iat": _now_utc(),
        "exp": expire,
    }
    token = jwt.encode(payload, settings.auth_jwt_secret, algorithm=settings.auth_jwt_algorithm)
    return token, expire


def create_refresh_token(user_id: UUID, *, remember_me: bool = False) -> tuple[str, datetime]:
    """Genera un refresh token JWT. Si `remember_me`, dura 30 días; sino 7."""
    settings = get_settings()
    days = (
        settings.auth_refresh_token_days_long
        if remember_me
        else settings.auth_refresh_token_days_short
    )
    expire = _now_utc() + timedelta(days=days)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "kind": "refresh",
        "remember_me": remember_me,
        "iat": _now_utc(),
        "exp": expire,
    }
    token = jwt.encode(payload, settings.auth_jwt_secret, algorithm=settings.auth_jwt_algorithm)
    return token, expire


def decode_token(token: str, expected_kind: TokenKind) -> dict[str, Any]:
    """Decodifica y valida un JWT. Levanta TokenError si no es válido o no matchea el tipo."""
    settings = get_settings()
    try:
        payload: dict[str, Any] = jwt.decode(
            token, settings.auth_jwt_secret, algorithms=[settings.auth_jwt_algorithm]
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("Token expirado") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError(f"Token inválido: {exc}") from exc

    kind = payload.get("kind")
    if kind != expected_kind:
        raise TokenError(f"Token tipo inválido: esperaba '{expected_kind}', llegó '{kind}'")

    sub = payload.get("sub")
    if not isinstance(sub, str):
        raise TokenError("Token sin 'sub' válido")
    return payload


def get_user_id_from_token(token: str, *, expected_kind: TokenKind = "access") -> UUID:
    """Extrae y devuelve el `user_id` (UUID) del token. Levanta TokenError si falla."""
    payload = decode_token(token, expected_kind)
    try:
        return UUID(payload["sub"])
    except (ValueError, KeyError) as exc:
        raise TokenError(f"sub no es UUID válido: {payload.get('sub')!r}") from exc


# ─────────── CSRF (double-submit cookie) ───────────


def new_csrf_token() -> str:
    """Genera un CSRF token aleatorio (32 bytes hex = 64 chars)."""
    return secrets.token_urlsafe(32)


def verify_csrf(cookie_value: str | None, header_value: str | None) -> bool:
    """Compara el CSRF de la cookie vs el header. Usa comparación constant-time.

    Ambos deben existir y ser iguales. Si cualquiera falta, falla.
    """
    if not cookie_value or not header_value:
        return False
    if len(cookie_value) != len(header_value):
        return False
    return secrets.compare_digest(cookie_value, header_value)


# ─────────── Helpers para setear cookies httpOnly desde endpoints ───────────


def cookie_kwargs_access(expire: datetime) -> dict[str, Any]:
    """kwargs para Response.set_cookie(...) del access token."""
    settings = get_settings()
    return _cookie_kwargs(expire, httponly=True, secure=settings.auth_cookie_secure)


def cookie_kwargs_refresh(expire: datetime) -> dict[str, Any]:
    """kwargs para Response.set_cookie(...) del refresh token. Mismo que access,
    cambia solo el name al setearla."""
    settings = get_settings()
    return _cookie_kwargs(expire, httponly=True, secure=settings.auth_cookie_secure)


def cookie_kwargs_csrf(expire: datetime) -> dict[str, Any]:
    """CSRF cookie NO es httpOnly (el frontend la lee con JS para mandarla en header)."""
    settings = get_settings()
    return _cookie_kwargs(expire, httponly=False, secure=settings.auth_cookie_secure)


def _cookie_kwargs(expire: datetime, *, httponly: bool, secure: bool) -> dict[str, Any]:
    settings = get_settings()
    max_age = max(0, int((expire - _now_utc()).total_seconds()))
    kwargs: dict[str, Any] = {
        "max_age": max_age,
        "expires": int(expire.timestamp()),
        "path": "/",
        "httponly": httponly,
        "secure": secure,
        "samesite": settings.auth_cookie_samesite,
    }
    if settings.auth_cookie_domain:
        kwargs["domain"] = settings.auth_cookie_domain
    return kwargs
