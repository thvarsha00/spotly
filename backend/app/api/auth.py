from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.config import settings
from app.core.security import DUMMY_PASSWORD_HASH, create_access_token, hash_password, verify_password
from app.db import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new customer or organizer",
)
def register(
    req: RegisterRequest,
    db: Annotated[Session, Depends(get_db)],
):
    """
    Register a customer or organizer account.
    The schema permits only customer and organizer roles; admin registration is forbidden.
    Defaults to customer when no role is supplied.
    Rejects duplicate email addresses with HTTP 409 Conflict.
    Handles concurrent race conditions via PostgreSQL unique constraint with safe rollback.
    Never returns password hashes.
    """
    # Preliminary duplicate check for normal sequential requests
    existing_user = db.scalar(select(User).where(User.email == req.email))
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    new_user = User(
        email=req.email,
        password_hash=hash_password(req.password),
        role=req.role,  # Only customer/organizer accepted by the schema
    )
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError as err:
        db.rollback()
        # After rollback, verify if the normalized email now exists in the database
        user_exists = db.scalar(select(User.id).where(User.email == req.email)) is not None
        if user_exists:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )
        # If the integrity error was triggered by something else, re-raise it
        raise

    db.refresh(new_user)
    return new_user


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Authenticate and obtain JWT access token",
)
def login(
    req: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
):
    """
    Authenticate with email and password.
    Mitigates bcrypt timing discrepancies by verifying against a precomputed dummy hash
    when the email address does not exist.
    Returns generic 401 error on invalid credentials without disclosing email existence.
    """
    user = db.scalar(select(User).where(User.email == req.email))
    if user is None:
        # Perform constant bcrypt verification work against dummy hash to prevent timing leak
        verify_password(req.password, DUMMY_PASSWORD_HASH)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not verify_password(req.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(user.id)
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        expires_in=settings.JWT_EXPIRE_MINUTES * 60,
    )


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current authenticated user profile",
)
def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
):
    """Returns the authenticated user loaded fresh from the database."""
    return current_user


@router.get(
    "/admin/verify",
    response_model=UserResponse,
    summary="Admin-only verification probe",
)
def admin_verify(
    admin_user: Annotated[User, Depends(require_admin)],
):
    """Probe endpoint verifying admin authorization."""
    return admin_user
