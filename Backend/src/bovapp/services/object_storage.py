"""Object storage abstraction (Fase 16).

Soporta dos backends conmutables por `settings.storage_backend`:

  - **local**: disco local bajo `settings.storage_local_base` (default `/app/data`).
    Ideal para dev — no requiere cuenta de Cloudflare.
  - **r2**: Cloudflare R2 (o cualquier endpoint S3-compatible). Ideal para
    prod — sin egress fees, 10GB free forever.

API:
  - `put_bytes(key, content, content_type=...)`        — guarda bytes
  - `put_file(key, src_path, content_type=...)`        — guarda archivo de disco
  - `get_bytes(key)`                                   — lee bytes completos
  - `stream(key)` (async iterator)                     — para FastAPI StreamingResponse
  - `delete(key)` -> bool                              — borra; True si existía
  - `exists(key)` -> bool                              — chequea
  - `checkout(key)` (async context manager)            — descarga a Path local
    para que binarios externos (LibreOffice, Playwright) puedan leerlo. En
    backend=local devuelve el path real (zero copy); en r2 descarga a /tmp
    y limpia al salir.

Keys: usar prefijos por dominio para organizar el bucket:
  - documents/{user_id}/{document_id}.{ext}
  - invoices/{user_id}/{invoice_id}.{ext}
  - business_assets/{user_id}/{logo|letterhead}.{ext}
  - document_previews/{user_id}/{document_id}.pdf

El caller decide el key completo — esta capa no inventa estructura.
"""
from __future__ import annotations

import asyncio
import contextlib
import logging
import shutil
import tempfile
from pathlib import Path
from typing import AsyncIterator

from bovapp.config import get_settings

logger = logging.getLogger(__name__)


# ───────────────────── Backend interface ─────────────────────


class _StorageBackend:
    """Interfaz que ambos backends implementan. NO usar directamente —
    usar las funciones del módulo (`put_bytes`, `get_bytes`, etc.)."""

    async def put_bytes(self, key: str, content: bytes, *, content_type: str) -> None:
        raise NotImplementedError

    async def put_file(self, key: str, src_path: Path, *, content_type: str) -> None:
        raise NotImplementedError

    async def get_bytes(self, key: str) -> bytes:
        raise NotImplementedError

    async def stream(self, key: str, *, chunk_size: int = 64 * 1024) -> AsyncIterator[bytes]:
        raise NotImplementedError

    async def delete(self, key: str) -> bool:
        raise NotImplementedError

    async def exists(self, key: str) -> bool:
        raise NotImplementedError

    @contextlib.asynccontextmanager
    async def checkout(self, key: str) -> AsyncIterator[Path]:
        """Devuelve un Path local al objeto para que herramientas que solo
        entienden archivos del filesystem (LibreOffice, Playwright) puedan
        usarlo."""
        raise NotImplementedError
        yield  # type: ignore[unreachable]


# ───────────────────── Local disk backend ─────────────────────


