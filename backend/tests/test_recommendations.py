from app.extensions import db
from app.models import FavoriteArtist, User
from app.services import build_recommendations


def album(album_id, artist_id, record_type="album"):
    return {
        "id": album_id,
        "title": str(album_id),
        "artist": {"id": artist_id, "name": str(artist_id)},
        "record_type": record_type,
    }


def test_related_artist_recommendations(app, monkeypatch):
    with app.app_context():
        user = User(username="musicfan", email="fan@example.com", bio="")
        user.set_password("secret1")
        db.session.add(user)
        db.session.flush()
        db.session.add(FavoriteArtist(user_id=user.id, artist_id=10, name="Favorite", position=1))
        db.session.commit()

        from app import deezer
        monkeypatch.setattr(deezer, "get_related_artists", lambda *args, **kwargs: [
            {"id": 20, "name": "Related", "picture": None}
        ])

        def artist_albums(artist_id, artist, **kwargs):
            if artist_id == 10:
                return [album(1, 10)]
            return [album(2, 20), album(3, 20), album(4, 20, "single")]

        monkeypatch.setattr(deezer, "get_artist_albums", artist_albums)
        sections, degraded = build_recommendations(user.id)
        related = next(section for section in sections if section["title"] == "Because you like Favorite")
        assert [item["id"] for item in related["albums"]] == [2, 3]
        assert degraded is False
