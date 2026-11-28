import io
import os
import uuid
from pathlib import Path

from flask import Blueprint, current_app, request
from PIL import Image, ImageOps, UnidentifiedImageError

from .. import deezer
from ..extensions import db
from ..models import (
    AlbumLike,
    FavoriteAlbum,
    FavoriteArtist,
    FavoriteGenre,
    Review,
    ShelfItem,
    User,
    UserFollow,
)
from ..services import get_or_create_album
from ..utils import (
    current_user_id,
    offset_cursor,
    page_limit,
    paginate_keyset,
    parse_id_list,
    parse_offset_cursor,
    require_login,
)

bp = Blueprint("users", __name__, url_prefix="/api")
require_login(bp)


def profile_dict(user):
    viewer_id = current_user_id()
    favorite_albums = FavoriteAlbum.query.filter_by(user_id=user.id).order_by(FavoriteAlbum.position)
    favorite_artists = FavoriteArtist.query.filter_by(user_id=user.id).order_by(FavoriteArtist.position)
    favorite_genres = FavoriteGenre.query.filter_by(user_id=user.id).order_by(FavoriteGenre.name)
    return {
        **user.to_dict(),
        "is_me": user.id == viewer_id,
        "is_following": db.session.get(UserFollow, (viewer_id, user.id)) is not None,
        "favorites": {
            "albums": [favorite.album.to_dict() for favorite in favorite_albums],
            "artists": [favorite.to_dict() for favorite in favorite_artists],
            "genres": [favorite.to_dict() for favorite in favorite_genres],
        },
        "stats": {
            "reviews": Review.query.filter_by(user_id=user.id).count(),
            "likes": AlbumLike.query.filter_by(user_id=user.id).count(),
            "shelf": ShelfItem.query.filter_by(user_id=user.id).count(),
            "followers": UserFollow.query.filter_by(followed_id=user.id).count(),
            "following": UserFollow.query.filter_by(follower_id=user.id).count(),
        },
    }


def find_user(username):
    return User.query.filter_by(username=username).first()


@bp.get("/users/search")
def search_users():
    query_text = request.args.get("q", "").strip()
    if not query_text:
        return {"users": [], "pagination": {"next_cursor": None, "has_more": False}}
    try:
        limit = page_limit()
        offset = parse_offset_cursor()
    except ValueError as exc:
        return {"error": str(exc)}, 400
    rows = (
        User.query.filter(User.username.ilike(f"%{query_text}%"))
        .order_by(User.username, User.id)
        .offset(offset)
        .limit(limit + 1)
        .all()
    )
    has_more = len(rows) > limit
    return {
        "users": [user.summary() for user in rows[:limit]],
        "pagination": {
            "next_cursor": offset_cursor(offset + limit) if has_more else None,
            "has_more": has_more,
        },
    }


@bp.get("/users/<username>")
def profile(username):
    user = find_user(username)
    if not user:
        return {"error": "User not found."}, 404
    return profile_dict(user)


@bp.get("/users/<username>/reviews")
def user_reviews(username):
    user = find_user(username)
    if not user:
        return {"error": "User not found."}, 404
    try:
        items, pagination = paginate_keyset(
            Review.query.filter_by(user_id=user.id),
            Review.updated_at,
            Review.id,
            lambda item: item.updated_at,
            lambda item: item.id,
        )
    except ValueError as exc:
        return {"error": str(exc)}, 400
    viewer_id = current_user_id()
    return {
        "reviews": [review.to_dict(viewer_id, include_album=True) for review in items],
        "pagination": pagination,
    }


@bp.get("/users/<username>/likes")
def user_likes(username):
    user = find_user(username)
    if not user:
        return {"error": "User not found."}, 404
    try:
        items, pagination = paginate_keyset(
            AlbumLike.query.filter_by(user_id=user.id),
            AlbumLike.created_at,
            AlbumLike.album_id,
            lambda item: item.created_at,
            lambda item: item.album_id,
        )
    except ValueError as exc:
        return {"error": str(exc)}, 400
    return {"albums": [item.album.to_dict() for item in items], "pagination": pagination}


@bp.get("/users/<username>/shelf")
def user_shelf(username):
    user = find_user(username)
    if not user:
        return {"error": "User not found."}, 404
    try:
        items, pagination = paginate_keyset(
            ShelfItem.query.filter_by(user_id=user.id),
            ShelfItem.created_at,
            ShelfItem.album_id,
            lambda item: item.created_at,
            lambda item: item.album_id,
        )
    except ValueError as exc:
        return {"error": str(exc)}, 400
    return {"albums": [item.album.to_dict() for item in items], "pagination": pagination}


def follow_list(username, followers):
    user = find_user(username)
    if not user:
        return {"error": "User not found."}, 404
    if followers:
        query = UserFollow.query.filter_by(followed_id=user.id)
        id_column = UserFollow.follower_id
        person = lambda item: item.follower
        row_id = lambda item: item.follower_id
    else:
        query = UserFollow.query.filter_by(follower_id=user.id)
        id_column = UserFollow.followed_id
        person = lambda item: item.followed
        row_id = lambda item: item.followed_id
    try:
        items, pagination = paginate_keyset(
            query,
            UserFollow.created_at,
            id_column,
            lambda item: item.created_at,
            row_id,
        )
    except ValueError as exc:
        return {"error": str(exc)}, 400
    return {"users": [person(item).summary() for item in items], "pagination": pagination}


@bp.get("/users/<username>/followers")
def followers(username):
    return follow_list(username, True)


