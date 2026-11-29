import re

from flask import Blueprint

from ..avatar_storage import backend
bp = Blueprint("media", __name__, url_prefix="/api/avatars")


@bp.get("/<filename>")
def avatar(filename):
    if not re.fullmatch(r"[0-9a-f]{32}\.webp", filename):
        return {"error": "Avatar not found."}, 404
    return backend().response(filename)
