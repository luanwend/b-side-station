import io
import uuid

from flask import Blueprint, current_app, request
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import joinedload, selectinload
from PIL import Image, ImageOps, UnidentifiedImageError

from .. import deezer
from ..avatar_storage import backend as avatar_backend
from ..extensions import db, limiter, user_rate_limit_key
from ..jobs import delete_avatar_later
from ..notification_service import (
    create_notification,
    emit_created,
    emit_removed,
    follow_key,
    remove_notification,
)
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
    page_limit,
    paginate_keyset,
    parse_id_list,
    parse_search_cursor,
    require_login,
    search_cursor,
)
from ..services import serialize_reviews

bp = Blueprint("users", __name__, url_prefix="/api")
require_login(bp)


def profile_dict(user):
    viewer_id = current_user_id()
    favorite_albums = (
        FavoriteAlbum.query.options(selectinload(FavoriteAlbum.album))
        .filter_by(user_id=user.id)
        .order_by(FavoriteAlbum.position)
    )
    favorite_artists = FavoriteArtist.query.filter_by(user_id=user.id).order_by(FavoriteArtist.position)
    favorite_genres = FavoriteGenre.query.filter_by(user_id=user.id).order_by(FavoriteGenre.name)
    stats = db.session.execute(
        select(
            select(func.count(Review.id)).where(Review.user_id == user.id).scalar_subquery(),
            select(func.count(AlbumLike.album_id))
            .where(AlbumLike.user_id == user.id)
            .scalar_subquery(),
            select(func.count(ShelfItem.album_id))
            .where(ShelfItem.user_id == user.id)
            .scalar_subquery(),
            select(func.count(UserFollow.follower_id))
            .where(UserFollow.followed_id == user.id)
            .scalar_subquery(),
            select(func.count(UserFollow.followed_id))
            .where(UserFollow.follower_id == user.id)
            .scalar_subquery(),
        )
    ).one()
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
            "reviews": stats[0],
            "likes": stats[1],
            "shelf": stats[2],
            "followers": stats[3],
            "following": stats[4],
        },
    }


def find_user(username):
    return User.query.filter_by(username=username).first()


@bp.get("/users/search")
@limiter.limit("60 per minute", key_func=user_rate_limit_key)
def search_users():
    query_text = request.args.get("q", "").strip()
    if not query_text:
        return {"users": [], "pagination": {"next_cursor": None, "has_more": False}}
    try:
        limit = page_limit()
        after = parse_search_cursor(query_text)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    escaped = query_text.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    lowered = func.lower(User.username)
    query = User.query.filter(lowered.like(escaped + "%", escape="\\"))
    if after:
        after_name, after_id = after
        query = query.filter(
            or_(lowered > after_name, and_(lowered == after_name, User.id > after_id))
        )
    rows = query.order_by(lowered, User.id).limit(limit + 1).all()
    has_more = len(rows) > limit
    return {
        "users": [user.summary() for user in rows[:limit]],
        "pagination": {
            "next_cursor": (
                search_cursor(rows[limit - 1].username, rows[limit - 1].id, query_text)
                if has_more
                else None
            ),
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
            Review.query.options(selectinload(Review.user), selectinload(Review.album))
            .filter_by(user_id=user.id),
            Review.updated_at,
            Review.id,
            lambda item: item.updated_at,
            lambda item: item.id,
        )
    except ValueError as exc:
        return {"error": str(exc)}, 400
    viewer_id = current_user_id()
    return {
        "reviews": serialize_reviews(items, viewer_id, include_album=True),
        "pagination": pagination,
    }


@bp.get("/users/<username>/likes")
def user_likes(username):
    user = find_user(username)
    if not user:
        return {"error": "User not found."}, 404
    try:
        items, pagination = paginate_keyset(
            AlbumLike.query.options(selectinload(AlbumLike.album)).filter_by(
                user_id=user.id
            ),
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
            ShelfItem.query.options(selectinload(ShelfItem.album)).filter_by(
                user_id=user.id
            ),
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
        query = UserFollow.query.options(joinedload(UserFollow.follower)).filter_by(
            followed_id=user.id
        )
        id_column = UserFollow.follower_id
        person = lambda item: item.follower
        row_id = lambda item: item.follower_id
    else:
        query = UserFollow.query.options(joinedload(UserFollow.followed)).filter_by(
            follower_id=user.id
        )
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
@limiter.limit("60 per minute", key_func=user_rate_limit_key)
def follow(username):
    user = find_user(username)
    if not user:
        return {"error": "User not found."}, 404
    viewer_id = current_user_id()
    if user.id == viewer_id:
        return {"error": "You cannot follow yourself."}, 400
    notification = None
    if not db.session.get(UserFollow, (viewer_id, user.id)):
        db.session.add(UserFollow(follower_id=viewer_id, followed_id=user.id))
        notification = create_notification(
            recipient_id=user.id,
            actor_id=viewer_id,
            notification_type="follow",
            dedupe_key=follow_key(viewer_id),
        )
        db.session.commit()
        if notification is not None:
            emit_created(notification)
    return {"following": True}


@bp.delete("/users/<username>/follow")
def unfollow(username):
    user = find_user(username)
    if not user:
        return {"error": "User not found."}, 404
    viewer_id = current_user_id()
    UserFollow.query.filter_by(follower_id=viewer_id, followed_id=user.id).delete()
    notification_id = remove_notification(user.id, follow_key(viewer_id))
    db.session.commit()
    emit_removed(user.id, notification_id)
    return {"following": False}


@bp.put("/me/profile")
@limiter.limit("20 per hour", key_func=user_rate_limit_key)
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
    try:
        avatar_backend().delete(filename)
    except Exception:
        current_app.logger.exception("Could not remove avatar %s.", filename)


@bp.put("/me/avatar")
@limiter.limit("10 per hour", key_func=user_rate_limit_key)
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

    filename = f"{uuid.uuid4().hex}.webp"
    encoded = io.BytesIO()
    image.save(encoded, format="WEBP", quality=85, method=6)
    avatar_backend().save(filename, encoded.getvalue())

    user = db.session.get(User, current_user_id())
    previous = user.avatar_filename
    user.avatar_filename = filename
    try:
        db.session.commit()
    except Exception:
        _remove_avatar(filename)
        raise
    delete_avatar_later(previous)
    return user.to_dict(private=True)


@bp.delete("/me/avatar")
def delete_avatar():
    user = db.session.get(User, current_user_id())
    previous = user.avatar_filename
    user.avatar_filename = None
    db.session.commit()
    delete_avatar_later(previous)
    return user.to_dict(private=True)
