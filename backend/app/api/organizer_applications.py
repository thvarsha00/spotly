from datetime import datetime, timezone
from typing import Annotated, List
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.db import get_db
from app.models.audit import AuditLog
from app.models.organizer_application import OrganizerApplication
from app.models.user import User
from app.schemas.organizer_applications import (
    AdminOrganizerApplicationResponse,
    OrganizerApplicationCreate,
    OrganizerApplicationResponse,
    OrganizerApplicationReviewRequest,
)


router = APIRouter(tags=["organizer applications"])


@router.post(
    "/organizer-applications",
    response_model=OrganizerApplicationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit an organizer application",
)
def submit_organizer_application(
    payload: OrganizerApplicationCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    if current_user.role != "customer":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only customer accounts can apply to become organizers.",
        )

    existing = db.scalar(
        select(OrganizerApplication).where(
            OrganizerApplication.user_id == current_user.id,
            OrganizerApplication.status.in_(["pending", "approved"]),
        )
    )

    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"You already have an {existing.status} organizer application.",
        )

    application = OrganizerApplication(
        user_id=current_user.id,
        organization_name=payload.organization_name,
        about=payload.about,
        website=payload.website,
        status="pending",
    )

    db.add(application)

    try:
        db.flush()

        db.add(
            AuditLog(
                actor_id=current_user.id,
                action="organizer_application.submitted",
                entity="organizer_application",
                entity_id=str(application.id),
                detail={
                    "organization_name": application.organization_name,
                },
            )
        )

        db.commit()
        db.refresh(application)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active organizer application already exists.",
        )

    return application


@router.get(
    "/organizer-applications/me",
    response_model=OrganizerApplicationResponse,
    summary="Get my latest organizer application",
)
def get_my_organizer_application(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    application = db.scalar(
        select(OrganizerApplication)
        .where(OrganizerApplication.user_id == current_user.id)
        .order_by(OrganizerApplication.created_at.desc())
        .limit(1)
    )

    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="You have not submitted an organizer application.",
        )

    return application


@router.get(
    "/admin/organizer-applications",
    response_model=List[AdminOrganizerApplicationResponse],
    summary="List organizer applications",
)
def list_organizer_applications(
    admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    application_status: str = Query(default="pending", alias="status"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    if application_status not in ("pending", "approved", "rejected", "all"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Status must be pending, approved, rejected, or all.",
        )

    statement = (
        select(OrganizerApplication, User.email)
        .join(User, User.id == OrganizerApplication.user_id)
        .order_by(OrganizerApplication.created_at.desc())
        .limit(limit)
        .offset(offset)
    )

    if application_status != "all":
        statement = statement.where(
            OrganizerApplication.status == application_status
        )

    rows = db.execute(statement).all()

    results = []

    for application, applicant_email in rows:
        data = OrganizerApplicationResponse.model_validate(
            application
        ).model_dump()

        data["applicant_email"] = applicant_email

        results.append(
            AdminOrganizerApplicationResponse.model_validate(data)
        )

    return results


@router.patch(
    "/admin/organizer-applications/{application_id}",
    response_model=AdminOrganizerApplicationResponse,
    summary="Approve or reject an organizer application",
)
def review_organizer_application(
    application_id: uuid.UUID,
    payload: OrganizerApplicationReviewRequest,
    admin_user: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    application = db.scalar(
        select(OrganizerApplication)
        .where(OrganizerApplication.id == application_id)
        .with_for_update()
    )

    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organizer application not found.",
        )

    if application.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"This application has already been {application.status}.",
        )

    applicant = db.scalar(
        select(User)
        .where(User.id == application.user_id)
        .with_for_update()
    )

    if applicant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Applicant account not found.",
        )

    if payload.decision == "approved":
        if applicant.role != "customer":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Only customer accounts can be approved as organizers.",
            )

        applicant.role = "organizer"

    application.status = payload.decision
    application.reviewed_by = admin_user.id
    application.reviewed_at = datetime.now(timezone.utc)
    application.review_note = payload.review_note

    db.add(
        AuditLog(
            actor_id=admin_user.id,
            action=f"organizer_application.{payload.decision}",
            entity="organizer_application",
            entity_id=str(application.id),
            detail={
                "applicant_id": str(applicant.id),
                "applicant_email": applicant.email,
                "organization_name": application.organization_name,
                "decision": payload.decision,
                "review_note": payload.review_note,
            },
        )
    )

    try:
        db.commit()
        db.refresh(application)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The organizer application could not be reviewed because of a database conflict.",
        )

    result = OrganizerApplicationResponse.model_validate(
        application
    ).model_dump()

    result["applicant_email"] = applicant.email

    return AdminOrganizerApplicationResponse.model_validate(result)
