"""add notifications table (Fase 10.4)

Revision ID: a1c2e4f6b8d0
Revises: f9a8b7c6d5e4
Create Date: 2026-05-30 06:30:00.000000

Fase 10.4 — Notificaciones del sistema. Inicialmente solo para vencimientos
de documentos (SOAT, RT, pólizas), pero el diseño soporta otros kinds.

Tabla `notifications` con:
  - enum `notification_kind` (DOCUMENT_EXPIRING_SOON, DOCUMENT_EXPIRED).
  - enum `notification_severity` (INFO, WARN, ERROR).
  - índice único parcial sobre (user_id, kind, related_document_id) WHERE
    dismissed_at IS NULL — para que el scheduler no duplique notificaciones
    en cada pasada.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a1c2e4f6b8d0"
down_revision: str | None = "f9a8b7c6d5e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Enums — labels = NOMBRES del enum Python (convención del proyecto).
    kind_enum = postgresql.ENUM(
        "DOCUMENT_EXPIRING_SOON",
        "DOCUMENT_EXPIRED",
        name="notification_kind",
        create_type=False,
    )
    kind_enum.create(op.get_bind(), checkfirst=True)

    severity_enum = postgresql.ENUM(
        "INFO",
        "WARN",
        "ERROR",
        name="notification_severity",
        create_type=False,
    )
    severity_enum.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", postgresql.UUID(as_uuid=True), nullable=False, index=True
        ),
        sa.Column("kind", kind_enum, nullable=False),
        sa.Column(
            "severity",
            severity_enum,
            nullable=False,
            server_default=sa.text("'INFO'"),
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("related_document_id", sa.Integer(), nullable=True),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "triggered_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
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
            ["related_document_id"], ["documents.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_notifications_kind", "notifications", ["kind"]
    )
    op.create_index(
        "ix_notifications_related_document_id",
        "notifications",
        ["related_document_id"],
    )
    op.create_index(
        "ix_notifications_dismissed_at", "notifications", ["dismissed_at"]
    )

    # Índice único PARCIAL: para mismas (user, kind, doc) solo permitimos
    # UNA notificación VIVA (dismissed_at IS NULL). Cuando se descarta, queda
    # libre el slot para que el scheduler pueda recrear si vuelve el trigger.
    op.create_index(
        "uq_notifications_user_kind_doc_alive",
        "notifications",
        ["user_id", "kind", "related_document_id"],
        unique=True,
        postgresql_where=sa.text("dismissed_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_notifications_user_kind_doc_alive", table_name="notifications")
    op.drop_index("ix_notifications_dismissed_at", table_name="notifications")
    op.drop_index(
        "ix_notifications_related_document_id", table_name="notifications"
    )
    op.drop_index("ix_notifications_kind", table_name="notifications")
    op.drop_table("notifications")
    sa.Enum(name="notification_severity").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="notification_kind").drop(op.get_bind(), checkfirst=True)
