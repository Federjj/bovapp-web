"""Migración `e8c2f4a6b971`: `business_profiles.cuenta_bancaria` a VARCHAR(120).

Corre las funciones `upgrade()` y `downgrade()` de la migración sobre la base
de la prueba, dentro de una transacción que al final se deshace (la base
queda como estaba):

- con alguna cuenta de más de 40 caracteres, el downgrade se detiene con un
  mensaje claro y no toca los datos (SQLite y PostgreSQL);
- solo con PostgreSQL real (`BOVAPP_TEST_DATABASE_URL`): con cuentas de hasta
  40 caracteres el downgrade deja la columna en VARCHAR(40) y el upgrade la
  vuelve a VARCHAR(120). SQLite no tiene `ALTER COLUMN ... TYPE`.
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import select, text, update

from bovapp.models import BusinessProfile

RUTA_MIGRACION = (
    Path(__file__).resolve().parents[2]
    / "alembic" / "versions" / "e8c2f4a6b971_widen_cuenta_bancaria.py"
)
CON_POSTGRES = bool(os.environ.get("BOVAPP_TEST_DATABASE_URL", "").strip())

# Datos ficticios.
CUENTA_LARGA = "BANCO DE EJEMPLO DEL NORTE DEL PERU 0191-12345678-0-89"  # 54
CUENTA_CORTA = "BANCO EJEMPLO 191-12345678-0-90"  # 31


def _migracion():
    spec = importlib.util.spec_from_file_location("migracion_cuenta_bancaria", RUTA_MIGRACION)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _correr(conexion, funcion) -> None:  # noqa: ANN001
    """Ejecuta `upgrade`/`downgrade` con `op` apuntando a esta conexión."""
    with Operations.context(MigrationContext.configure(conexion)):
        funcion()


def _largo_columna(conexion) -> int | None:  # noqa: ANN001
    return conexion.execute(
        text(
            "SELECT character_maximum_length FROM information_schema.columns "
            "WHERE table_name = 'business_profiles' AND column_name = 'cuenta_bancaria'"
        )
    ).scalar_one()


async def _poner_cuenta(fabrica_sesiones, usuario_id, cuenta: str) -> None:  # noqa: ANN001
    async with fabrica_sesiones() as sesion:
        await sesion.execute(
            update(BusinessProfile)
            .where(BusinessProfile.user_id == usuario_id)
            .values(cuenta_bancaria=cuenta)
        )
        await sesion.commit()


async def test_downgrade_con_cuentas_largas_se_detiene_sin_truncar(
    motor, fabrica_sesiones, crear_usuario
):
    usuario = await crear_usuario("ana@bovapp.pe")
    otro = await crear_usuario("beto@bovapp.pe")
    await _poner_cuenta(fabrica_sesiones, usuario.id, CUENTA_LARGA)
    await _poner_cuenta(fabrica_sesiones, otro.id, CUENTA_CORTA)
    migracion = _migracion()

    async with motor.connect() as conexion:
        with pytest.raises(RuntimeError) as info:
            await conexion.run_sync(_correr, migracion.downgrade)
        await conexion.rollback()

    mensaje = str(info.value)
    assert "No se puede volver business_profiles.cuenta_bancaria a VARCHAR(40)" in mensaje
    assert "1 perfil(es)" in mensaje
    assert "más de 40 caracteres" in mensaje

    async with fabrica_sesiones() as sesion:
        cuentas = set(
            (await sesion.execute(select(BusinessProfile.cuenta_bancaria))).scalars()
        )
    assert cuentas == {CUENTA_LARGA, CUENTA_CORTA}


@pytest.mark.skipif(
    not CON_POSTGRES,
    reason="Solo con PostgreSQL real (BOVAPP_TEST_DATABASE_URL): SQLite no cambia tipos.",
)
async def test_postgres_downgrade_y_upgrade_cambian_el_largo_de_la_columna(
    motor, fabrica_sesiones, crear_usuario
):
    usuario = await crear_usuario("ana@bovapp.pe")
    await _poner_cuenta(fabrica_sesiones, usuario.id, CUENTA_CORTA)
    migracion = _migracion()

    async with motor.connect() as conexion:
        assert await conexion.run_sync(_largo_columna) == 120
        try:
            await conexion.run_sync(_correr, migracion.downgrade)
            assert await conexion.run_sync(_largo_columna) == 40
            cuenta = (
                await conexion.execute(text("SELECT cuenta_bancaria FROM business_profiles"))
            ).scalar_one()
            assert cuenta == CUENTA_CORTA
            await conexion.run_sync(_correr, migracion.upgrade)
            assert await conexion.run_sync(_largo_columna) == 120
        finally:
            # PostgreSQL deshace también el ALTER TABLE: la base queda en la cabeza.
            await conexion.rollback()

    async with motor.connect() as conexion:
        assert await conexion.run_sync(_largo_columna) == 120
