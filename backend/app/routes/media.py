from pathlib import Path
import re

from flask import Blueprint, current_app, send_from_directory

bp = Blueprint("media", __name__, url_prefix="/api/avatars")


@bp.get("/<filename>")
def avatar(filename):
    if not re.fullmatch(r"[0-9a-f]{32}\.webp", filename):
        return {"error": "Avatar not found."}, 404
    return send_from_directory(Path(current_app.config["AVATAR_UPLOAD_FOLDER"]), filename)
