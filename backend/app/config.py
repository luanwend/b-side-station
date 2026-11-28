import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


class Config:
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "mysql+pymysql://root:password@localhost:3306/album_review?charset=utf8mb4",
    )
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "dev-secret-please-change-me-in-the-env-file")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(days=7)
    AVATAR_UPLOAD_FOLDER = os.getenv(
        "AVATAR_UPLOAD_FOLDER",
        str(Path(__file__).resolve().parents[1] / "instance" / "uploads" / "avatars"),
    )
    AVATAR_MAX_BYTES = int(os.getenv("AVATAR_MAX_BYTES", 5 * 1024 * 1024))
    MAX_CONTENT_LENGTH = AVATAR_MAX_BYTES + 1024 * 1024
    DEEZER_CACHE_TTL_SECONDS = int(os.getenv("DEEZER_CACHE_TTL_SECONDS", 15 * 60))
    DEEZER_STALE_TTL_SECONDS = int(os.getenv("DEEZER_STALE_TTL_SECONDS", 24 * 60 * 60))
    DEEZER_CACHE_MAX_ENTRIES = int(os.getenv("DEEZER_CACHE_MAX_ENTRIES", 1000))
    DEEZER_TIMEOUT_SECONDS = float(os.getenv("DEEZER_TIMEOUT_SECONDS", 10))
    DEEZER_BREAKER_THRESHOLD = int(os.getenv("DEEZER_BREAKER_THRESHOLD", 3))
    DEEZER_BREAKER_SECONDS = int(os.getenv("DEEZER_BREAKER_SECONDS", 30))
