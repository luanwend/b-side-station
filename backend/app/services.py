from . import deezer
from .extensions import db
from .models import (
    Album,
    AlbumLike,
    FavoriteAlbum,
    FavoriteArtist,
    FavoriteGenre,
    Reply,
    Review,
    ReviewLike,
    ShelfItem,
)
from sqlalchemy import func

SECTION_SIZE = 12


def serialize_reviews(reviews, viewer_id=None, include_album=False):
    """Serialize reviews with three aggregate queries instead of loading collections."""
    rows = list(reviews)
    ids = [review.id for review in rows]
    if not ids:
        return []

    like_counts = dict(
        db.session.query(ReviewLike.review_id, func.count(ReviewLike.user_id))
        .filter(ReviewLike.review_id.in_(ids))
        .group_by(ReviewLike.review_id)
        .all()
    )
    reply_counts = dict(
        db.session.query(Reply.review_id, func.count(Reply.id))
        .filter(Reply.review_id.in_(ids))
        .group_by(Reply.review_id)
        .all()
    )
    liked_ids = set()
    if viewer_id is not None:
        liked_ids = {
            row.review_id
            for row in db.session.query(ReviewLike.review_id)
            .filter(
                ReviewLike.review_id.in_(ids),
                ReviewLike.user_id == viewer_id,
            )
            .all()
        }

    return [
        review.to_dict(
            viewer_id,
            include_album=include_album,
            like_count=like_counts.get(review.id, 0),
            liked_by_me=review.id in liked_ids,
            reply_count=reply_counts.get(review.id, 0),
        )
        for review in rows
    ]

def get_or_create_album(album_id):
    """Return the local copy of a Deezer album, fetching and saving it the first time."""
    album = db.session.get(Album, album_id)
    if album:
        return album

    data = deezer.get_album(album_id)
    genre = data["genres"][0] if data["genres"] else None
    album = Album(
        id=data["id"],
        title=data["title"],
        artist_id=data["artist"]["id"],
        artist_name=data["artist"]["name"],
        cover_url=data["cover"],
        genre_id=genre["id"] if genre else None,
        genre_name=genre["name"] if genre else None,
        release_date=data["release_date"],
    )
    db.session.add(album)
    return album

def build_recommendations(user_id):
    """Album rows for the home page, based on the user's favorite artists and genres."""
    # Skip albums the user already knows about.
    seen = set()
    for model in (Review, AlbumLike, ShelfItem, FavoriteAlbum):
        rows = db.session.query(model.album_id).filter(model.user_id == user_id)
        seen.update(row.album_id for row in rows)

    sections = []
    degraded = False

    def add_section(title, albums):
        picked = []
        for album in albums:
            if album["id"] in seen:
                continue
            seen.add(album["id"])  # also avoids repeating an album in two rows
            picked.append(album)
            if len(picked) == SECTION_SIZE:
                break
        if picked:
            sections.append({"title": title, "albums": picked})

    artists = FavoriteArtist.query.filter_by(user_id=user_id).order_by(FavoriteArtist.position)
    for artist in artists:
        try:
            albums = deezer.get_artist_albums(artist.artist_id, {"id": artist.artist_id, "name": artist.name})
        except deezer.DeezerError:
            degraded = True
            continue
        add_section(f"More from {artist.name}", [a for a in albums if a["record_type"] == "album"])

        related_albums = []
        try:
            related = deezer.get_related_artists(artist.artist_id, limit=3)
            for related_artist in related:
                albums = deezer.get_artist_albums(
                    related_artist["id"],
                    {"id": related_artist["id"], "name": related_artist["name"]},
                )
                related_albums.extend(
                    [album for album in albums if album["record_type"] == "album"][:2]
                )
                if len(related_albums) >= 6:
                    break
        except deezer.DeezerError:
            degraded = True
        add_section(f"Because you like {artist.name}", related_albums[:6])

    for genre in FavoriteGenre.query.filter_by(user_id=user_id):
        try:
            albums = deezer.get_chart_albums(genre.genre_id, limit=50)
        except deezer.DeezerError:
            degraded = True
            continue
        add_section(f"Popular in {genre.name}", albums)

    if not sections:
        try:
            add_section("Popular right now", deezer.get_chart_albums(0, limit=50))
        except deezer.DeezerError:
            degraded = True

    return sections, degraded
