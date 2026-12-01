"""make razorpay order creation recoverable

Revision ID: 1fde0aa115e6
Revises: 5d2a3239c2e3
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "1fde0aa115e6"
down_revision: Union[str, Sequence[str], None] = "5d2a3239c2e3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add receipt as nullable first so existing rows can be backfilled.
    op.add_column(
        "payments",
        sa.Column("receipt", sa.String(length=40), nullable=True),
    )

    # Deterministic, unique 39-character receipt for any legacy rows.
    op.execute(
        """
        UPDATE payments
        SET receipt = 'legacy_' || substr(replace(id::text, '-', ''), 1, 32)
        WHERE receipt IS NULL
        """
    )

    op.alter_column(
        "payments",
        "receipt",
        existing_type=sa.String(length=40),
        nullable=False,
    )

    op.alter_column(
        "payments",
        "provider_order_id",
        existing_type=sa.VARCHAR(length=100),
        nullable=True,
    )

    op.create_unique_constraint(
        op.f("uq_payments_receipt"),
        "payments",
        ["receipt"],
    )

    op.drop_constraint(
        op.f("ck_payments_valid_payment_status"),
        "payments",
        type_="check",
    )

    op.create_check_constraint(
        op.f("ck_payments_valid_payment_status"),
        "payments",
        "status IN ('creating_order', 'created', 'captured', "
        "'failed', 'refund_pending', 'refunded')",
    )

    op.alter_column(
        "payments",
        "status",
        existing_type=sa.VARCHAR(length=20),
        server_default="creating_order",
    )


def downgrade() -> None:
    # Do not silently discard payments whose provider order is not recorded.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM payments
                WHERE provider_order_id IS NULL
            ) THEN
                RAISE EXCEPTION
                    'Cannot downgrade: payments exist without provider_order_id';
            END IF;
        END
        $$;
        """
    )

    op.alter_column(
        "payments",
        "status",
        existing_type=sa.VARCHAR(length=20),
        server_default="created",
    )

    op.execute(
        """
        UPDATE payments
        SET status = 'created'
        WHERE status = 'creating_order'
        """
    )

    op.drop_constraint(
        op.f("ck_payments_valid_payment_status"),
        "payments",
        type_="check",
    )

    op.create_check_constraint(
        op.f("ck_payments_valid_payment_status"),
        "payments",
        "status IN ('created', 'captured', 'failed', "
        "'refund_pending', 'refunded')",
    )

    op.drop_constraint(
        op.f("uq_payments_receipt"),
        "payments",
        type_="unique",
    )

    op.alter_column(
        "payments",
        "provider_order_id",
        existing_type=sa.VARCHAR(length=100),
        nullable=False,
    )

    op.drop_column("payments", "receipt")
