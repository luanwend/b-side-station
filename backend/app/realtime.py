import logging
import time

from flask import current_app, request
from flask_jwt_extended import decode_token
from flask_socketio import join_room

from .extensions import socketio
from .models import UserSession, utcnow
from .notification_service import NAMESPACE, session_room, user_room


logger = logging.getLogger(__name__)


def _active_session(claims):
    if claims.get("type") != "access" or not claims.get("sid"):
        return None
    session = db_session_get(UserSession, claims["sid"])
    if (
        session is None
        or session.revoked_at is not None
        or session.expires_at <= utcnow()
        or session.user_id != int(claims["sub"])
    ):
        return None
    return session


def db_session_get(model, key):
    # Kept behind a small function to make the handshake straightforward to test.
    from .extensions import db

    return db.session.get(model, key)


def _disconnect_at_expiry(socket_id, delay):
    socketio.sleep(max(0, delay))
    try:
        socketio.server.disconnect(socket_id, namespace=NAMESPACE)
    except Exception:
        logger.debug(
            "Could not disconnect expired socket %s; it may already be closed.",
            socket_id,
            exc_info=True,
        )


def connect(auth):
    token = auth.get("token") if isinstance(auth, dict) else None
    if not token:
        return False
    try:
        claims = decode_token(token)
        session = _active_session(claims)
    except (TypeError, ValueError, KeyError):
        return False
    except Exception:
        return False
    if session is None:
        return False

    join_room(user_room(session.user_id))
    join_room(session_room(session.id))
    if not current_app.testing:
        delay = max(0, claims["exp"] - time.time())
        socketio.start_background_task(_disconnect_at_expiry, request.sid, delay)
    return True


def register_handlers():
    # create_app() is called repeatedly by tests and WSGI factories; registering
    # after init_app keeps the handler attached to the current Socket.IO server.
    socketio.on_event("connect", connect, namespace=NAMESPACE)
