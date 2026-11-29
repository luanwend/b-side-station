import pytest

from app import create_app
from app.extensions import db
from app.models import UserSession
from conftest import register


def csrf_header(client):
    cookie = client.get_cookie("csrf_refresh_token")
    assert cookie is not None
    return {"X-CSRF-TOKEN": cookie.value}


def test_refresh_rotation_and_logout_revocation(client, app):
    registered = register(client, "session_user")
    first_token = registered["token"]

    refreshed = client.post("/api/auth/refresh", json={}, headers=csrf_header(client))
    assert refreshed.status_code == 200
    assert refreshed.get_json()["token"] != first_token

    sessions = client.get(
        "/api/auth/sessions",
        headers={"Authorization": "Bearer " + refreshed.get_json()["token"]},
    )
    assert sessions.status_code == 200
    assert len(sessions.get_json()["sessions"]) == 1

    logged_out = client.post("/api/auth/logout", json={}, headers=csrf_header(client))
    assert logged_out.status_code == 200
    with app.app_context():
        assert UserSession.query.filter(UserSession.revoked_at.isnot(None)).count() == 1

    assert client.post("/api/auth/refresh", json={}).status_code in {401, 422}


def test_password_policy_and_security_headers(client):
    response = client.post(
        "/api/auth/register",
        json={
            "username": "shortpass",
            "email": "short@example.com",
            "password": "too-short",
        },
    )
    assert response.status_code == 400
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"


def test_health_and_metrics(client):
    live = client.get("/api/health/live")
    assert live.status_code == 200
    assert live.get_json()["status"] == "ok"

    ready = client.get("/api/health/ready")
    assert ready.status_code == 200
    assert ready.get_json()["database"] == "available"

    metrics = client.get("/api/metrics")
    assert metrics.status_code == 200
    assert b"bside_http_requests_total" in metrics.data


def test_insecure_production_configuration_fails_fast():
    class InsecureProductionConfig:
        APP_ENV = "production"
        SQLALCHEMY_DATABASE_URI = "mysql+pymysql://root:password@localhost/app"
        JWT_SECRET_KEY = "short"

    with pytest.raises(RuntimeError):
        create_app(InsecureProductionConfig)
