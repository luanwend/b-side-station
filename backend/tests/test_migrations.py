from pathlib import Path

from flask_migrate import upgrade
from sqlalchemy import inspect, text

from app import create_app
from app.extensions import db
from init_db import apply_migrations


def test_migrations_create_current_schema(tmp_path):
    database = tmp_path / "migration.db"

    class MigrationConfig:
        SQLALCHEMY_DATABASE_URI = "sqlite:///" + database.as_posix()
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        JWT_SECRET_KEY = "migration-test-secret-at-least-32-bytes"
        RATELIMIT_ENABLED = False
        AVATAR_UPLOAD_FOLDER = str(tmp_path / "avatars")
        AVATAR_MAX_BYTES = 5 * 1024 * 1024
        MAX_CONTENT_LENGTH = 6 * 1024 * 1024
        DEEZER_CACHE_TTL_SECONDS = 900
        DEEZER_STALE_TTL_SECONDS = 86400
        DEEZER_CACHE_MAX_ENTRIES = 1000
        DEEZER_TIMEOUT_SECONDS = 1
        DEEZER_BREAKER_THRESHOLD = 3
        DEEZER_BREAKER_SECONDS = 30

    app = create_app(MigrationConfig)
    directory = str(Path(__file__).resolve().parents[1] / "migrations")
    with app.app_context():
        upgrade(directory=directory)
        inspector = inspect(db.engine)
        assert "user_follows" in inspector.get_table_names()
        assert "user_sessions" in inspector.get_table_names()
        assert "notifications" in inspector.get_table_names()
        assert "avatar_filename" in {column["name"] for column in inspector.get_columns("users")}


def test_legacy_database_is_stamped_and_upgraded_without_data_loss(tmp_path):
    database = tmp_path / "legacy.db"

    class LegacyConfig:
        SQLALCHEMY_DATABASE_URI = "sqlite:///" + database.as_posix()
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        JWT_SECRET_KEY = "migration-test-secret-at-least-32-bytes"
        RATELIMIT_ENABLED = False
        AVATAR_UPLOAD_FOLDER = str(tmp_path / "avatars")
        AVATAR_MAX_BYTES = 5 * 1024 * 1024
        MAX_CONTENT_LENGTH = 6 * 1024 * 1024
        DEEZER_CACHE_TTL_SECONDS = 900
        DEEZER_STALE_TTL_SECONDS = 86400
        DEEZER_CACHE_MAX_ENTRIES = 1000
        DEEZER_TIMEOUT_SECONDS = 1
        DEEZER_BREAKER_THRESHOLD = 3
        DEEZER_BREAKER_SECONDS = 30

    app = create_app(LegacyConfig)
    directory = str(Path(__file__).resolve().parents[1] / "migrations")
    with app.app_context():
        upgrade(directory=directory, revision="0001_legacy")
        db.session.execute(text("INSERT INTO users (username, email, password_hash, bio, created_at) VALUES ('legacy', 'legacy@example.com', 'hash', '', CURRENT_TIMESTAMP)"))
        db.session.execute(text("DROP TABLE alembic_version"))
        db.session.commit()

    apply_migrations(app)
    with app.app_context():
        assert db.session.execute(text("SELECT username FROM users")).scalar_one() == "legacy"
        inspector = inspect(db.engine)
        assert "user_follows" in inspector.get_table_names()
        assert "user_sessions" in inspector.get_table_names()
        assert "notifications" in inspector.get_table_names()
        assert "avatar_filename" in {column["name"] for column in inspector.get_columns("users")}
