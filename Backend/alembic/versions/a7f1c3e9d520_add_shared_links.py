"""add shared_links table (Fase 15 — compartir presentaciones por link)

Revision ID: a7f1c3e9d520
Revises: f6c2d9e3b8a4
Create Date: 2026-09-12 00:00:00.000000

Tabla `shared_links` para los links públicos de solo-lectura. Cada fila es un
token capability (secreto aleatorio de 256 bits) que apunta a un recurso del
usuario (por ahora una presentación de slides). El endpoint público sirve el
recurso sin auth; `revoked_at` NULL = activo.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a7f1c3e9d520"
down_revision: str | None = "f6c2d9e3b8a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "shared_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("resource_type", sa.String(length=32), nullable=False),
        sa.Column("resource_id", sa.String(length=128), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("last_viewed_at", sa.DateTime(), nullable=True),
        sa.Column(
            "view_count", sa.Integer(), server_default="0", nullable=False
        ),
        # UNIQUE en token ya crea el índice usado por el lookup público (el más
        # caliente), así que no agregamos otro índice sobre la misma columna.
        sa.UniqueConstraint("token", name="uq_shared_links_token"),
    )
    # FK / scans por usuario.
    op.create_index("ix_shared_links_user_id", "shared_links", ["user_id"])
    # Reuso del link activo de un recurso.
    op.create_index(
        "ix_shared_links_owner_resource",
        "shared_links",
        ["user_id", "resource_type", "resource_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_shared_links_owner_resource", "shared_links")
    op.drop_index("ix_shared_links_user_id", "shared_links")
    op.drop_table("shared_links")
