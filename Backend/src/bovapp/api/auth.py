"""Endpoints de autenticación: login, logout, refresh, me, register.

Estrategia:
- Login devuelve cookies httpOnly (access + refresh) + cookie no-httpOnly del CSRF.
- El frontend no maneja el JWT directamente — solo lee el CSRF cookie con JS y lo
  manda en `X-CSRF-Token` para mutations.
- Register está protegido: solo superadmin puede crear users.
- El primer admin se crea automáticamente en startup (lifespan) si las env vars
  BOOTSTRAP_ADMIN_* están definidas y no hay ningún superadmin en BD.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from pydantic import BaseModel, EmailStr, Field, constr
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bovapp.db import get_db
from bovapp.models import BusinessProfile, User
from bovapp.services.auth import get_current_user, require_csrf, require_superadmin
from bovapp.services.security import (
    COOKIE_ACCESS,
    COOKIE_CSRF,
    COOKIE_REFRESH,
    TokenError,
    cookie_kwargs_access,
    cookie_kwargs_csrf,
    cookie_kwargs_refresh,
    create_access_token,
    create_refresh_token,
    get_user_id_from_token,
    hash_password,
    new_csrf_token,
    verify_password,
)

logger = logging.getLogger(__name__)

router = APIRouter()


# ─────────── Schemas ───────────


class LoginRequest(BaseModel):
    email: EmailStr
    password: constr(min_length=1, max_length=200)  # type: ignore[valid-type]
    remember_me: bool = False


class RegisterRequest(BaseModel):
    email: EmailStr
    password: constr(min_length=8, max_length=200)  # type: ignore[valid-type]
    display_name: constr(min_length=1, max_length=120)  # type: ignore[valid-type]
    is_superadmin: bool = False


class UserPublic(BaseModel):
    """Datos del user que devolvemos al cliente. Nunca incluimos password_hash."""

    id: str
    email: str | None
    display_name: str
    is_superadmin: bool
    last_login_at: datetime | None = None

    @classmethod
    def from_model(cls, u: User) -> "UserPublic":
        return cls(
            id=str(u.id),
            email=u.email,
            display_name=u.display_name,
            is_superadmin=u.is_superadmin,
            last_login_at=u.last_login_at,
        )


class LoginResponse(BaseModel):
    user: UserPublic
    # Devolvemos también el CSRF en el body por conveniencia del frontend (puede
    # leerlo de la cookie también, pero esto le ahorra un `document.cookie` parse).
    csrf_token: str


# ─────────── Schemas mobile (Fase 17: app Android) ───────────


class MobileLoginRequest(BaseModel):
    """Mismo contrato que LoginRequest pero el cliente sabe que no recibirá cookies."""

    email: EmailStr
    password: constr(min_length=1, max_length=200)  # type: ignore[valid-type]
    remember_me: bool = False


class MobileRefreshRequest(BaseModel):
    """Refresh para mobile: el cliente envía el refresh_token en el body."""

    refresh_token: constr(min_length=1)  # type: ignore[valid-type]


class MobileTokenResponse(BaseModel):
    """Respuesta de login/refresh mobile. JWTs en body — el cliente los persiste
    en almacenamiento cifrado (EncryptedSharedPreferences/DataStore).

    Sin CSRF: los tokens viajan en `Authorization: Bearer` en cada request,
    que es inherentemente CSRF-safe.
    """

    access_token: str
    refresh_token: str
    # ISO 8601 para que el cliente sepa cuándo refrescar proactivamente.
    access_expires_at: datetime
    refresh_expires_at: datetime
    user: UserPublic


# ─────────── Endpoints ───────────


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Verifica email+password, setea cookies de sesión, devuelve el user actual."""
    user = (
        await db.execute(select(User).where(User.email == payload.email))
    ).scalar_one_or_none()
    if user is None or not user.password_hash:
        # Mensaje genérico para no revelar si el email existe (defensa contra enumeración)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenciales inválidas")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenciales inválidas")

    # Update last_login
    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)

    # Generar tokens y CSRF
    access_token, access_exp = create_access_token(user.id, is_superadmin=user.is_superadmin)
    refresh_token, refresh_exp = create_refresh_token(user.id, remember_me=payload.remember_me)
    csrf_token = new_csrf_token()

    # Setear cookies
    response.set_cookie(COOKIE_ACCESS, access_token, **cookie_kwargs_access(access_exp))
    response.set_cookie(COOKIE_REFRESH, refresh_token, **cookie_kwargs_refresh(refresh_exp))
    # CSRF cookie vive lo mismo que el refresh (para que dure toda la sesión)
    response.set_cookie(COOKIE_CSRF, csrf_token, **cookie_kwargs_csrf(refresh_exp))

    return LoginResponse(user=UserPublic.from_model(user), csrf_token=csrf_token)


