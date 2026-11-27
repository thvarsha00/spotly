from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    PROJECT_NAME: str = "Spotly"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    DATABASE_URL: str = (
        "postgresql+psycopg://spotly_user:spotly_password@localhost:5433/spotly_db"
    )

    JWT_SECRET: str = "replace-with-a-secure-random-secret"
    JWT_EXPIRE_MINUTES: int = 30

    HOLD_TTL_SECONDS: int = 300
    MAX_QTY: int = 10
    SWEEP_INTERVAL_SECONDS: int = 10

    CORS_ORIGINS: List[str] = ["http://localhost:5173"]


settings = Settings()
