"""add organizer applications

Revision ID: c7d8e9f0a1b2
Revises: a1b2c3d4e5f6
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c7d8e9f0a1b2"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "organizer_applications",
        sa.Column(
            "id",
            sa.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.UUID(as_uuid=True),
            nullable=False,
        ),
        sa.Column(
            "organization_name",
            sa.String(length=180),
            nullable=False,
        ),
        sa.Column(
            "about",
            sa.Text(),
            nullable=False,
        ),
        sa.Column(
            "website",
            sa.String(length=500),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "reviewed_by",
            sa.UUID(as_uuid=True),
            nullable=True,
        ),
        sa.Column(
            "reviewed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column(
            "review_note",
            sa.Text(),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name=op.f("ck_organizer_applications_valid_organizer_application_status"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_organizer_applications_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
            name=op.f("fk_organizer_applications_reviewed_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint(
            "id",
            name=op.f("pk_organizer_applications"),
        ),
    )

    op.create_index(
        op.f("ix_organizer_applications_user_id"),
        "organizer_applications",
        ["user_id"],
        unique=False,
    )

    op.create_index(
        "uq_organizer_applications_active_user",
        "organizer_applications",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'approved')"),
    )

    op.create_index(
        "ix_organizer_applications_status_created_at",
        "organizer_applications",
        ["status", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_organizer_applications_status_created_at",
        table_name="organizer_applications",
    )
    op.drop_index(
        "uq_organizer_applications_active_user",
        table_name="organizer_applications",
    )
    op.drop_index(
        op.f("ix_organizer_applications_user_id"),
        table_name="organizer_applications",
    )
    op.drop_table("organizer_applications")
