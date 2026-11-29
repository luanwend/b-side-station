import base64
import hashlib
import hmac
import json
from datetime import datetime

from flask import current_app, request
from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request
from sqlalchemy import and_, or_

def require_login(blueprint):
    """Make every route of the blueprint require a valid JWT."""

    @blueprint.before_request
    def check_token():
        verify_jwt_in_request()

def current_user_id():
    return int(get_jwt_identity())

def page_limit(default=20, maximum=50):
    raw = request.args.get("limit", default)
    try:
        value = int(raw)
    except (TypeError, ValueError):
        raise ValueError("limit must be an integer.") from None
    if value < 1 or value > maximum:
        raise ValueError(f"limit must be between 1 and {maximum}.")
    return value

def _pack_cursor(payload):
    raw = json.dumps(payload, separators=(",", ":")).encode()
    encoded = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    secret = current_app.config.get("PAGINATION_CURSOR_SECRET") or current_app.config["JWT_SECRET_KEY"]
    signature = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).digest()
    encoded_signature = base64.urlsafe_b64encode(signature).decode().rstrip("=")
    return encoded + "." + encoded_signature

def _unpack_cursor(value):
    try:
        encoded, encoded_signature = value.split(".", 1)
        secret = current_app.config.get("PAGINATION_CURSOR_SECRET") or current_app.config["JWT_SECRET_KEY"]
        expected = hmac.new(secret.encode(), encoded.encode(), hashlib.sha256).digest()
        supplied = base64.urlsafe_b64decode(
            encoded_signature + "=" * (-len(encoded_signature) % 4)
        )
        if not hmac.compare_digest(supplied, expected):
            raise ValueError
        padded = encoded + "=" * (-len(encoded) % 4)
        return json.loads(base64.urlsafe_b64decode(padded).decode())
    except (ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError("Invalid pagination cursor.") from None

def offset_cursor(offset):
    return _pack_cursor({"offset": offset})

def parse_offset_cursor():
    value = request.args.get("cursor")
    if not value:
        return 0
    payload = _unpack_cursor(value)
    if not isinstance(payload, dict) or not isinstance(payload.get("offset"), int) or payload["offset"] < 0:
        raise ValueError("Invalid pagination cursor.")
    return payload["offset"]


def search_cursor(username, row_id, query):
    return _pack_cursor(
        {"username": username.lower(), "id": int(row_id), "query": query.lower()}
    )


def parse_search_cursor(query):
    value = request.args.get("cursor")
    if not value:
        return None
    payload = _unpack_cursor(value)
    if (
        not isinstance(payload, dict)
        or not isinstance(payload.get("username"), str)
        or not isinstance(payload.get("id"), int)
        or payload.get("query") != query.lower()
    ):
        raise ValueError("Invalid pagination cursor.")
    return payload["username"], payload["id"]

def keyset_cursor(timestamp, row_id):
    return _pack_cursor({"at": timestamp.isoformat(), "id": int(row_id)})

def parse_keyset_cursor():
    value = request.args.get("cursor")
    if not value:
        return None
    payload = _unpack_cursor(value)
    try:
        return datetime.fromisoformat(payload["at"]), int(payload["id"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("Invalid pagination cursor.") from None

def paginate_keyset(query, timestamp_column, id_column, row_timestamp, row_id):
    """Apply descending keyset pagination and return rows plus response metadata."""
    limit = page_limit()
    cursor = parse_keyset_cursor()
    if cursor:
        at, item_id = cursor
        query = query.filter(
            or_(timestamp_column < at, and_(timestamp_column == at, id_column < item_id))
        )
    rows = query.order_by(timestamp_column.desc(), id_column.desc()).limit(limit + 1).all()
    has_more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = keyset_cursor(row_timestamp(rows[-1]), row_id(rows[-1])) if has_more and rows else None
    return rows, {"next_cursor": next_cursor, "has_more": has_more}

def parse_id_list(values, limit, label):
    if values is None:
        return []
    try:
        ids = list(dict.fromkeys(int(value) for value in values))
    except (TypeError, ValueError):
        raise ValueError(f"Favorite {label} must be a list of ids.") from None
    if len(ids) > limit:
        raise ValueError(f"You can pick up to {limit} favorite {label}.")
    return ids
