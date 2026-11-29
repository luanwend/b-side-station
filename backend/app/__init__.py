import logging

from flask import Flask, g, request
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.exceptions import BadRequest, HTTPException, RequestEntityTooLarge
from werkzeug.middleware.proxy_fix import ProxyFix

from .config import configured_class, validate_production_config
from .deezer import DeezerError
from .extensions import db, jwt, limiter, migrate, socketio
from .observability import configure_logging, finish_request, start_request


def create_app(config_class=None):
    app = Flask(__name__)
    app.config.from_object(config_class or configured_class())
    validate_production_config(app)

    proxy_count = app.config.get("TRUSTED_PROXY_COUNT", 0)
    if proxy_count:
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=proxy_count,
            x_proto=proxy_count,
            x_host=proxy_count,
            x_port=proxy_count,
        )

    configure_logging(app)
    db.init_app(app)
    jwt.init_app(app)
    migrate.init_app(app, db)
    limiter.init_app(app)
    socketio.init_app(app, message_queue=app.config.get("REDIS_URL") or None)

    from . import realtime  # noqa: F401
    from .routes import albums, artists, auth, feed, home, media, notifications, reviews, system, users
    auth.configure_jwt_callbacks(jwt)
    realtime.register_handlers()

    for module in (
        auth,
        albums,
        artists,
        reviews,
        users,
        home,
        feed,
        media,
        notifications,
        system,
    ):
        app.register_blueprint(module.bp)

    app.before_request(start_request)

    @app.before_request
    def validate_content_type():
        if request.method not in {"POST", "PUT", "PATCH"} or not request.content_length:
            return None
        if request.is_json or request.mimetype == "multipart/form-data":
            return None
        return {
            "error": "Content-Type must be application/json or multipart/form-data.",
            "code": "unsupported_media_type",
        }, 415

    @app.errorhandler(DeezerError)
    def handle_deezer_error(error):
        if error.not_found:
            return {"error": str(error), "code": "deezer_not_found"}, 404
        response = app.json.response(
            {"error": str(error), "code": "deezer_unavailable", "retryable": True}
        )
        response.status_code = 503
        response.headers["Retry-After"] = str(app.config["DEEZER_BREAKER_SECONDS"])
        return response

    @app.errorhandler(RequestEntityTooLarge)
    def handle_large_upload(_error):
        return {"error": "The uploaded file is too large."}, 413

    @app.errorhandler(BadRequest)
    def handle_bad_request(_error):
        return {"error": "The request body is invalid.", "code": "bad_request"}, 400

    @app.errorhandler(SQLAlchemyError)
    def handle_database_error(error):
        db.session.rollback()
        app.logger.exception("Database operation failed.", exc_info=error)
        return {"error": "The request could not be completed.", "code": "database_error"}, 500

    @app.errorhandler(Exception)
    def handle_unexpected_error(error):
        if isinstance(error, HTTPException):
            return {
                "error": error.description,
                "code": error.name.lower().replace(" ", "_"),
            }, error.code
        app.logger.exception("Unexpected request failure.", exc_info=error)
        return {"error": "An unexpected error occurred.", "code": "internal_error"}, 500

    @app.after_request
    def finalize_response(response):
        status = getattr(g, "deezer_cache_status", None)
        if status:
            response.headers["X-Deezer-Cache"] = status
        if app.config.get("SECURITY_HEADERS_ENABLED"):
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault("X-Frame-Options", "DENY")
            response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
            response.headers.setdefault(
                "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
            )
            response.headers.setdefault(
                "Content-Security-Policy",
                app.config.get(
                    "CONTENT_SECURITY_POLICY",
                    "default-src 'self'; img-src 'self' https: data:; "
                    "style-src 'self'; script-src 'self'; connect-src 'self'",
                ),
            )
            if app.config.get("APP_ENV") == "production":
                response.headers.setdefault(
                    "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
                )
        if request.path.startswith("/api/auth"):
            response.headers.setdefault("Cache-Control", "no-store")
        finish_request(response)
        return response

    return app
