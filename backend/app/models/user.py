import uuid
from datetime import datetime
from typing import TYPE_CHECKING, List

from sqlalchemy import CheckConstraint, DateTime, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.hold import Hold
    from app.models.booking import Booking
    from app.models.idempotency import IdempotencyKey
    from app.models.audit import AuditLog
    from app.models.event import Event
    from app.models.organizer_application import OrganizerApplication


class User(Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "role IN ('customer', 'organizer', 'admin')",
            name="valid_user_role",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False,
    )

    password_hash: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="customer",
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # Existing relationships
    holds: Mapped[List["Hold"]] = relationship(
        "Hold",
        back_populates="user",
        passive_deletes="all",
    )

    bookings: Mapped[List["Booking"]] = relationship(
        "Booking",
        back_populates="user",
        passive_deletes="all",
    )

    idempotency_keys: Mapped[List["IdempotencyKey"]] = relationship(
        "IdempotencyKey",
        back_populates="user",
        passive_deletes="all",
    )

    audit_logs: Mapped[List["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="actor",
    )

    events: Mapped[List["Event"]] = relationship(
        "Event",
        back_populates="organizer",
        passive_deletes="all",
        foreign_keys="Event.organizer_id",
    )

    # Organizer application relationships
    organizer_applications: Mapped[List["OrganizerApplication"]] = relationship(
        "OrganizerApplication",
        foreign_keys="OrganizerApplication.user_id",
        passive_deletes="all",
    )

    reviewed_organizer_applications: Mapped[List["OrganizerApplication"]] = relationship(
        "OrganizerApplication",
        foreign_keys="OrganizerApplication.reviewed_by",
        passive_deletes="all",
    )
