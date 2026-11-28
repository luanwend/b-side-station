from flask import Blueprint, request
from .. import deezer
from ..utils import offset_cursor, page_limit, parse_offset_cursor, require_login

bp = Blueprint("artists", __name__, url_prefix="/api")
require_login(bp)

@bp.get("/artists/search")
def search():
    query = request.args.get("q", "").strip()
    if not query:
        return {"artists": [], "pagination": {"next_cursor": None, "has_more": False}}
    try:
        limit = page_limit()
        index = parse_offset_cursor()
    except ValueError as exc:
        return {"error": str(exc)}, 400
    artists = deezer.search_artists(query, limit=limit + 1, index=index)
    has_more = len(artists) > limit
    return {
        "artists": artists[:limit],
        "pagination": {
            "next_cursor": offset_cursor(index + limit) if has_more else None,
            "has_more": has_more,
        },
    }

@bp.get("/artists/<int:artist_id>")
def detail(artist_id):
    try:
        limit = page_limit(default=24)
        index = parse_offset_cursor()
    except ValueError as exc:
        return {"error": str(exc)}, 400
    artist = deezer.get_artist(artist_id)
    albums = deezer.get_artist_albums(artist_id, artist, limit=limit + 1, index=index)
    albums = [album for album in albums if album["record_type"] != "single"]
    has_more = len(albums) > limit
    artist["albums"] = albums[:limit]
    artist["pagination"] = {
        "next_cursor": offset_cursor(index + limit) if has_more else None,
        "has_more": has_more,
    }
    return artist

@bp.get("/genres")
def genres():
    return {"genres": deezer.get_genres()}