@bp.get("/users/<username>/following")
def following(username):
    return follow_list(username, False)


@bp.post("/users/<username>/follow")
def follow(username):
    user = find_user(username)
    if not user:
        return {"error": "User not found."}, 404
    viewer_id = current_user_id()
    if user.id == viewer_id:
        return {"error": "You cannot follow yourself."}, 400
    if not db.session.get(UserFollow, (viewer_id, user.id)):
        db.session.add(UserFollow(follower_id=viewer_id, followed_id=user.id))
        db.session.commit()
    return {"following": True}


@bp.delete("/users/<username>/follow")
def unfollow(username):
    user = find_user(username)
    if not user:
        return {"error": "User not found."}, 404
    UserFollow.query.filter_by(follower_id=current_user_id(), followed_id=user.id).delete()
    db.session.commit()
    return {"following": False}


@bp.put("/me/profile")
def update_profile():
    """Update the bio and replace the favorite albums, artists and genres (max 5 each)."""
    user = db.session.get(User, current_user_id())
    data = request.get_json(silent=True) or {}

    try:
        album_ids = parse_id_list(data.get("favorite_album_ids"), 5, "albums")
        artist_ids = parse_id_list(data.get("favorite_artist_ids"), 5, "artists")
        genre_ids = parse_id_list(data.get("favorite_genre_ids"), 5, "genres")
    except ValueError as exc:
        return {"error": str(exc)}, 400

    current_artists = {
        item.artist_id: item for item in FavoriteArtist.query.filter_by(user_id=user.id)
    }
    current_genres = {
        item.genre_id: item.name for item in FavoriteGenre.query.filter_by(user_id=user.id)
    }
    genre_names = {genre_id: current_genres[genre_id] for genre_id in genre_ids if genre_id in current_genres}
    missing_genres = [genre_id for genre_id in genre_ids if genre_id not in genre_names]
    if missing_genres:
        remote_genres = {genre["id"]: genre["name"] for genre in deezer.get_genres()}
        unknown = [genre_id for genre_id in missing_genres if genre_id not in remote_genres]
        if unknown:
            return {"error": f"Unknown genre id: {unknown[0]}."}, 400
        genre_names.update({genre_id: remote_genres[genre_id] for genre_id in missing_genres})

    albums = [get_or_create_album(album_id) for album_id in album_ids]
    artists = []
    for artist_id in artist_ids:
        existing = current_artists.get(artist_id)
        artists.append(
            {"id": existing.artist_id, "name": existing.name, "picture": existing.picture_url}
            if existing
            else deezer.get_artist(artist_id)
        )
    user.bio = (data.get("bio") or "").strip()[:500]

    FavoriteAlbum.query.filter_by(user_id=user.id).delete()
    FavoriteArtist.query.filter_by(user_id=user.id).delete()
    FavoriteGenre.query.filter_by(user_id=user.id).delete()

    for position, album in enumerate(albums, start=1):
        db.session.add(FavoriteAlbum(user_id=user.id, album_id=album.id, position=position))
    for position, artist in enumerate(artists, start=1):
        db.session.add(
            FavoriteArtist(
                user_id=user.id,
                artist_id=artist["id"],
                name=artist["name"],
                picture_url=artist["picture"],
                position=position,
            )
        )
    for genre_id in genre_ids:
        db.session.add(FavoriteGenre(user_id=user.id, genre_id=genre_id, name=genre_names[genre_id]))

    db.session.commit()
    return profile_dict(user)


def _remove_avatar(filename):
    if not filename:
        return
    path = Path(current_app.config["AVATAR_UPLOAD_FOLDER"]) / filename
    try:
        path.unlink()
    except OSError:
        # A concurrent response can briefly keep the old image open on Windows.
        pass


@bp.put("/me/avatar")
def update_avatar():
    uploaded = request.files.get("avatar")
    if not uploaded or not uploaded.filename:
        return {"error": "Choose an image to upload."}, 400

    maximum = current_app.config["AVATAR_MAX_BYTES"]
    raw = uploaded.stream.read(maximum + 1)
    if len(raw) > maximum:
        return {"error": "Profile pictures can be at most 5 MB."}, 413

    try:
        with Image.open(io.BytesIO(raw)) as source:
            if source.format not in {"JPEG", "PNG", "WEBP"}:
                return {"error": "Use a JPEG, PNG or WebP image."}, 400
            if source.width * source.height > 40_000_000:
                return {"error": "The image dimensions are too large."}, 400
            image = ImageOps.exif_transpose(source).convert("RGB")
            image = ImageOps.fit(image, (512, 512), Image.Resampling.LANCZOS)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return {"error": "The uploaded file is not a valid image."}, 400

    folder = Path(current_app.config["AVATAR_UPLOAD_FOLDER"])
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.webp"
    temporary = folder / f".{filename}.tmp"
    destination = folder / filename
    image.save(temporary, format="WEBP", quality=85, method=6)
    os.replace(temporary, destination)

    user = db.session.get(User, current_user_id())
    previous = user.avatar_filename
    user.avatar_filename = filename
    try:
        db.session.commit()
    except Exception:
        _remove_avatar(filename)
        raise
    _remove_avatar(previous)
    return user.to_dict(private=True)


@bp.delete("/me/avatar")
def delete_avatar():
    user = db.session.get(User, current_user_id())
    previous = user.avatar_filename
    user.avatar_filename = None
    db.session.commit()
    _remove_avatar(previous)
    return user.to_dict(private=True)
