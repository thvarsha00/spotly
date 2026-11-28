
"""add event organizer ownership

Revision ID: 6fc6c0b7b1e1
Revises: 99dc9056b981
"""

from alembic import op
import sqlalchemy as sa


revision = "6fc6c0b7b1e1"
down_revision = "99dc9056b981"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Allow organizer as a valid user role.
    op.drop_constraint(
        op.f("ck_users_valid_user_role"),
        "users",
        type_="check",
    )

    op.create_check_constraint(
        op.f("ck_users_valid_user_role"),
        "users",
        "role IN ('customer', 'organizer', 'admin')",
    )

    # Preserve existing events without assigning arbitrary owners.
    op.add_column(
        "events",
        sa.Column("organizer_id", sa.UUID(), nullable=True),
    )

    op.create_foreign_key(
        op.f("fk_events_organizer_id_users"),
        "events",
        "users",
        ["organizer_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.create_index(
        op.f("ix_events_organizer_id"),
        "events",
        ["organizer_id"],
        unique=False,
    )


def downgrade() -> None:
    # Refuse downgrade if organizer accounts exist.
    connection = op.get_bind()

    organizer_count = connection.execute(
        sa.text(
            "SELECT COUNT(*) FROM users WHERE role = 'organizer'"
        )
    ).scalar_one()

    if organizer_count:
        raise RuntimeError(
            "Cannot downgrade: organizer accounts exist. "
            "Reassign or remove organizer roles explicitly first."
        )

    op.drop_index(
        op.f("ix_events_organizer_id"),
        table_name="events",
    )

    op.drop_constraint(
        op.f("fk_events_organizer_id_users"),
        "events",
        type_="foreignkey",
    )

    op.drop_column("events", "organizer_id")

    op.drop_constraint(
        op.f("ck_users_valid_user_role"),
        "users",
        type_="check",
    )

    op.create_check_constraint(
        op.f("ck_users_valid_user_role"),
        "users",
        "role IN ('customer', 'admin')",
    )
