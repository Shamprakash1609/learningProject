import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    """Centralized application settings loaded from environment variables."""

    @property
    def DATABASE_URL(self) -> str:
        return os.getenv("DATABASE_URL", "sqlite:///./employee_timesheet.db")

    @property
    def API_URL(self) -> str:
        return os.getenv("API_URL", "/api/v1")

    @property
    def ACCESS_TOKEN_SECRET(self) -> str:
        secret = os.getenv("ACCESS_TOKEN_SECRET")
        if not secret:
            raise RuntimeError("ACCESS_TOKEN_SECRET environment variable is not set")
        return secret

    @property
    def REFRESH_TOKEN_SECRET(self) -> str:
        secret = os.getenv("REFRESH_TOKEN_SECRET")
        if not secret:
            raise RuntimeError("REFRESH_TOKEN_SECRET environment variable is not set")
        return secret

    @property
    def ACCESS_TOKEN_EXPIRE_MINUTES(self) -> int:
        return int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15"))

    @property
    def REFRESH_TOKEN_EXPIRE_DAYS(self) -> int:
        return int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

    @property
    def CORS_ORIGINS(self) -> list[str]:
        raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173")
        return [origin.strip() for origin in raw.split(",") if origin.strip()]


settings = Settings()
