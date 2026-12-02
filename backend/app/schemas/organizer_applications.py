from datetime import datetime
from typing import Literal, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OrganizerApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_name: str = Field(min_length=2, max_length=180)
    about: str = Field(min_length=30, max_length=5000)
    website: Optional[str] = Field(default=None, max_length=500)

    @field_validator("organization_name", "about")
    @classmethod
    def strip_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field cannot be empty.")
        return value

    @field_validator("website")
    @classmethod
    def normalize_website(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if not value.startswith(("https://", "http://")):
            raise ValueError("Website must start with http:// or https://.")
        return value


class OrganizerApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    organization_name: str
    about: str
    website: Optional[str]
    status: str
    reviewed_by: Optional[uuid.UUID]
    reviewed_at: Optional[datetime]
    review_note: Optional[str]
    created_at: datetime


class OrganizerApplicationReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approved", "rejected"]
    review_note: Optional[str] = Field(default=None, max_length=2000)

    @field_validator("review_note")
    @classmethod
    def normalize_review_note(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None

class AdminOrganizerApplicationResponse(OrganizerApplicationResponse):
    applicant_email: str
