"""Ticket holds (Phase 8A): atomic hold creation."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import exists, literal_column, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import settings
from app.db import get_db
from app.models import AuditLog, Event, Hold, TicketType, User
from app.schemas.holds import HoldCreate, HoldResponse

router = APIRouter(prefix="/holds", tags=["holds"])

# Expiry is computed by PostgreSQL, using the configured TTL.
HOLD_EXPIRY_SQL = f"now() + make_interval(secs => {int(settings.HOLD_TTL_SECONDS)})"


def _role_name(user: User) -> str:
    role = user.role
    return str(getattr(role, "value", role))


@router.post("", response_model=HoldResponse, status_code=status.HTTP_201_CREATED)
def create_hold(
    body: HoldCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Hold:
    if _role_name(current_user) != "customer":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only customers can create holds")

    try:
        # 1. Atomic conditional UPDATE. One statement checks the event is
        #    published AND there is enough free inventory AND increments `held`.
        #    PostgreSQL locks the row; a concurrent transaction waits, then
        #    re-evaluates the WHERE clause against the committed new row.
        reserved = db.execute(
            update(TicketType)
            .where(
                TicketType.id == body.ticket_type_id,
                exists()
                .where(Event.id == TicketType.event_id, Event.status == "published")
                .correlate(TicketType),
                TicketType.held + TicketType.sold + body.qty <= TicketType.capacity,
            )
            .values(held=TicketType.held + body.qty)
            .returning(TicketType.id)
            .execution_options(synchronize_session=False)
        ).scalar_one_or_none()

        if reserved is None:
            # Nothing was changed. Work out why, without leaking draft info.
            visible = db.execute(
                select(TicketType.id)
                .join(Event, Event.id == TicketType.event_id)
                .where(TicketType.id == body.ticket_type_id, Event.status == "published")
            ).scalar_one_or_none()
            db.rollback()
            if visible is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticket type not found")
            raise HTTPException(status.HTTP_409_CONFLICT, "Not enough tickets available")

        # 2. Insert the hold in the SAME transaction. Expiry uses database time.
        hold = Hold(
            id=uuid.uuid4(),
            user_id=current_user.id,
            ticket_type_id=body.ticket_type_id,
            qty=body.qty,
            status="active",
            expires_at=literal_column(HOLD_EXPIRY_SQL),
        )
        db.add(hold)
        db.flush()
        db.refresh(hold)

        # 3. Audit log in the SAME transaction.
        db.add(
            AuditLog(
                actor_id=current_user.id,
                action="hold.created",
                entity="hold",
                entity_id=str(hold.id),
                detail={
                    "ticket_type_id": str(body.ticket_type_id),
                    "qty": body.qty,
                    "expires_at": hold.expires_at.isoformat(),
                },
            )
        )

        # 4. One commit for inventory + hold + audit.
        db.commit()
        db.refresh(hold)
        return hold
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        raise
