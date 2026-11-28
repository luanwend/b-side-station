from datetime import timedelta

from app.extensions import db
from app.models import Album, Review, User, utcnow
from conftest import register


def test_follow_and_feed(client, app):
    viewer = register(client, "viewer2")
    author = register(client, "author")
    headers = {"Authorization": f"Bearer {viewer['token']}"}

    response = client.post("/api/users/author/follow", headers=headers)
    assert response.status_code == 200

    with app.app_context():
        author_user = User.query.filter_by(username="author").one()
        album = Album(id=10, title="A", artist_id=20, artist_name="Artist")
        db.session.add_all([album, Review(user_id=author_user.id, album_id=10, rating=4.5, body="Great")])
        db.session.commit()

    feed = client.get("/api/feed", headers=headers).get_json()
    assert len(feed["activities"]) == 1
    assert feed["activities"][0]["user"]["username"] == "author"
    assert feed["activities"][0]["album"]["title"] == "A"


def test_review_pagination_has_no_duplicates(client, app, auth):
    with app.app_context():
        user = User.query.filter_by(username="viewer").one()
        for index in range(3):
            album = Album(id=index + 1, title=str(index), artist_name="Artist")
            review = Review(
                user_id=user.id,
                album_id=index + 1,
                rating=4,
                updated_at=utcnow() + timedelta(seconds=index),
            )
            db.session.add_all([album, review])
        db.session.commit()

    first = client.get("/api/users/viewer/reviews?limit=2", headers=auth).get_json()
    assert first["pagination"]["has_more"] is True
    second = client.get(
        "/api/users/viewer/reviews?limit=2&cursor=" + first["pagination"]["next_cursor"],
        headers=auth,
    ).get_json()
    ids = [item["id"] for item in first["reviews"] + second["reviews"]]
    assert len(ids) == 3
    assert len(set(ids)) == 3


def test_invalid_cursor(client, auth):
    response = client.get("/api/users/viewer/reviews?cursor=not-a-cursor", headers=auth)
    assert response.status_code == 400
