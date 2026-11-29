import hmac

from flask import Blueprint, Response, current_app, request
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text

from .. import deezer
from ..extensions import db


bp = Blueprint("system", __name__, url_prefix="/api")


@bp.get("/health/live")
def live():
    return {"status": "ok"}


@bp.get("/health/ready")
def ready():
    try:
        db.session.execute(text("SELECT 1"))
    except Exception:
        current_app.logger.exception("Database readiness check failed.")
        return {
            "status": "unavailable",
            "database": "unavailable",
            "deezer": deezer.health_status(),
        }, 503
    return {
        "status": "ok",
        "database": "available",
        "deezer": deezer.health_status(),
    }


@bp.get("/metrics")
def metrics():
    if not current_app.config.get("METRICS_ENABLED"):
        return {"error": "Not found."}, 404
    expected = current_app.config.get("METRICS_TOKEN", "")
    supplied = request.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if expected and not hmac.compare_digest(supplied, expected):
        return {"error": "Metrics authentication is required."}, 401
    return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)
