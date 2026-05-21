"""add users + business_profiles + user_id FKs

Revision ID: 7f4b9c2d5e80
Revises: 0cb4eecccda3
Create Date: 2026-05-19 22:30:00.000000

Cambios:
1. Tabla `users` con UUID PK (preparada para auth multi-user futuro).
2. Insertamos UN user default ("Ramiro") con UUID fijo para tenerlo siempre.
3. Tabla `business_profiles` 1:1 con users.
4. Insertamos business_profile vacío para el user default.
5. **DELETE FROM** las tablas con datos del negocio (buses, tarifas, daily_records,
   expenses, extra_incomes, monthly_notes, conversations, messages). El usuario
   confirmó que los datos actuales son falsos.
6. ALTER TABLE para agregar `user_id UUID NOT NULL` con FK a `users.id` en cada
   una de esas tablas (sin migrar valores porque las tablas quedan vacías).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "7f4b9c2d5e80"
down_revision: str | None = "0cb4eecccda3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# UUID fijo del user "default" (el papá). Hardcodeado para que sea consistente
# entre rollbacks/re-corridas y para que las apps puedan referenciarlo cuando
# todavía no hay auth real.
DEFAULT_USER_ID = "00000000-0000-4000-8000-000000000001"


# Tablas que ganan `user_id NOT NULL FK`. Orden importa por FK cascades:
# las hijas (con FK a buses) NO necesitan poblar user_id manual porque las
# truncamos. El user_id se llena en cada INSERT futuro desde el app.
TABLES_WITH_USER = [
    "buses",
    "tarifas",
    "daily_records",
    "expenses",
    "extra_incomes",
    "monthly_notes",
    "conversations",
]


def upgrade() -> None:
    # ─── 1) Crear tabla users ───
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column(
            "is_default",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    # ─── 2) Insertar user default "Ramiro" ───
    op.execute(
        f"""
        INSERT INTO users (id, email, display_name, is_default)
        VALUES ('{DEFAULT_USER_ID}', NULL, 'Ramiro', true)
        """
    )

    # ─── 3) Crear tabla business_profiles ───
    op.create_table(
        "business_profiles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("razon_social", sa.String(length=255), nullable=True),
        sa.Column("ruc", sa.String(length=11), nullable=True),
        sa.Column("giro_negocio", sa.String(length=255), nullable=True),
        sa.Column("regimen_tributario", sa.String(length=40), nullable=True),
        sa.Column("direccion", sa.Text(), nullable=True),
        sa.Column("ciudad", sa.String(length=120), nullable=True),
        sa.Column("provincia", sa.String(length=120), nullable=True),
        sa.Column("telefono", sa.String(length=40), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("rep_primer_nombre", sa.String(length=80), nullable=True),
        sa.Column("rep_segundo_nombre", sa.String(length=80), nullable=True),
        sa.Column("rep_tercer_nombre", sa.String(length=80), nullable=True),
        sa.Column("rep_apellido_paterno", sa.String(length=80), nullable=True),
        sa.Column("rep_apellido_materno", sa.String(length=80), nullable=True),
        sa.Column("rep_dni", sa.String(length=8), nullable=True),
        sa.Column("rep_cargo", sa.String(length=120), nullable=True),
        sa.Column("cuenta_bancaria", sa.String(length=40), nullable=True),
        sa.Column("cci", sa.String(length=20), nullable=True),
        sa.Column("logo_path", sa.String(length=255), nullable=True),
        sa.Column("letterhead_path", sa.String(length=255), nullable=True),
        sa.Column("letterhead_mime", sa.String(length=80), nullable=True),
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
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], ondelete="CASCADE", name="fk_business_profiles_user_id"
        ),
        sa.UniqueConstraint("user_id", name="uq_business_profiles_user_id"),
    )
    op.create_index("ix_business_profiles_ruc", "business_profiles", ["ruc"])

    # Insertar business_profile vacío para el user default (todos los campos NULL).
    # El usuario lo va llenando desde la UI.
    op.execute(
        f"INSERT INTO business_profiles (user_id) VALUES ('{DEFAULT_USER_ID}')"
    )

    # ─── 4) LIMPIAR tablas de negocio (datos falsos confirmados por el usuario) ───
    # Orden de borrado respeta FKs: primero las hijas, después las padres.
    # `messages` cascadea por conversation; `daily_records`/`expenses`/etc cascadea
    # por bus. Igual hacemos un DELETE explícito para asegurar limpieza completa.
    for table in [
        "messages",
        "conversations",
        "monthly_notes",
        "extra_incomes",
        "expenses",
        "daily_records",
        "tarifas",
        "buses",
    ]:
        op.execute(f"DELETE FROM {table}")

    # ─── 5) Agregar user_id NOT NULL FK a las tablas de negocio ───
    # `server_default` apunta al UUID del user default. Esto significa que:
    #   - Las tablas existentes (vacías) reciben la columna sin conflicto.
    #   - Los endpoints/tools del código actual que hacen INSERT sin especificar
    #     user_id siguen funcionando: Postgres llena el campo con el UUID default
    #     automáticamente.
    # Cuando agreguemos auth real, los INSERTs van a pasar user_id explícitamente
    # y este default queda como fallback inofensivo (o lo removemos en otra migración).
    for table in TABLES_WITH_USER:
        op.add_column(
            table,
            sa.Column(
                "user_id",
                postgresql.UUID(as_uuid=True),
                nullable=False,
                server_default=sa.text(f"'{DEFAULT_USER_ID}'::uuid"),
            ),
        )
        op.create_foreign_key(
            f"fk_{table}_user_id",
            table,
            "users",
            ["user_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.create_index(f"ix_{table}_user_id", table, ["user_id"])


def downgrade() -> None:
    # Revertir: borrar columnas user_id de cada tabla (orden inverso por seguridad)
    for table in reversed(TABLES_WITH_USER):
        op.drop_index(f"ix_{table}_user_id", table_name=table)
        op.drop_constraint(f"fk_{table}_user_id", table, type_="foreignkey")
        op.drop_column(table, "user_id")

    # Borrar business_profiles
    op.drop_index("ix_business_profiles_ruc", table_name="business_profiles")
    op.drop_table("business_profiles")

    # Borrar users
    op.drop_table("users")
