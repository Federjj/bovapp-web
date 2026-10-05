"""Infraestructura de las pruebas de integración de la API.

Levanta la aplicación FastAPI real (`bovapp.main.app`) contra una base SQLite
en memoria, sin PostgreSQL ni servicios externos:

- Motor `sqlite+aiosqlite` en memoria con `StaticPool` (todas las sesiones
  comparten la misma conexión, así que ven los mismos datos) y claves
  foráneas activadas (`PRAGMA foreign_keys=ON`) para que los `ON DELETE
  CASCADE / SET NULL` se comporten como en PostgreSQL.
- Los tipos propios de PostgreSQL que SQLite no conoce se compilan a su
  equivalente genérico (JSONB -> JSON). El UUID de PostgreSQL ya se adapta
  solo (CHAR(32)).
- Cada prueba recibe un motor nuevo con `create_all`: las tablas empiezan
  vacías siempre.
- Se reemplaza la dependencia `bovapp.db.get_db` por sesiones de ese motor.
- El cliente HTTP es `httpx.AsyncClient` con `ASGITransport`, que NO ejecuta
  el lifespan de la app: no arrancan los schedulers ni se crea el admin
  inicial.
- Los usuarios se crean con una contraseña hasheada con bcrypt real y la
  sesión se abre con el login real (`POST /api/auth/login`): cookies
  `bov_access`, `bov_refresh`, `bov_csrf` y el token CSRF que la web manda en
  la cabecera `X-CSRF-Token` en cada mutación.

Modo PostgreSQL (opcional): con la variable `BOVAPP_TEST_DATABASE_URL`
apuntando a una base de pruebas ya migrada, la misma suite corre contra
PostgreSQL real en vez de SQLite (ver `URL_POSTGRES_PRUEBAS`).

Para que la suite sea rápida, el hash de las contraseñas de prueba usa bcrypt
con 4 rondas (formato bcrypt estándar). `verify_password` de producción lo
verifica igual que uno de 12 rondas, porque las rondas van dentro del hash.
Una prueba de autenticación usa `hash_password` de producción para cubrir
también ese camino.
"""
from __future__ import annotations

import os
import warnings
from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import UUID

import httpx
import pytest
from ayudas_api_integracion import CONTRASENA_PRUEBA, SesionWeb
from passlib.context import CryptContext
from sqlalchemy import event, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.pool import NullPool, StaticPool

from bovapp.db import get_db
from bovapp.main import app as aplicacion
from bovapp.models import Base, BusinessProfile, User
from bovapp.services.security import COOKIE_CSRF

# SQLite guarda los Numeric como punto flotante y SQLAlchemy avisa en cada
# consulta. Con escala 2 (montos en soles) la conversión es exacta para los
# valores de estas pruebas, así que se silencia ese aviso concreto.
warnings.filterwarnings(
    "ignore",
    message=r".*does \*not\* support Decimal objects natively.*",
)


@compiles(JSONB, "sqlite")
def _jsonb_en_sqlite(type_, compiler, **kw):  # noqa: ANN001, ARG001
    """SQLite no tiene JSONB: la columna se crea como JSON."""
    return "JSON"


_CONTEXTO_BCRYPT_RAPIDO = CryptContext(schemes=["bcrypt"], bcrypt__rounds=4)
_HASH_CACHE: dict[str, str] = {}


def hash_rapido(plano: str) -> str:
    """Hash bcrypt real (4 rondas) para crear usuarios de prueba sin demora."""
    if plano not in _HASH_CACHE:
        _HASH_CACHE[plano] = _CONTEXTO_BCRYPT_RAPIDO.hash(plano.encode("utf-8")[:72])
    return _HASH_CACHE[plano]


def _activar_claves_foraneas(dbapi_connection, _record) -> None:  # noqa: ANN001
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


# ───────────────────────────── Base de datos ─────────────────────────────


#: Opcional: URL de una base PostgreSQL YA MIGRADA (`alembic upgrade head`) y
#: dedicada a pruebas, p. ej. postgresql+asyncpg://usuario:clave@localhost:5434/bovapp_pruebas.
#: Con ella la suite corre contra PostgreSQL real (el esquema de las migraciones,
#: no el de los modelos) y se vacían TODAS sus tablas antes de cada prueba:
#: nunca la apuntes a una base con datos que importen.
URL_POSTGRES_PRUEBAS = os.environ.get("BOVAPP_TEST_DATABASE_URL", "").strip()


