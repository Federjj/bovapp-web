"""add documents + folders + document_buses (Fase 10.1)

Revision ID: f9a8b7c6d5e4
Revises: e1a2b3c4d5f6
Create Date: 2026-05-30 00:00:00.000000

Fase 10.1 — Módulo Documentos. Agrega:
  - enum `document_scope` (UN_BUS / VARIOS_BUSES / TODOS_LOS_BUSES / GENERAL).
  - tabla `folders` con árbol self-referencial (parent_folder_id) para
    organizar documentos en carpetas anidadas.
  - tabla `documents` con metadata genérica (name, description, fecha_subida,
    fecha_vencimiento, archivo en disco, extracted_text para Sia).
  - tabla `document_buses(document_id, bus_id)` para compartir un documento
    entre varios buses (scope = VARIOS_BUSES o TODOS_LOS_BUSES).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "f9a8b7c6d5e4"
down_revision: str | None = "e1a2b3c4d5f6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Enum: labels = NOMBRES del enum Python (convención del proyecto).
    document_scope = postgresql.ENUM(
        "UN_BUS",
        "VARIOS_BUSES",
        "TODOS_LOS_BUSES",
        "GENERAL",
        name="document_scope",
        create_type=False,
    )
    document_scope.create(op.get_bind(), checkfirst=True)

    # ──────────── folders (self-ref) ────────────
    op.create_table(
        "folders",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True), nullable=False, index=True
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("parent_folder_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["parent_folder_id"], ["folders.id"], ondelete="CASCADE"
        ),
        sa.UniqueConstraint(
            "user_id", "parent_folder_id", "name", name="uq_folder_user_parent_name"
        ),
    )
    op.create_index(
        "ix_folders_parent_folder_id", "folders", ["parent_folder_id"]
    )

    # ──────────── documents ────────────
    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True), nullable=False, index=True
        ),
        sa.Column("folder_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("fecha_vencimiento", sa.Date(), nullable=True),
        sa.Column("file_path", sa.String(length=255), nullable=False),
        sa.Column("file_mime", sa.String(length=80), nullable=False),
        sa.Column("file_extension", sa.String(length=10), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=True),
        sa.Column("extracted_text", sa.Text(), nullable=True),
        sa.Column(
            "fecha_subida",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "scope",
            document_scope,
            nullable=False,
            server_default=sa.text("'GENERAL'"),
        ),
        sa.Column("bus_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["folder_id"], ["folders.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["bus_id"], ["buses.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_documents_folder_id", "documents", ["folder_id"])
    op.create_index("ix_documents_name", "documents", ["name"])
    op.create_index(
        "ix_documents_file_extension", "documents", ["file_extension"]
    )
    op.create_index(
        "ix_documents_fecha_vencimiento", "documents", ["fecha_vencimiento"]
    )
    op.create_index("ix_documents_fecha_subida", "documents", ["fecha_subida"])
    op.create_index("ix_documents_file_sha256", "documents", ["file_sha256"])
    op.create_index("ix_documents_scope", "documents", ["scope"])
    op.create_index("ix_documents_bus_id", "documents", ["bus_id"])

    # ──────────── document_buses (M:N para compartidos) ────────────
    op.create_table(
        "document_buses",
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("bus_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"], ["documents.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["bus_id"], ["buses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("document_id", "bus_id"),
    )
    op.create_index("ix_document_buses_bus_id", "document_buses", ["bus_id"])


def downgrade() -> None:
    op.drop_index("ix_document_buses_bus_id", table_name="document_buses")
    op.drop_table("document_buses")
    for ix in (
        "ix_documents_bus_id",
        "ix_documents_scope",
        "ix_documents_file_sha256",
        "ix_documents_fecha_subida",
        "ix_documents_fecha_vencimiento",
        "ix_documents_file_extension",
        "ix_documents_name",
        "ix_documents_folder_id",
    ):
        op.drop_index(ix, table_name="documents")
    op.drop_table("documents")
    op.drop_index("ix_folders_parent_folder_id", table_name="folders")
    op.drop_table("folders")
    sa.Enum(name="document_scope").drop(op.get_bind(), checkfirst=True)
