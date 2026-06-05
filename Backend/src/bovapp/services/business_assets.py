"""Storage de business assets (logo + letterhead).

Centraliza las operaciones de read/write/delete sobre los archivos del perfil
del negocio. Antes vivían bajo `/app/data/business_assets/{user_id}/...`;
con Fase 16 viven en el object storage configurado (R2 en prod, disco local
en dev) bajo la key `business_assets/{user_id}/...`.

rel_path en BD: "{user_id}/logo{ext}" o "{user_id}/letterhead{ext}".
Key en object storage: "business_assets/{rel_path}".
"""
from __future__ import annotations

from typing import AsyncIterator

from bovapp.services import object_storage

_KEY_PREFIX = "business_assets"


def assets_key(rel_path: str) -> str:
    """Construye la key completa para el object storage."""
    return f"{_KEY_PREFIX}/{rel_path}"


async def read_business_asset(rel_path: str) -> bytes:
    """Lee los bytes del asset. Lanza FileNotFoundError si no existe."""
    return await object_storage.get_bytes(assets_key(rel_path))


async def stream_business_asset(rel_path: str) -> AsyncIterator[bytes]:
    """Stream para `StreamingResponse` de FastAPI."""
    return await object_storage.stream(assets_key(rel_path))


async def delete_business_asset(rel_path: str) -> bool:
    """Borra el asset. True si existía."""
    return await object_storage.delete(assets_key(rel_path))


async def asset_exists(rel_path: str) -> bool:
    return await object_storage.exists(assets_key(rel_path))


def checkout_business_asset(rel_path: str):
    """Context manager async con Path local — para Playwright/LibreOffice.

    Uso:
        async with checkout_business_asset(bp.letterhead_path) as path:
            # path es un Path local — pasarlo a soffice/Playwright
            ...
    """
    return object_storage.checkout(assets_key(rel_path))
