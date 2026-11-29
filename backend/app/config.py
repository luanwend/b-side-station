import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _bool_env(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    APP_ENV = os.getenv("APP_ENV", "development").lower()
    DEBUG = False
    TESTING = False
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://root:password@localhost:3306/album_review?charset=utf8mb4",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": int(os.getenv("DB_POOL_RECYCLE_SECONDS", "1800")),
    }
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(
        minutes=int(os.getenv("JWT_ACCESS_MINUTES", "15"))
    )
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(
        days=int(os.getenv("JWT_REFRESH_DAYS", "30"))
    )
    JWT_TOKEN_LOCATION = ["headers", "cookies"]
    JWT_REFRESH_COOKIE_PATH = "/api/auth"
    JWT_COOKIE_CSRF_PROTECT = True
    JWT_COOKIE_SAMESITE = os.getenv("JWT_COOKIE_SAMESITE", "Strict")
    JWT_COOKIE_SECURE = _bool_env("JWT_COOKIE_SECURE", False)
    JWT_COOKIE_HTTPONLY = True
    PAGINATION_CURSOR_SECRET = os.getenv("PAGINATION_CURSOR_SECRET", "")
    AVATAR_UPLOAD_FOLDER = os.getenv(
        "AVATAR_UPLOAD_FOLDER",
        str(Path(__file__).resolve().parents[1] / "instance" / "uploads" / "avatars"),
    )
    AVATAR_STORAGE_BACKEND = os.getenv("AVATAR_STORAGE_BACKEND", "local").lower()
    AVATAR_PUBLIC_BASE_URL = os.getenv("AVATAR_PUBLIC_BASE_URL", "").rstrip("/")
    S3_ENDPOINT_URL = os.getenv("S3_ENDPOINT_URL")
    S3_BUCKET = os.getenv("S3_BUCKET", "")
    S3_REGION = os.getenv("S3_REGION", "us-east-1")
    AVATAR_MAX_BYTES = int(os.getenv("AVATAR_MAX_BYTES", 5 * 1024 * 1024))
    MAX_CONTENT_LENGTH = AVATAR_MAX_BYTES + 1024 * 1024
    REDIS_URL = os.getenv("REDIS_URL", "")
    DEEZER_CACHE_BACKEND = os.getenv("DEEZER_CACHE_BACKEND", "memory").lower()
    DEEZER_CACHE_TTL_SECONDS = int(os.getenv("DEEZER_CACHE_TTL_SECONDS", 15 * 60))
    DEEZER_STALE_TTL_SECONDS = int(os.getenv("DEEZER_STALE_TTL_SECONDS", 24 * 60 * 60))
    DEEZER_CACHE_MAX_ENTRIES = int(os.getenv("DEEZER_CACHE_MAX_ENTRIES", 1000))
    DEEZER_TIMEOUT_SECONDS = float(os.getenv("DEEZER_TIMEOUT_SECONDS", 10))
    DEEZER_BREAKER_THRESHOLD = int(os.getenv("DEEZER_BREAKER_THRESHOLD", 3))
    DEEZER_BREAKER_SECONDS = int(os.getenv("DEEZER_BREAKER_SECONDS", 30))
    RATELIMIT_ENABLED = _bool_env("RATELIMIT_ENABLED", True)
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_DEFAULT = os.getenv("RATELIMIT_DEFAULT", "240 per minute")
    SECURITY_HEADERS_ENABLED = _bool_env("SECURITY_HEADERS_ENABLED", True)
    CONTENT_SECURITY_POLICY = os.getenv(
        "CONTENT_SECURITY_POLICY",
        "default-src 'self'; img-src 'self' https: data:; "
        "style-src 'self'; script-src 'self'; connect-src 'self'",
    )
    TRUSTED_PROXY_COUNT = int(os.getenv("TRUSTED_PROXY_COUNT", "0"))
    METRICS_ENABLED = _bool_env("METRICS_ENABLED", True)
    METRICS_TOKEN = os.getenv("METRICS_TOKEN", "")
    JOB_QUEUE_MODE = os.getenv("JOB_QUEUE_MODE", "sync").lower()
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


class DevelopmentConfig(Config):
    APP_ENV = "development"
    DEBUG = _bool_env("FLASK_DEBUG", True)
    JWT_SECRET_KEY = os.getenv(
        "JWT_SECRET_KEY", "development-only-secret-change-before-production"
    )


class ProductionConfig(Config):
    APP_ENV = "production"
    DEBUG = False
    JWT_COOKIE_SECURE = True


class TestingConfig(Config):
    APP_ENV = "testing"
    TESTING = True
    JWT_SECRET_KEY = "testing-secret-that-is-never-used-in-production"  # nosec B105
    RATELIMIT_ENABLED = False
    METRICS_ENABLED = True


CONFIGS = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "testing": TestingConfig,
}


def configured_class():
    environment = os.getenv("APP_ENV", "development").lower()
    return CONFIGS.get(environment, DevelopmentConfig)


def validate_production_config(app):
    if app.config.get("APP_ENV") != "production":
        return
    secret = app.config.get("JWT_SECRET_KEY", "")
    if len(secret) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters in production.")
    if "root:" in app.config["SQLALCHEMY_DATABASE_URI"].lower():
        raise RuntimeError("Production must use a least-privileged database user, not root.")
    if app.config.get("AVATAR_STORAGE_BACKEND") == "s3" and not app.config.get("S3_BUCKET"):
        raise RuntimeError("S3_BUCKET is required when AVATAR_STORAGE_BACKEND=s3.")
    if app.config.get("DEEZER_CACHE_BACKEND") == "redis" and not app.config.get("REDIS_URL"):
        raise RuntimeError("REDIS_URL is required when DEEZER_CACHE_BACKEND=redis.")
    if app.config.get("JOB_QUEUE_MODE") == "rq" and not app.config.get("REDIS_URL"):
        raise RuntimeError("REDIS_URL is required when JOB_QUEUE_MODE=rq.")
    if app.config.get("METRICS_ENABLED") and not app.config.get("METRICS_TOKEN"):
        raise RuntimeError("METRICS_TOKEN is required when metrics are enabled in production.")
