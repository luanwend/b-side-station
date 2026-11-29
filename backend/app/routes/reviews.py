from flask import Blueprint, request

from ..extensions import db, limiter, user_rate_limit_key
from ..models import Reply, Review, ReviewLike
from ..notification_service import (
    create_notification,
    emit_created,
    emit_removed,
    remove_notification,
    review_like_key,
    review_reply_key,
)
from ..services import serialize_reviews
from ..utils import current_user_id, paginate_keyset, require_login

bp = Blueprint("reviews", __name__, url_prefix="/api")
require_login(bp)

def find_review(review_id):
    return db.session.get(Review, review_id)

@bp.post("/reviews/<int:review_id>/like")
def like(review_id):
    user_id = current_user_id()
    review = find_review(review_id)
    if not review:
        return {"error": "Review not found."}, 404
    notification = None
    if not db.session.get(ReviewLike, (user_id, review_id)):
        db.session.add(ReviewLike(user_id=user_id, review_id=review_id))
        notification = create_notification(
            recipient_id=review.user_id,
            actor_id=user_id,
            notification_type="review_like",
            dedupe_key=review_like_key(review_id, user_id),
            review_id=review_id,
        )
        db.session.commit()
        if notification is not None:
            emit_created(notification)
    return serialize_reviews([review], user_id)[0]

@bp.delete("/reviews/<int:review_id>/like")
def unlike(review_id):
    user_id = current_user_id()
    review = find_review(review_id)
    if not review:
        return {"error": "Review not found."}, 404
    ReviewLike.query.filter_by(user_id=user_id, review_id=review_id).delete()
    notification_id = remove_notification(
        review.user_id, review_like_key(review_id, user_id)
    )
    db.session.commit()
    emit_removed(review.user_id, notification_id)
    return serialize_reviews([review], user_id)[0]

@bp.get("/reviews/<int:review_id>/replies")
def replies(review_id):
    query = Reply.query.filter_by(review_id=review_id)
    try:
        items, pagination = paginate_keyset(
            query, Reply.created_at, Reply.id, lambda item: item.created_at, lambda item: item.id
        )
    except ValueError as exc:
        return {"error": str(exc)}, 400
    return {"replies": [reply.to_dict() for reply in items], "pagination": pagination}

@bp.post("/reviews/<int:review_id>/replies")
@limiter.limit("30 per minute", key_func=user_rate_limit_key)
def add_reply(review_id):
    review = find_review(review_id)
    if not review:
        return {"error": "Review not found."}, 404
    data = request.get_json(silent=True) or {}
    body = (data.get("body") or "").strip()
    if not body:
        return {"error": "Reply cannot be empty."}, 400
    if len(body) > 2000:
        return {"error": "Replies can have at most 2000 characters."}, 400

    actor_id = current_user_id()
    reply = Reply(review_id=review_id, user_id=actor_id, body=body)
    db.session.add(reply)
    db.session.flush()
    notification = create_notification(
        recipient_id=review.user_id,
        actor_id=actor_id,
        notification_type="review_reply",
        dedupe_key=review_reply_key(reply.id),
        review_id=review_id,
        reply_id=reply.id,
    )
    db.session.commit()
    if notification is not None:
        emit_created(notification)
    return reply.to_dict(), 201

@bp.delete("/replies/<int:reply_id>")
def delete_reply(reply_id):
    reply = db.session.get(Reply, reply_id)
    if not reply:
        return {"error": "Reply not found."}, 404
    if reply.user_id != current_user_id():
        return {"error": "You can only delete your own replies."}, 403
    recipient_id = reply.review.user_id
    notification_id = remove_notification(recipient_id, review_reply_key(reply.id))
    db.session.delete(reply)
    db.session.commit()
    emit_removed(recipient_id, notification_id)
    return {"deleted": True}
