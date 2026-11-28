import getpass
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError

from app.core.security import hash_password
from app.db import SessionLocal
from app.models.user import User


BOOTSTRAP_LOCK_ID = 728194620


def main() -> None:
    print("\nSpotly - First Admin Account Setup\n")

    email = input("Admin email: ").strip().lower()

    try:
        email = str(TypeAdapter(EmailStr).validate_python(email))
    except ValidationError:
        print("Error: Enter a valid email address.")
        sys.exit(1)

    password = getpass.getpass("Admin password: ")
    confirm_password = getpass.getpass("Confirm password: ")

    if password != confirm_password:
        print("Error: Passwords do not match.")
        sys.exit(1)

    if len(password) < 8:
        print("Error: Password must contain at least 8 characters.")
        sys.exit(1)

    if len(password.encode("utf-8")) > 72:
        print("Error: Password cannot exceed 72 UTF-8 bytes.")
        sys.exit(1)

    db = SessionLocal()

    try:
        # Prevent two bootstrap processes from creating separate first admins.
        db.execute(
            text("SELECT pg_advisory_xact_lock(:lock_id)"),
            {"lock_id": BOOTSTRAP_LOCK_ID},
        )

        existing_admin = db.scalar(
            select(User.id).where(User.role == "admin").limit(1)
        )

        if existing_admin:
            print("Error: An admin account already exists.")
            print("First-admin bootstrap is disabled.")
            return

        existing_user = db.scalar(
            select(User.id).where(func.lower(User.email) == email)
        )

        if existing_user:
            print("Error: This email already belongs to an account.")
            print("No account was modified.")
            return

        admin = User(
            email=email,
            password_hash=hash_password(password),
            role="admin",
        )

        db.add(admin)
        db.commit()

        print("\nSuccess: First admin account created.")
        print(f"Email: {email}")
        print("Role: admin")

    except IntegrityError:
        db.rollback()
        print("Error: Database constraint prevented account creation.")

    except Exception:
        db.rollback()
        print("Error: Admin account creation failed.")
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
