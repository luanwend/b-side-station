from datetime import timedelta

from app.extensions import db, socketio
from app.models import Album, Notification, Review, User, utcnow

from conftest import register


def seed_review(app, username="author"):
    with app.app_context():
        author = User.query.filter_by(username=username).one()
        album = Album(
            id=9001,
            title="Notification Album",
            artist_id=42,
            artist_name="Notification Artist",
            cover_url="https://example.com/cover.jpg",
        )
        review = Review(user_id=author.id, album=album, rating=4, body="A review")
        db.session.add_all([album, review])
        db.session.commit()
        return review.id


def received_names(socket_client):
    return [item["name"] for item in socket_client.get_received("/notifications")]


def test_social_notifications_realtime_read_and_reversal(app, client):
    author = register(client, "author")
    actor = register(client, "actor")
    observer = register(client, "observer")
    review_id = seed_review(app)
    author_headers = {"Authorization": f"Bearer {author['token']}"}
    actor_headers = {"Authorization": f"Bearer {actor['token']}"}

    author_socket = socketio.test_client(
        app, namespace="/notifications", auth={"token": author["token"]}
    )
    observer_socket = socketio.test_client(
        app, namespace="/notifications", auth={"token": observer["token"]}
    )
    invalid_socket = socketio.test_client(
        app, namespace="/notifications", auth={"token": "invalid"}
    )
    assert author_socket.is_connected("/notifications")
    assert observer_socket.is_connected("/notifications")
    assert not invalid_socket.is_connected("/notifications")

    response = client.post("/api/users/author/follow", headers=actor_headers)
    assert response.status_code == 200
    assert "notification:new" in received_names(author_socket)
    assert received_names(observer_socket) == []

    response = client.post(f"/api/reviews/{review_id}/like", headers=actor_headers)
    assert response.status_code == 200
    assert "notification:new" in received_names(author_socket)

    response = client.post(
        f"/api/reviews/{review_id}/replies",
        headers=actor_headers,
        json={"body": "A useful reply"},
    )
    assert response.status_code == 201
    reply_id = response.get_json()["id"]
    assert "notification:new" in received_names(author_socket)

    response = client.get("/api/notifications", headers=author_headers)
    data = response.get_json()
    assert response.status_code == 200
    assert data["unread_count"] == 3
    assert {item["type"] for item in data["notifications"]} == {
        "follow",
        "review_like",
        "review_reply",
    }
    notification_id = data["notifications"][0]["id"]

    assert client.post(
        f"/api/notifications/{notification_id}/read", headers=actor_headers
    ).status_code == 404
    response = client.post(
        f"/api/notifications/{notification_id}/read", headers=author_headers
    )
    assert response.status_code == 200
    assert response.get_json()["unread_count"] == 2
    assert "notification:read" in received_names(author_socket)

    response = client.post("/api/notifications/read-all", headers=author_headers)
    assert response.status_code == 200
    assert response.get_json()["unread_count"] == 0
    assert "notifications:read-all" in received_names(author_socket)

    assert client.delete("/api/users/author/follow", headers=actor_headers).status_code == 200
    assert client.delete(f"/api/reviews/{review_id}/like", headers=actor_headers).status_code == 200
    assert client.delete(f"/api/replies/{reply_id}", headers=actor_headers).status_code == 200
    assert received_names(author_socket).count("notification:removed") == 3
    assert client.get("/api/notifications", headers=author_headers).get_json()["notifications"] == []

    author_socket.disconnect(namespace="/notifications")
    observer_socket.disconnect(namespace="/notifications")


def test_notification_dedup_self_suppression_and_pagination(app, client):
    author = register(client, "author")
    actor = register(client, "actor")
    author_headers = {"Authorization": f"Bearer {author['token']}"}
    actor_headers = {"Authorization": f"Bearer {actor['token']}"}

    assert client.post("/api/users/author/follow", headers=actor_headers).status_code == 200
    assert client.post("/api/users/author/follow", headers=actor_headers).status_code == 200
    assert client.post("/api/users/author/follow", headers=author_headers).status_code == 400

    with app.app_context():
        recipient = User.query.filter_by(username="author").one()
        other = User.query.filter_by(username="actor").one()
        for index in range(3):
            db.session.add(
                Notification(
                    recipient_id=recipient.id,
                    actor_id=other.id,
                    type="follow",
                    dedupe_key=f"page:{index}",
                    created_at=utcnow() + timedelta(seconds=index + 1),
                )
            )
        db.session.commit()

    first = client.get("/api/notifications?limit=2", headers=author_headers).get_json()
    second = client.get(
        f"/api/notifications?limit=2&cursor={first['pagination']['next_cursor']}",
        headers=author_headers,
    ).get_json()
    first_ids = {item["id"] for item in first["notifications"]}
    second_ids = {item["id"] for item in second["notifications"]}
    assert len(first_ids) == 2
    assert first_ids.isdisjoint(second_ids)
    assert first["unread_count"] == 4
    assert client.get(
        "/api/notifications?cursor=invalid", headers=author_headers
    ).status_code == 400
