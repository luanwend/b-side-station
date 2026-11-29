from flask import request
from flask_jwt_extended import JWTManager, get_jwt_identity
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_migrate import Migrate
from flask_socketio import SocketIO
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
jwt = JWTManager()
migrate = Migrate()
socketio = SocketIO(async_mode="threading")


def rate_limit_key():
    # Authentication routes are anonymous, while protected routes also get a
    # per-user key through explicit decorators where needed.
    return get_remote_address() or request.remote_addr or "unknown"


def user_rate_limit_key():
    try:
        identity = get_jwt_identity()
    except RuntimeError:
        identity = None
    return "user:" + str(identity) if identity else "ip:" + rate_limit_key()


limiter = Limiter(key_func=rate_limit_key)