class _LocalDiskBackend(_StorageBackend):
    """Backend que guarda todo bajo `settings.storage_local_base`.
    Mantiene la estructura `<base>/<key>` exactamente — el key se usa como
    path relativo al base."""

    def __init__(self, base: Path):
        self.base = base
        self.base.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        # Defensa: no permitir `..` en keys (path traversal).
        if ".." in key.split("/"):
            raise ValueError(f"Key con `..` no permitido: {key!r}")
        return self.base / key

    async def put_bytes(self, key: str, content: bytes, *, content_type: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        # `write_bytes` es síncrono — corremos en threadpool para no bloquear
        # el event loop con escrituras grandes (PDFs, DOCX).
        await asyncio.to_thread(path.write_bytes, content)

    async def put_file(self, key: str, src_path: Path, *, content_type: str) -> None:
        dest = self._path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(shutil.copyfile, str(src_path), str(dest))

    async def get_bytes(self, key: str) -> bytes:
        path = self._path(key)
        if not path.exists():
            raise FileNotFoundError(f"Objeto no encontrado: {key}")
        return await asyncio.to_thread(path.read_bytes)

    async def stream(
        self, key: str, *, chunk_size: int = 64 * 1024
    ) -> AsyncIterator[bytes]:
        path = self._path(key)
        if not path.exists():
            raise FileNotFoundError(f"Objeto no encontrado: {key}")

        async def _gen() -> AsyncIterator[bytes]:
            # Leemos en chunks desde threadpool — perfecto para FastAPI streaming.
            def _read_all() -> list[bytes]:
                out: list[bytes] = []
                with open(path, "rb") as f:
                    while True:
                        chunk = f.read(chunk_size)
                        if not chunk:
                            break
                        out.append(chunk)
                return out

            chunks = await asyncio.to_thread(_read_all)
            for c in chunks:
                yield c

        return _gen()

    async def delete(self, key: str) -> bool:
        path = self._path(key)
        if path.exists():
            await asyncio.to_thread(path.unlink, missing_ok=True)
            return True
        return False

    async def exists(self, key: str) -> bool:
        return self._path(key).exists()

    @contextlib.asynccontextmanager
    async def checkout(self, key: str) -> AsyncIterator[Path]:
        # Zero-copy: el archivo ya vive en disco. Solo devolvemos el path real.
        path = self._path(key)
        if not path.exists():
            raise FileNotFoundError(f"Objeto no encontrado: {key}")
        yield path


# ───────────────────── R2 / S3 backend ─────────────────────


class _R2Backend(_StorageBackend):
    """Backend S3-compatible (probado con Cloudflare R2). Usa aioboto3 para
    no bloquear el event loop."""

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str,
        access_key_id: str,
        secret_access_key: str,
        region: str,
    ):
        self.bucket = bucket
        self.endpoint_url = endpoint_url
        self.access_key_id = access_key_id
        self.secret_access_key = secret_access_key
        self.region = region
        # Lazy import — boto3/aioboto3 se importan solo si se usa este backend.
        import aioboto3  # noqa: F401

    def _session(self):
        import aioboto3

        return aioboto3.Session(
            aws_access_key_id=self.access_key_id,
            aws_secret_access_key=self.secret_access_key,
            region_name=self.region,
        )

    def _client_ctx(self):
        # Contexto S3 async — uso recomendado de aioboto3.
        return self._session().client("s3", endpoint_url=self.endpoint_url)

    async def put_bytes(self, key: str, content: bytes, *, content_type: str) -> None:
        async with self._client_ctx() as s3:
            await s3.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=content,
                ContentType=content_type,
            )

    async def put_file(self, key: str, src_path: Path, *, content_type: str) -> None:
        async with self._client_ctx() as s3:
            # Para archivos podemos hacer streaming upload — usamos upload_fileobj.
            # Abrimos el file dentro de un thread para no bloquear.
            def _open():
                return open(src_path, "rb")

            f = await asyncio.to_thread(_open)
            try:
                await s3.upload_fileobj(
                    f,
                    self.bucket,
                    key,
                    ExtraArgs={"ContentType": content_type},
                )
            finally:
                await asyncio.to_thread(f.close)

    async def get_bytes(self, key: str) -> bytes:
        async with self._client_ctx() as s3:
            try:
                resp = await s3.get_object(Bucket=self.bucket, Key=key)
            except Exception as exc:  # noqa: BLE001
                # Normalizar a FileNotFoundError para que los call sites
                # traten igual local y r2.
                if "NoSuchKey" in str(exc) or "404" in str(exc):
                    raise FileNotFoundError(f"Objeto no encontrado: {key}") from exc
                raise
            body = resp["Body"]
            return await body.read()

    async def stream(
        self, key: str, *, chunk_size: int = 64 * 1024
    ) -> AsyncIterator[bytes]:
        # Tenemos que mantener el contexto S3 abierto mientras streameamos.
        # Patrón: generator async que abre el cliente y lo cierra al final.
        async def _gen() -> AsyncIterator[bytes]:
            async with self._client_ctx() as s3:
                try:
                    resp = await s3.get_object(Bucket=self.bucket, Key=key)
                except Exception as exc:  # noqa: BLE001
                    if "NoSuchKey" in str(exc) or "404" in str(exc):
                        raise FileNotFoundError(
                            f"Objeto no encontrado: {key}"
                        ) from exc
                    raise
                body = resp["Body"]
                while True:
                    chunk = await body.read(chunk_size)
                    if not chunk:
                        break
                    yield chunk

        return _gen()

    async def delete(self, key: str) -> bool:
        # Chequeamos primero existence porque S3 delete es idempotente (no avisa
        # si no existía) y queremos devolver True/False útil.
        existed = await self.exists(key)
        if existed:
            async with self._client_ctx() as s3:
                await s3.delete_object(Bucket=self.bucket, Key=key)
        return existed

    async def exists(self, key: str) -> bool:
        async with self._client_ctx() as s3:
            try:
                await s3.head_object(Bucket=self.bucket, Key=key)
                return True
            except Exception as exc:  # noqa: BLE001
                if "404" in str(exc) or "Not Found" in str(exc):
                    return False
                # Otros errores los propagamos (auth, network, etc.)
                raise

    @contextlib.asynccontextmanager
    async def checkout(self, key: str) -> AsyncIterator[Path]:
        # Descargamos a un tmp file y lo limpiamos al salir. Esto es lo que
        # permite que LibreOffice/Playwright (que solo leen del FS) trabajen
        # contra R2 sin saberlo.
        suffix = Path(key).suffix or ""
        fd, tmp_str = tempfile.mkstemp(prefix="r2_checkout_", suffix=suffix)
        tmp_path = Path(tmp_str)
        try:
            # Cerramos el fd que abrió mkstemp; usamos el path desde async.
            import os

            os.close(fd)
            content = await self.get_bytes(key)
            await asyncio.to_thread(tmp_path.write_bytes, content)
            yield tmp_path
        finally:
            await asyncio.to_thread(tmp_path.unlink, missing_ok=True)


