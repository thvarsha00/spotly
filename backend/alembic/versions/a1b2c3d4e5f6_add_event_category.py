"""add event category

Revision ID: a1b2c3d4e5f6
Revises: 1fde0aa115e6
Create Date: 2026-12-01 17:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '1fde0aa115e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'events',
        sa.Column(
            'category',
            sa.String(length=80),
            nullable=False,
            server_default='Music & Concerts',
        ),
    )

    # Backfill the 4 existing seeded events with their exact genres
    op.execute(
        "UPDATE events SET category = 'Music & Concerts' WHERE id = '714f9ebb-d8b2-5087-9e60-d0434583c4a3'"
    )
    op.execute(
        "UPDATE events SET category = 'Technology & Conferences' WHERE id = '28c644b8-a43c-5ba1-bc75-ab9aef8c2af0'"
    )
    op.execute(
        "UPDATE events SET category = 'Comedy & Entertainment' WHERE id = '77ccc4f4-fc0a-561f-b2db-ed55940546fb'"
    )
    op.execute(
        "UPDATE events SET category = 'Arts & Creativity' WHERE id = 'd3fc74f4-6cb6-5c98-923b-47d4a280c9f2'"
    )

    op.create_index('ix_events_category', 'events', ['category'], unique=False)
    op.create_check_constraint(
        'valid_event_category',
        'events',
        "category IN ('Music & Concerts', 'Comedy & Entertainment', 'Technology & Conferences', 'Arts & Creativity', 'Food & Drink', 'Sports & Fitness', 'Lifestyle & Culture')",
    )


def downgrade() -> None:
    op.drop_constraint('ck_events_valid_event_category', 'events', type_='check')
    op.drop_index('ix_events_category', table_name='events')
    op.drop_column('events', 'category')
