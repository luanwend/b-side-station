import hashlib
import re
import uuid
from datetime import timedelta

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_jwt,
    get_jwt_identity,
    jwt_required,
    set_refresh_cookies,
    unset_jwt_cookies,
)
from sqlalchemy.exc import IntegrityError

from ..extensions import db, limiter
from ..models import User, UserSession, utcnow
from ..utils import current_user_id


bp = Blueprint("auth", __name__, url_prefix="/api/auth")
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _jti_hash(jti):
    return hashlib.sha256(jti.encode()).hexdigest()


def _tokens(user, session):
    claims = {"sid": session.id}
    refresh_token = create_refresh_token(identity=str(user.id), additional_claims=claims)
    access_token = create_access_token(identity=str(user.id), additional_claims=claims)
    session.refresh_jti_hash = _jti_hash(decode_token(refresh_token)["jti"])
    return access_token, refresh_token


def _session_for(user):
    refresh_lifetime = current_app.config.get(
        "JWT_REFRESH_TOKEN_EXPIRES", timedelta(days=30)
    )
    return UserSession(
        id=uuid.uuid4().hex,
        user_id=user.id,
        refresh_jti_hash="pending-" + uuid.uuid4().hex,
        user_agent=request.user_agent.string[:255],
        expires_at=utcnow() + refresh_lifetime,
    )


def auth_response(user, status=200):
    session = _session_for(user)
    db.session.add(session)
    access_token, refresh_token = _tokens(user, session)
    db.session.commit()
    response = jsonify({"token": access_token, "user": user.to_dict(private=True)})
    response.status_code = status
    set_refresh_cookies(response, refresh_token)
    return response


@bp.post("/register")
@limiter.limit("5 per hour")
def register():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not re.fullmatch(r"[A-Za-z0-9_]{3,30}", username):
        return {"error": "Username must have 3-30 letters, numbers or underscores."}, 400
    if len(email) > 120 or not EMAIL_PATTERN.fullmatch(email):
        return {"error": "Please enter a valid email."}, 400
    if len(password) < 12:
        return {"error": "Password must have at least 12 characters."}, 400
    if len(password) > 128:
        return {"error": "Password must have at most 128 characters."}, 400
    if User.query.filter((User.username == username) | (User.email == email)).first():
        return {"error": "Username or email is already in use."}, 409

    user = User(username=username, email=email)
    user.set_password(password)
    db.session.add(user)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        return {"error": "Username or email is already in use."}, 409
    return auth_response(user, 201)


@bp.post("/login")
@limiter.limit("5 per minute")
def login():
    data = request.get_json(silent=True) or {}
    login_name = (data.get("username") or "").strip()
    password = data.get("password") or ""

    user = User.query.filter(
        (User.username == login_name) | (User.email == login_name.lower())
    ).first()
    if not user or not user.check_password(password):
        return {"error": "Invalid username or password."}, 401
    return auth_response(user)


@bp.post("/refresh")
@jwt_required(refresh=True, locations=["cookies"])
@limiter.limit("30 per minute")
def refresh():
    claims = get_jwt()
    session = db.session.get(UserSession, claims.get("sid"))
    if (
        not session
        or session.revoked_at is not None
        or session.expires_at <= utcnow()
        or session.refresh_jti_hash != _jti_hash(claims["jti"])
    ):
        response = jsonify({"error": "The session is no longer valid."})
        response.status_code = 401
        unset_jwt_cookies(response)
        return response

    user = db.session.get(User, int(get_jwt_identity()))
    if not user:
        return {"error": "User not found."}, 404
    access_token, refresh_token = _tokens(user, session)
    session.last_used_at = utcnow()
    session.expires_at = utcnow() + current_app.config.get(
        "JWT_REFRESH_TOKEN_EXPIRES", timedelta(days=30)
    )
    db.session.commit()
    response = jsonify({"token": access_token, "user": user.to_dict(private=True)})
    set_refresh_cookies(response, refresh_token)
    return response


@bp.post("/logout")
@jwt_required(refresh=True, locations=["cookies"])
def logout():
    session = db.session.get(UserSession, get_jwt().get("sid"))
    if session and session.revoked_at is None:
        session.revoked_at = utcnow()
        db.session.commit()
    response = jsonify({"logged_out": True})
    unset_jwt_cookies(response)
    return response


@bp.get("/sessions")
@jwt_required()
def sessions():
    current_id = get_jwt().get("sid")
    rows = (
        UserSession.query.filter_by(user_id=current_user_id(), revoked_at=None)
        .filter(UserSession.expires_at > utcnow())
        .order_by(UserSession.last_used_at.desc())
        .all()
    )
    return {"sessions": [item.to_dict(current_id) for item in rows]}


@bp.delete("/sessions/<session_id>")
@jwt_required()
def revoke_session(session_id):
    session = UserSession.query.filter_by(
        id=session_id, user_id=current_user_id()
    ).first()
    if not session:
        return {"error": "Session not found."}, 404
    if session.revoked_at is None:
        session.revoked_at = utcnow()
        db.session.commit()
    return {"revoked": True}


@bp.get("/me")
@jwt_required()
def me():
    user = db.session.get(User, current_user_id())
    if not user:
        return {"error": "User not found."}, 404
    return user.to_dict(private=True)


def configure_jwt_callbacks(jwt):
    @jwt.token_in_blocklist_loader
    def session_is_revoked(_header, claims):
        session_id = claims.get("sid")
        if not session_id:
            return True
        session = db.session.get(UserSession, session_id)
        if not session or session.revoked_at is not None or session.expires_at <= utcnow():
            return True
        if claims.get("type") == "refresh":
            return session.refresh_jti_hash != _jti_hash(claims["jti"])
        return False
