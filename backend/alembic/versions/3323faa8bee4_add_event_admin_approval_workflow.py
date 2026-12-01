"""add event admin approval workflow

Revision ID: 3323faa8bee4
Revises: 6fc6c0b7b1e1
Create Date: 2026-11-29 22:33:15.615044

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3323faa8bee4'
down_revision: Union[str, Sequence[str], None] = '6fc6c0b7b1e1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Replace the existing event status constraint.
    op.drop_constraint(
        op.f("ck_events_valid_event_status"),
        "events",
        type_="check",
    )

    op.create_check_constraint(
        op.f("ck_events_valid_event_status"),
        "events",
        "status IN ('draft', 'pending_review', 'published', 'rejected')",
    )

    # Add admin review metadata.
    op.add_column('events', sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('events', sa.Column('reviewed_by', sa.UUID(), nullable=True))
    op.add_column('events', sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('events', sa.Column('review_note', sa.Text(), nullable=True))
    op.create_foreign_key(op.f('fk_events_reviewed_by_users'), 'events', 'users', ['reviewed_by'], ['id'], ondelete='SET NULL')
    # ### end Alembic commands ###


def downgrade() -> None:
    """Downgrade schema safely."""
    connection = op.get_bind()

    unsupported_statuses = connection.execute(
        sa.text(
            "SELECT COUNT(*) FROM events "
            "WHERE status NOT IN ('draft', 'published')"
        )
    ).scalar_one()

    if unsupported_statuses:
        raise RuntimeError(
            "Cannot downgrade: events with pending_review or rejected "
            "status exist. Resolve these events before downgrading."
        )

    op.drop_constraint(
        op.f("fk_events_reviewed_by_users"),
        "events",
        type_="foreignkey",
    )

    op.drop_column("events", "review_note")
    op.drop_column("events", "reviewed_at")
    op.drop_column("events", "reviewed_by")
    op.drop_column("events", "submitted_at")

    op.drop_constraint(
        op.f("ck_events_valid_event_status"),
        "events",
        type_="check",
    )

    op.create_check_constraint(
        op.f("ck_events_valid_event_status"),
        "events",
        "status IN ('draft', 'published')",
    )
