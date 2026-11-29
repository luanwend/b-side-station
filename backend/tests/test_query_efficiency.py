from sqlalchemy import event

from app.extensions import db
from app.models import Album, Reply, Review, ReviewLike, User


def test_review_list_uses_bounded_query_count(client, app, auth):
    with app.app_context():
        viewer = User.query.filter_by(username="viewer").one()
        for index in range(8):
            album = Album(
                id=1000 + index,
                title="Album " + str(index),
                artist_name="Artist",
            )
            review = Review(
                user_id=viewer.id,
                album_id=album.id,
                rating=4,
                body="Review",
            )
            db.session.add_all([album, review])
            db.session.flush()
            db.session.add_all(
                [
                    ReviewLike(user_id=viewer.id, review_id=review.id),
                    Reply(
                        review_id=review.id,
                        user_id=viewer.id,
                        body="Reply",
                    ),
                ]
            )
        db.session.commit()

        statements = []

        def count_selects(_connection, _cursor, statement, _parameters, _context, _many):
            if statement.lstrip().upper().startswith("SELECT"):
                statements.append(statement)

        event.listen(db.engine, "before_cursor_execute", count_selects)
        try:
            response = client.get("/api/users/viewer/reviews", headers=auth)
        finally:
            event.remove(db.engine, "before_cursor_execute", count_selects)

    assert response.status_code == 200
    assert len(response.get_json()["reviews"]) == 8
    assert len(statements) <= 10
