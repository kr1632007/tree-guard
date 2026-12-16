import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_jwt_secret() -> str:
    env_val = os.getenv("JWT_SECRET", "").strip()
    if env_val:
        return env_val
    secret_file = Path(__file__).resolve().parents[2] / "secrets" / "jwt_secret"
    try:
        if secret_file.exists():
            existing = secret_file.read_text(encoding="utf-8").strip()
            if len(existing) >= 32:
                return existing
        secret_file.parent.mkdir(parents=True, exist_ok=True)
        generated = secrets.token_urlsafe(48)
        secret_file.write_text(generated, encoding="utf-8")
        try:
            os.chmod(secret_file, 0o600)
        except OSError:
            pass
        return generated
    except OSError:
        return secrets.token_urlsafe(48)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "TREE GUARD API"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"

    DATABASE_URL: str = (
        "postgresql+psycopg://treeguard:treeguard_local_dev@127.0.0.1:5432/treeguard"
    )

    JWT_SECRET: str = Field(default_factory=_default_jwt_secret)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://127.0.0.1:5173"
    CORS_ORIGIN_REGEX: str = r"https?://([a-z0-9\-]+\.)*run\.app(:\d+)?|https?://localhost(:\d+)?|https?://127\.0\.0\.1(:\d+)?"
    APP_URL: str = ""

    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_MB: int = 15

    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_SERVICE_KEY: str = ""
    SUPABASE_BUCKET: str = "treeguard-evidence"

    AI_MODEL_PATH: str = ""
    AI_LABELS_PATH: str = ""

    CDSE_CLIENT_ID: str = ""
    CDSE_CLIENT_SECRET: str = ""
    GEE_PROJECT_ID: str = ""
    GEE_SERVICE_ACCOUNT_JSON: str = ""

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""

    FCM_SERVICE_ACCOUNT_FILE: str = ""
    FCM_SERVICE_ACCOUNT_JSON: str = ""
    FCM_SERVER_KEY: str = ""
    COOKIE_SECURE: bool = False

    @property
    def effective_fcm_source(self) -> str:
        return (self.FCM_SERVICE_ACCOUNT_FILE or self.FCM_SERVICE_ACCOUNT_JSON or "").strip()

    @property
    def effective_supabase_service_key(self) -> str:
        return (self.SUPABASE_SERVICE_ROLE_KEY or self.SUPABASE_SERVICE_KEY or "").strip()

    @property
    def effective_smtp_username(self) -> str:
        return (self.SMTP_USERNAME or self.SMTP_USER or "").strip()

    @property
    def effective_smtp_from_email(self) -> str:
        return (self.SMTP_FROM_EMAIL or self.effective_smtp_username or "").strip()

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip() and o.strip() != "*"]
        app_origin = self.APP_URL.strip().rstrip("/")
        if app_origin and app_origin != "*" and app_origin not in origins:
            origins.append(app_origin)
        return origins

    @property
    def upload_root(self) -> Path:
        root = Path(self.UPLOAD_DIR).resolve()
        root.mkdir(parents=True, exist_ok=True)
        return root


@lru_cache
def get_settings() -> Settings:
    return Settings()
