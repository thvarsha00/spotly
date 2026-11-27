import uuid
from typing import TYPE_CHECKING, List
from sqlalchemy import CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.event import Event
    from app.models.hold import Hold
    from app.models.booking import Booking


class TicketType(Base):
    __tablename__ = "ticket_types"

    __table_args__ = (
        CheckConstraint("price_paise >= 0", name="price_paise_non_negative"),
        CheckConstraint("capacity > 0", name="capacity_positive"),
        CheckConstraint("held >= 0", name="held_non_negative"),
        CheckConstraint("sold >= 0", name="sold_non_negative"),
        CheckConstraint("held + sold <= capacity", name="inventory_counters_le_capacity"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("events.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    price_paise: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    capacity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    held: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    sold: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    # Relationships
    event: Mapped["Event"] = relationship(
        "Event",
        back_populates="ticket_types",
    )
    holds: Mapped[List["Hold"]] = relationship(
        "Hold",
        back_populates="ticket_type",
    )
    bookings: Mapped[List["Booking"]] = relationship(
        "Booking",
        back_populates="ticket_type",
    )
