from dataclasses import dataclass
import os
from urllib.parse import quote_plus


@dataclass(frozen=True)
class Settings:
    """Application configuration loaded from environment variables."""

    app_env: str
    database_url: str
    jwt_secret: str
    jwt_algorithm: str
    jwt_expire_minutes: int
    cors_origins: list[str]
    auto_migrate: bool
    db_pool_min_size: int
    db_pool_max_size: int


def _build_database_url() -> str:
    explicit_url = os.getenv("DATABASE_URL")
    if explicit_url:
        return explicit_url

    user = quote_plus(os.getenv("POSTGRES_USER", "parking_user"))
    password = quote_plus(os.getenv("POSTGRES_PASSWORD", "change_this_local_dev_password"))
    host = os.getenv("POSTGRES_HOST", "db")
    port = os.getenv("POSTGRES_PORT", "5432")
    db_name = os.getenv("POSTGRES_DB", "smart_parking")
    return f"postgresql://{user}:{password}@{host}:{port}/{db_name}"


def load_settings() -> Settings:
    """Load runtime settings from the environment with safe dev defaults."""
    app_env = os.getenv("APP_ENV", "development").strip().lower()
    jwt_secret = os.getenv("JWT_SECRET", "").strip()
    if not jwt_secret:
        if app_env == "production":
            raise RuntimeError("JWT_SECRET must be set when APP_ENV=production")
        jwt_secret = "dev-only-jwt-secret-change-before-production"

    raw_origins = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000,http://localhost:5173,http://localhost:30080",
    )
    cors_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]

    return Settings(
        app_env=app_env,
        database_url=_build_database_url(),
        jwt_secret=jwt_secret,
        jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
        jwt_expire_minutes=int(os.getenv("JWT_EXPIRE_MINUTES", "120")),
        cors_origins=cors_origins,
        auto_migrate=os.getenv("AUTO_MIGRATE", "true").strip().lower() == "true",
        db_pool_min_size=int(os.getenv("DB_POOL_MIN_SIZE", "2")),
        db_pool_max_size=int(os.getenv("DB_POOL_MAX_SIZE", "10")),
    )