# ───────────────────── Singleton + helpers ─────────────────────


_backend: _StorageBackend | None = None


def _build_backend() -> _StorageBackend:
    s = get_settings()
    if s.storage_backend == "r2":
        if not (s.r2_bucket and s.r2_access_key_id and s.r2_secret_access_key):
            raise RuntimeError(
                "STORAGE_BACKEND=r2 pero falta config R2 (bucket, access_key, secret)."
            )
        endpoint = s.r2_endpoint
        if not endpoint:
            raise RuntimeError(
                "STORAGE_BACKEND=r2 pero falta R2_ENDPOINT_URL ni R2_ACCOUNT_ID."
            )
        logger.info("Object storage: Cloudflare R2 → bucket=%s", s.r2_bucket)
        return _R2Backend(
            bucket=s.r2_bucket,
            endpoint_url=endpoint,
            access_key_id=s.r2_access_key_id,
            secret_access_key=s.r2_secret_access_key,
            region=s.r2_region,
        )
    logger.info("Object storage: disco local → base=%s", s.storage_local_base)
    return _LocalDiskBackend(Path(s.storage_local_base))


def get_backend() -> _StorageBackend:
    """Devuelve el backend singleton. Se inicializa lazy en el primer uso."""
    global _backend
    if _backend is None:
        _backend = _build_backend()
    return _backend


def _reset_for_tests() -> None:
    """Limpia el singleton — útil en tests para forzar re-init con nuevos settings."""
    global _backend
    _backend = None


# Funciones públicas — el resto del código usa estas, no las clases.


async def put_bytes(
    key: str, content: bytes, *, content_type: str = "application/octet-stream"
) -> None:
    await get_backend().put_bytes(key, content, content_type=content_type)


async def put_file(
    key: str, src_path: Path, *, content_type: str = "application/octet-stream"
) -> None:
    await get_backend().put_file(key, src_path, content_type=content_type)


async def get_bytes(key: str) -> bytes:
    return await get_backend().get_bytes(key)


async def stream(
    key: str, *, chunk_size: int = 64 * 1024
) -> AsyncIterator[bytes]:
    """Async iterator para `StreamingResponse` de FastAPI."""
    return await get_backend().stream(key, chunk_size=chunk_size)


async def delete(key: str) -> bool:
    return await get_backend().delete(key)


async def exists(key: str) -> bool:
    return await get_backend().exists(key)


def checkout(key: str):
    """Context manager async que devuelve un Path local al objeto.

    Uso:
        async with checkout("documents/abc/123.pdf") as path:
            # `path` es un Path local — usable por LibreOffice, Playwright, etc.
            subprocess.run(["soffice", str(path), ...])
    """
    return get_backend().checkout(key)
