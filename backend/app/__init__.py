from flask import Flask, g
from werkzeug.exceptions import RequestEntityTooLarge
from .config import Config
from .deezer import DeezerError
from .extensions import db, jwt, migrate

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    db.init_app(app)
    jwt.init_app(app)
    migrate.init_app(app, db)

    from .routes import albums, artists, auth, feed, home, media, reviews, users

    for module in (auth, albums, artists, reviews, users, home, feed, media):
        app.register_blueprint(module.bp)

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

    @app.after_request
    def expose_deezer_cache_status(response):
        status = getattr(g, "deezer_cache_status", None)
        if status:
            response.headers["X-Deezer-Cache"] = status
        return response

    return app