async def _vaciar_tablas_postgres(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        tablas = (
            await conn.execute(
                text(
                    "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
                    "AND tablename <> 'alembic_version'"
                )
            )
        ).scalars().all()
        if tablas:
            lista = ", ".join(f'"{t}"' for t in tablas)
            await conn.execute(text(f"TRUNCATE {lista} RESTART IDENTITY CASCADE"))


@pytest.fixture
async def motor() -> AsyncIterator[AsyncEngine]:
    """Motor nuevo en cada prueba, con las tablas vacías.

    Por defecto, SQLite en memoria. Con `BOVAPP_TEST_DATABASE_URL`, PostgreSQL.
    """
    if URL_POSTGRES_PRUEBAS:
        engine = create_async_engine(URL_POSTGRES_PRUEBAS, poolclass=NullPool)
        await _vaciar_tablas_postgres(engine)
        try:
            yield engine
        finally:
            await engine.dispose()
        return

    engine = create_async_engine(
        "sqlite+aiosqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    event.listen(engine.sync_engine, "connect", _activar_claves_foraneas)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
def fabrica_sesiones(motor: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Igual que `SessionLocal` de producción (sin expirar al hacer commit)."""
    return async_sessionmaker(motor, expire_on_commit=False, class_=AsyncSession)


@pytest.fixture
async def db(fabrica_sesiones: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    """Sesión directa sobre la misma base que usa la app (para sembrar o leer datos)."""
    async with fabrica_sesiones() as sesion:
        yield sesion


@pytest.fixture
async def app(fabrica_sesiones: async_sessionmaker[AsyncSession]):  # noqa: ANN201
    """La app real con `get_db` apuntando a la base SQLite de la prueba."""

    async def _get_db_de_prueba() -> AsyncIterator[AsyncSession]:
        async with fabrica_sesiones() as sesion:
            yield sesion

    aplicacion.dependency_overrides[get_db] = _get_db_de_prueba
    try:
        yield aplicacion
    finally:
        aplicacion.dependency_overrides.pop(get_db, None)


@pytest.fixture
async def nuevo_cliente(app) -> AsyncIterator[Callable[..., httpx.AsyncClient]]:  # noqa: ANN001
    """Fábrica de clientes HTTP sin sesión, cada uno con su propio cookie jar.

    `ASGITransport` solo atiende peticiones HTTP: el lifespan no se ejecuta.
    Por defecto una excepción no controlada de la app se propaga a la prueba
    (traza útil); con `errores_como_500=True` el cliente recibe la respuesta
    500, como la vería un cliente real.
    """
    creados: list[httpx.AsyncClient] = []

    def _crear(*, errores_como_500: bool = False) -> httpx.AsyncClient:
        cliente = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=not errores_como_500),
            base_url="http://test",
        )
        creados.append(cliente)
        return cliente

    try:
        yield _crear
    finally:
        for cliente in creados:
            await cliente.aclose()


@pytest.fixture
def sesion_tolerante(nuevo_cliente) -> Callable[[SesionWeb], SesionWeb]:  # noqa: ANN001
    """Copia una sesión web en un cliente que recibe los 500 como respuesta."""

    def _copiar(sesion: SesionWeb) -> SesionWeb:
        cliente = nuevo_cliente(errores_como_500=True)
        cliente.cookies = httpx.Cookies(sesion.cliente.cookies)
        return SesionWeb(
            cliente=cliente, usuario_id=sesion.usuario_id, email=sesion.email, csrf=sesion.csrf
        )

    return _copiar


@pytest.fixture
def cliente_anonimo(nuevo_cliente) -> httpx.AsyncClient:  # noqa: ANN001
    """Cliente sin sesión iniciada."""
    return nuevo_cliente()


# ───────────────────────────── Usuarios y sesiones ─────────────────────────────


@pytest.fixture
def crear_usuario(
    fabrica_sesiones: async_sessionmaker[AsyncSession],
) -> Callable[..., Awaitable[User]]:
    """Crea un usuario con contraseña hasheada con bcrypt y su perfil de negocio."""

    async def _crear(
        email: str,
        *,
        contrasena: str | None = CONTRASENA_PRUEBA,
        nombre: str | None = None,
        superadmin: bool = False,
        password_hash: str | None = None,
    ) -> User:
        async with fabrica_sesiones() as sesion:
            if password_hash is None and contrasena is not None:
                password_hash = hash_rapido(contrasena)
            usuario = User(
                email=email,
                display_name=nombre or email.split("@")[0],
                password_hash=password_hash,
                is_superadmin=superadmin,
            )
            sesion.add(usuario)
            await sesion.flush()
            sesion.add(BusinessProfile(user_id=usuario.id))
            await sesion.commit()
            return usuario

    return _crear


@pytest.fixture
def iniciar_sesion(nuevo_cliente) -> Callable[..., Awaitable[SesionWeb]]:  # noqa: ANN001
    """Hace el login web real y devuelve la sesión lista para usar."""

    async def _login(
        email: str, contrasena: str = CONTRASENA_PRUEBA, *, remember_me: bool = False
    ) -> SesionWeb:
        cliente = nuevo_cliente()
        resp = await cliente.post(
            "/api/auth/login",
            json={"email": email, "password": contrasena, "remember_me": remember_me},
        )
        assert resp.status_code == 200, resp.text
        cuerpo = resp.json()
        csrf = cuerpo["csrf_token"]
        # El token del cuerpo y la cookie legible deben coincidir (doble envío).
        assert cliente.cookies.get(COOKIE_CSRF) == csrf
        return SesionWeb(
            cliente=cliente,
            usuario_id=UUID(cuerpo["user"]["id"]),
            email=email,
            csrf=csrf,
        )

    return _login


@pytest.fixture
async def usuario_a(crear_usuario, iniciar_sesion) -> SesionWeb:  # noqa: ANN001
    """Usuario A con sesión web abierta."""
    await crear_usuario("ana@bovapp.pe", nombre="Ana")
    return await iniciar_sesion("ana@bovapp.pe")


@pytest.fixture
async def usuario_b(crear_usuario, iniciar_sesion) -> SesionWeb:  # noqa: ANN001
    """Usuario B, distinto de A, con su propia sesión web."""
    await crear_usuario("beto@bovapp.pe", nombre="Beto")
    return await iniciar_sesion("beto@bovapp.pe")
