import pytest

from app import create_app
from app import deezer
from app.extensions import db


@pytest.fixture()
def app(tmp_path):
    class TestConfig:
        TESTING = True
        SQLALCHEMY_DATABASE_URI = "sqlite://"
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        JWT_SECRET_KEY = "test-secret-that-is-at-least-32-bytes-long"
        PAGINATION_CURSOR_SECRET = "test-cursor-secret-that-is-at-least-32-bytes"
        JWT_TOKEN_LOCATION = ["headers", "cookies"]
        JWT_COOKIE_CSRF_PROTECT = True
        JWT_COOKIE_SECURE = False
        JWT_COOKIE_SAMESITE = "Strict"
        RATELIMIT_ENABLED = False
        METRICS_ENABLED = True
        SECURITY_HEADERS_ENABLED = True
        AVATAR_UPLOAD_FOLDER = str(tmp_path / "avatars")
        AVATAR_MAX_BYTES = 5 * 1024 * 1024
        MAX_CONTENT_LENGTH = 6 * 1024 * 1024
        DEEZER_CACHE_TTL_SECONDS = 900
        DEEZER_STALE_TTL_SECONDS = 86400
        DEEZER_CACHE_MAX_ENTRIES = 1000
        DEEZER_TIMEOUT_SECONDS = 1
        DEEZER_BREAKER_THRESHOLD = 3
        DEEZER_BREAKER_SECONDS = 30

    application = create_app(TestConfig)
    with application.app_context():
        db.create_all()
    deezer.reset_runtime_state()
    yield application
    deezer.reset_runtime_state()
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def register(client, username):
    response = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "email": f"{username}@example.com",
            "password": "correct horse battery staple",
        },
    )
    assert response.status_code == 201
    return response.get_json()


@pytest.fixture()
def auth(client):
    data = register(client, "viewer")
    return {"Authorization": f"Bearer {data['token']}"}
