"""add file_sha256 to invoices (dedupe de facturas)

Revision ID: c5e1a9f3d7b2
Revises: b8d3c5a91f24
Create Date: 2026-05-28 18:55:00.000000
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c5e1a9f3d7b2"
down_revision: str | None = "b8d3c5a91f24"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "invoices",
        sa.Column("file_sha256", sa.String(length=64), nullable=True),
    )
    op.create_index("ix_invoices_file_sha256", "invoices", ["file_sha256"])


def downgrade() -> None:
    op.drop_index("ix_invoices_file_sha256", table_name="invoices")
    op.drop_column("invoices", "file_sha256")