@router.post("/refresh", response_model=LoginResponse)
async def refresh(
    response: Response,
    bov_refresh: Annotated[str | None, Cookie()] = None,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Renueva el access token usando el refresh cookie. No requiere CSRF porque
    no es una mutation peligrosa: solo regenera tokens para el mismo user.
    """
    if not bov_refresh:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Refresh token faltante")
    try:
        user_id = get_user_id_from_token(bov_refresh, expected_kind="refresh")
    except TokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc

    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no existe")

    access_token, access_exp = create_access_token(user.id, is_superadmin=user.is_superadmin)
    # Refresh rotation: generar nuevo refresh para extender la sesión, preservando
    # el flag `remember_me` que estaba en el token original.
    import jwt as _jwt  # local para no contaminar el módulo

    from bovapp.config import get_settings

    settings = get_settings()
    decoded = _jwt.decode(
        bov_refresh, settings.auth_jwt_secret, algorithms=[settings.auth_jwt_algorithm]
    )
    remember_me = bool(decoded.get("remember_me", False))
    refresh_token, refresh_exp = create_refresh_token(user.id, remember_me=remember_me)
    csrf_token = new_csrf_token()

    response.set_cookie(COOKIE_ACCESS, access_token, **cookie_kwargs_access(access_exp))
    response.set_cookie(COOKIE_REFRESH, refresh_token, **cookie_kwargs_refresh(refresh_exp))
    response.set_cookie(COOKIE_CSRF, csrf_token, **cookie_kwargs_csrf(refresh_exp))

    return LoginResponse(user=UserPublic.from_model(user), csrf_token=csrf_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(response: Response) -> None:
    """Borra las 3 cookies de sesión. No requiere auth — un logout siempre vale.

    IMPORTANTE: `delete_cookie` debe usar los MISMOS atributos `path/samesite/secure`
    que `set_cookie` usó al loguear, sino el browser no las matchea como "la misma
    cookie" y no las borra. Y NO devolvemos un `Response(...)` nuevo porque eso
    descartaría los headers Set-Cookie del `response` inyectado.
    """
    from bovapp.config import get_settings

    settings = get_settings()
    for cookie_name in (COOKIE_ACCESS, COOKIE_REFRESH, COOKIE_CSRF):
        response.delete_cookie(
            cookie_name,
            path="/",
            samesite=settings.auth_cookie_samesite,  # type: ignore[arg-type]
            secure=settings.auth_cookie_secure,
        )
    # Retornamos None → FastAPI usa el `response` inyectado (con los delete_cookie)
    # y responde 204 No Content por el `status_code` del decorador.
    return None


@router.get("/me", response_model=UserPublic)
async def me(user: Annotated[User, Depends(get_current_user)]) -> UserPublic:
    """Devuelve el user de la sesión actual. Útil al cargar el frontend para saber
    si ya hay sesión válida."""
    return UserPublic.from_model(user)


@router.post(
    "/register",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf), Depends(require_superadmin)],
)
async def register(
    payload: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> UserPublic:
    """Crea un nuevo usuario. Solo accesible para superadmins (restricción CSRF aplica).

    El usuario nuevo arranca con un BusinessProfile vacío automáticamente.
    """
    existing = (
        await db.execute(select(User).where(User.email == payload.email))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya existe un usuario con ese email")

    new_user = User(
        email=payload.email,
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
        is_superadmin=payload.is_superadmin,
    )
    db.add(new_user)
    try:
        await db.flush()
        # Crear BusinessProfile vacío para el nuevo user
        db.add(BusinessProfile(user_id=new_user.id))
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, f"Error creando user: {exc}") from exc

    await db.refresh(new_user)
    logger.info(
        "Nuevo user creado: id=%s email=%s is_superadmin=%s",
        new_user.id, new_user.email, new_user.is_superadmin,
    )
    return UserPublic.from_model(new_user)


# ───────────────────────── Mobile endpoints (Fase 17) ─────────────────────────
#
# Diferencias clave con los endpoints web:
#   - NO seteamos cookies httpOnly. Los tokens se devuelven en el body, y el
#     cliente nativo los guarda en almacenamiento cifrado (EncryptedShared-
#     Preferences en Android, Keychain en iOS).
#   - NO emitimos cookie CSRF. Las mutations futuras se autenticarán solo con
#     `Authorization: Bearer <jwt>` — los tokens en header son inherentemente
#     CSRF-safe.
#   - Mismo motor de tokens que la web (`create_access_token`, `create_refresh_token`)
#     para no duplicar lógica.


@router.post("/login-mobile", response_model=MobileTokenResponse)
async def login_mobile(
    payload: MobileLoginRequest,
    db: AsyncSession = Depends(get_db),
) -> MobileTokenResponse:
    """Login para clientes nativos (Android/iOS). Devuelve los JWTs en el body."""
    user = (
        await db.execute(select(User).where(User.email == payload.email))
    ).scalar_one_or_none()
    if user is None or not user.password_hash:
        # Mensaje genérico para no revelar si el email existe.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenciales inválidas")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenciales inválidas")

    user.last_login_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(user)

    access_token, access_exp = create_access_token(user.id, is_superadmin=user.is_superadmin)
    refresh_token, refresh_exp = create_refresh_token(user.id, remember_me=payload.remember_me)

    return MobileTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        access_expires_at=access_exp,
        refresh_expires_at=refresh_exp,
        user=UserPublic.from_model(user),
    )


@router.post("/refresh-mobile", response_model=MobileTokenResponse)
async def refresh_mobile(
    payload: MobileRefreshRequest,
    db: AsyncSession = Depends(get_db),
) -> MobileTokenResponse:
    """Rota access + refresh tokens para clientes nativos. El cliente envía el
    refresh_token actual en el body y recibe un par nuevo de tokens."""
    try:
        user_id = get_user_id_from_token(payload.refresh_token, expected_kind="refresh")
    except TokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from exc

    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User no existe")

    # Preservar el flag `remember_me` del refresh original para no acortar la sesión.
    import jwt as _jwt  # local para no contaminar el módulo

    from bovapp.config import get_settings

    settings = get_settings()
    decoded = _jwt.decode(
        payload.refresh_token,
        settings.auth_jwt_secret,
        algorithms=[settings.auth_jwt_algorithm],
    )
    remember_me = bool(decoded.get("remember_me", False))

    access_token, access_exp = create_access_token(user.id, is_superadmin=user.is_superadmin)
    refresh_token, refresh_exp = create_refresh_token(user.id, remember_me=remember_me)

    return MobileTokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        access_expires_at=access_exp,
        refresh_expires_at=refresh_exp,
        user=UserPublic.from_model(user),
    )
