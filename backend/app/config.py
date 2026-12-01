from pathlib import Path
from typing import List
from pydantic import model_validator, ValidationError
from pydantic_core import InitErrorDetails
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET_PLACEHOLDER: str = "replace-with-a-secure-random-secret"

# Resolve project root so that .env is located canonically regardless of working directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    PROJECT_NAME: str = "Spotly"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    DATABASE_URL: str = (
        "postgresql+psycopg://spotly_user:spotly_password@localhost:5433/spotly_db"
    )

    JWT_SECRET: str = DEV_JWT_SECRET_PLACEHOLDER
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 30

    HOLD_TTL_SECONDS: int = 300
    MAX_QTY: int = 10
    SWEEP_INTERVAL_SECONDS: int = 10

    PAYMENTS_ENABLED: bool = False
    RAZORPAY_KEY_ID: str | None = None
    RAZORPAY_KEY_SECRET: str | None = None
    RAZORPAY_WEBHOOK_SECRET: str | None = None

    CORS_ORIGINS: List[str] = ["http://localhost:5173"]

    @model_validator(mode="after")
    def validate_jwt_secret_in_production(self) -> "Settings":
        if self.ENVIRONMENT.strip().lower() == "production":
            secret = self.JWT_SECRET
            if not secret or secret == DEV_JWT_SECRET_PLACEHOLDER:
                raise ValidationError.from_exception_data(
                    title=self.__class__.__name__,
                    line_errors=[
                        InitErrorDetails(
                            type="value_error",
                            loc=("JWT_SECRET",),
                            input="[REDACTED]",
                            ctx={
                                "error": ValueError(
                                    "JWT_SECRET must be explicitly set to a secure, non-default value when ENVIRONMENT=production."
                                )
                            },
                        )
                    ],
                )
            if len(secret.encode("utf-8")) < 32:
                raise ValidationError.from_exception_data(
                    title=self.__class__.__name__,
                    line_errors=[
                        InitErrorDetails(
                            type="value_error",
                            loc=("JWT_SECRET",),
                            input="[REDACTED]",
                            ctx={
                                "error": ValueError(
                                    "JWT_SECRET must be at least 32 UTF-8 bytes when ENVIRONMENT=production."
                                )
                            },
                        )
                    ],
                )
        if self.PAYMENTS_ENABLED:
            razorpay_secrets = {
                "RAZORPAY_KEY_ID": self.RAZORPAY_KEY_ID,
                "RAZORPAY_KEY_SECRET": self.RAZORPAY_KEY_SECRET,
                "RAZORPAY_WEBHOOK_SECRET": self.RAZORPAY_WEBHOOK_SECRET,
            }
            missing_secrets = [
                name
                for name, value in razorpay_secrets.items()
                if not value or not value.strip()
            ]
            if missing_secrets:
                raise ValueError(
                    "The following Razorpay settings are required when "
                    "PAYMENTS_ENABLED=True: " + ", ".join(missing_secrets)
                )

        return self


settings = Settings()
