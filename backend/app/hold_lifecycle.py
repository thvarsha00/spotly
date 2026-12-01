
"""Hold lifecycle (Phase 8B): manual release and automatic expiry.

Lock order everywhere:
1. Lock hold row(s).
2. Lock/update ticket_type row(s) in sorted ID order.

Phase 9 confirmation must follow the same lock order.
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import AuditLog, Hold, TicketType


DEFAULT_BATCH_SIZE = 100
MAX_BATCH_SIZE = 1000


class InventoryInvariantError(RuntimeError):
    """Raised when closing a hold would break inventory counters."""


def _close_holds(
    db: Session,
    holds: Sequence[Hold],
    new_status: str,
    actor_id: uuid.UUID | None,
) -> None:
    """Close locked, active holds. Caller owns the transaction."""

    if not holds:
        return

    per_ticket: dict[uuid.UUID, int] = defaultdict(int)

    for hold in holds:
        per_ticket[hold.ticket_type_id] += hold.qty

    # Restore inventory in sorted ticket-type order.
    for ticket_type_id in sorted(per_ticket):
        qty = per_ticket[ticket_type_id]

        updated_id = db.execute(
            update(TicketType)
            .where(
                TicketType.id == ticket_type_id,
                TicketType.held >= qty,
            )
            .values(held=TicketType.held - qty)
            .returning(TicketType.id)
            .execution_options(synchronize_session=False)
        ).scalar_one_or_none()

        if updated_id is None:
            raise InventoryInvariantError(
                f"held counter too low to release {qty} "
                f"on ticket type {ticket_type_id}"
            )

    # Transition only holds that are still active.
    hold_ids = [hold.id for hold in holds]

    moved_ids = db.execute(
        update(Hold)
        .where(
            Hold.id.in_(hold_ids),
            Hold.status == "active",
        )
        .values(
            status=new_status,
            closed_at=func.now(),
        )
        .returning(Hold.id)
        .execution_options(synchronize_session=False)
    ).scalars().all()

    if len(moved_ids) != len(hold_ids):
        raise InventoryInvariantError(
            "a hold was not active when closing it"
        )

    # Audit records belong to the same transaction.
    for hold in holds:
        db.add(
            AuditLog(
                actor_id=actor_id,
                action=f"hold.{new_status}",
                entity="hold",
                entity_id=str(hold.id),
                detail={
                    "ticket_type_id": str(hold.ticket_type_id),
                    "qty": hold.qty,
                },
            )
        )


def expire_due_holds(
    db: Session,
    batch_size: int = DEFAULT_BATCH_SIZE,
    ticket_type_ids: Sequence[uuid.UUID] | None = None,
) -> int:
    """Expire a bounded batch of due active holds using SKIP LOCKED."""

    if (
        isinstance(batch_size, bool)
        or not isinstance(batch_size, int)
        or not 1 <= batch_size <= MAX_BATCH_SIZE
    ):
        raise ValueError(
            f"batch_size must be an integer between "
            f"1 and {MAX_BATCH_SIZE}, got {batch_size!r}"
        )

    try:
        stmt = (
            select(Hold)
            .where(
                Hold.status == "active",
                Hold.expires_at <= func.clock_timestamp(),
            )
            .order_by(Hold.expires_at, Hold.id)
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )

        if ticket_type_ids is not None:
            stmt = stmt.where(
                Hold.ticket_type_id.in_(list(ticket_type_ids))
            )

        holds = db.execute(stmt).scalars().all()

        if not holds:
            db.rollback()
            return 0

        _close_holds(
            db,
            holds,
            new_status="expired",
            actor_id=None,
        )

        db.commit()
        return len(holds)

    except Exception:
        db.rollback()
        raise


def release_hold(
    db: Session,
    hold_id: uuid.UUID,
    user_id: uuid.UUID,
) -> tuple[Hold, str] | None:
    """Release a customer's own hold, or expire it if already due."""

    try:
        # Acquire the hold row lock BEFORE checking its expiry.
        hold = db.execute(
            select(Hold)
            .where(
                Hold.id == hold_id,
                Hold.user_id == user_id,
            )
            .with_for_update(of=Hold)
        ).scalar_one_or_none()

        if hold is None:
            db.rollback()
            return None

        if hold.status != "active":
            outcome = (
                "already_released"
                if hold.status == "released"
                else hold.status
            )
            db.rollback()
            return hold, outcome

        # Read the database clock only AFTER acquiring the row lock.
        db_now = db.execute(
            select(func.clock_timestamp())
        ).scalar_one()

        if hold.expires_at <= db_now:
            _close_holds(
                db,
                [hold],
                new_status="expired",
                actor_id=None,
            )
            outcome = "expired"
        else:
            _close_holds(
                db,
                [hold],
                new_status="released",
                actor_id=user_id,
            )
            outcome = "released"

        db.commit()
        db.refresh(hold)

        return hold, outcome

    except Exception:
        db.rollback()
        raise
