"""agrandar business_profiles.cuenta_bancaria a 120 caracteres

Revision ID: e8c2f4a6b971
Revises: b6d4f2a8c913
Create Date: 2026-10-07 18:00:00.000000

En "Mi empresa" la cuenta bancaria se escribe como "<banco> <número de
cuenta>" y VARCHAR(40) no alcanzaba: con el nombre completo del banco, una
cuenta de 54 caracteres hacía que `PUT /api/business/profile` respondiera
500 (`StringDataRightTruncationError` de PostgreSQL). La columna pasa a
VARCHAR(120) y la API valida ese mismo largo (422 con un mensaje claro).

Agrandar un VARCHAR en PostgreSQL solo cambia el catálogo: no reescribe la
tabla ni toca los datos.

El downgrade vuelve a VARCHAR(40) solo si ningún valor pasa de 40
caracteres. Si alguno pasa, se detiene con un mensaje claro en vez de
truncar datos o fallar con un error genérico de la base.

El CCI (`cci`) se queda en VARCHAR(20): desde este cambio la API lo guarda
solo con sus 20 dígitos.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e8c2f4a6b971"
down_revision: str | None = "b6d4f2a8c913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLA = "business_profiles"
_COLUMNA = "cuenta_bancaria"
_LARGO_ANTERIOR = 40
_LARGO_NUEVO = 120


def upgrade() -> None:
    op.alter_column(
        _TABLA,
        _COLUMNA,
        existing_type=sa.String(length=_LARGO_ANTERIOR),
        type_=sa.String(length=_LARGO_NUEVO),
        existing_nullable=True,
    )


def downgrade() -> None:
    largos = op.get_bind().execute(
        sa.text(
            f"SELECT count(*) FROM {_TABLA} "
            f"WHERE length({_COLUMNA}) > {_LARGO_ANTERIOR}"
        )
    ).scalar_one()
    if largos:
        raise RuntimeError(
            f"No se puede volver {_TABLA}.{_COLUMNA} a VARCHAR({_LARGO_ANTERIOR}): "
            f"{largos} perfil(es) tienen una cuenta bancaria de más de "
            f"{_LARGO_ANTERIOR} caracteres y se perderían datos. Acórtalas a mano "
            "antes de revertir esta migración."
        )
    op.alter_column(
        _TABLA,
        _COLUMNA,
        existing_type=sa.String(length=_LARGO_NUEVO),
        type_=sa.String(length=_LARGO_ANTERIOR),
        existing_nullable=True,
    )
