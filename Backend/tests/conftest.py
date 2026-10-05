"""Configuración común de TODAS las pruebas del backend.

Se ejecuta antes de importar cualquier módulo de `bovapp`, así que fija el
entorno de prueba por variables de entorno (que en pydantic-settings pesan
más que el archivo `.env`):

- Claves de API ficticias: ninguna prueba puede usar las claves reales del
  `.env` del desarrollador ni generar costos en OpenAI, DeepSeek o ElevenLabs.
- Almacenamiento en disco local, en una carpeta temporal (nunca Cloudflare R2).
- Secreto JWT propio de pruebas y cookies sin `Secure` ni dominio, para que el
  cliente HTTP de pruebas (http://test) las reenvíe.
- Sin usuario administrador inicial.

Además, la fixture `sin_red` bloquea cualquier conexión de red que no sea a la
propia máquina: si algún código intentara llamar a un servicio externo, la
prueba falla en vez de salir a internet.
"""
from __future__ import annotations

import os
import socket
import tempfile

_STORAGE_TMP = tempfile.mkdtemp(prefix="bovapp-tests-")

_ENTORNO_DE_PRUEBA = {
    "APP_ENV": "test",
    "OPENAI_API_KEY": "sk-prueba-sin-red",
    "DEEPSEEK_API_KEY": "sk-prueba-sin-red",
    "ELEVENLABS_API_KEY": "prueba-sin-red",
    "AUTH_JWT_SECRET": "secreto-solo-para-pruebas-0123456789abcdef",
    "AUTH_COOKIE_SECURE": "false",
    "AUTH_COOKIE_DOMAIN": "",
    "BOOTSTRAP_ADMIN_EMAIL": "",
    "BOOTSTRAP_ADMIN_PASSWORD": "",
    "STORAGE_BACKEND": "local",
    "STORAGE_LOCAL_BASE": _STORAGE_TMP,
    "R2_ACCOUNT_ID": "",
    "R2_ACCESS_KEY_ID": "",
    "R2_SECRET_ACCESS_KEY": "",
    "R2_BUCKET": "",
    "R2_ENDPOINT_URL": "",
    "POSTGRES_HOST": "127.0.0.1",
    "POSTGRES_PASSWORD": "prueba",
}
os.environ.update(_ENTORNO_DE_PRUEBA)

import pytest  # noqa: E402

_LOOPBACK = {"127.0.0.1", "::1", "localhost"}
_connect_original = socket.socket.connect
_connect_ex_original = socket.socket.connect_ex


def _es_local(address) -> bool:
    if isinstance(address, tuple) and address:
        return str(address[0]) in _LOOPBACK
    # Sockets de Unix u otras familias: no salen a internet.
    return not isinstance(address, tuple)


def _connect_bloqueado(self, address):
    if not _es_local(address):
        raise RuntimeError(f"Red deshabilitada en las pruebas (intento de conexión a {address!r})")
    return _connect_original(self, address)


def _connect_ex_bloqueado(self, address):
    if not _es_local(address):
        raise RuntimeError(f"Red deshabilitada en las pruebas (intento de conexión a {address!r})")
    return _connect_ex_original(self, address)


@pytest.fixture(autouse=True, scope="session")
def sin_red():
    """Bloquea conexiones a hosts que no sean la propia máquina."""
    socket.socket.connect = _connect_bloqueado
    socket.socket.connect_ex = _connect_ex_bloqueado
    yield
    socket.socket.connect = _connect_original
    socket.socket.connect_ex = _connect_ex_original


@pytest.fixture(scope="session")
def carpeta_almacenamiento() -> str:
    """Carpeta temporal que usa el almacenamiento local durante las pruebas."""
    return _STORAGE_TMP
