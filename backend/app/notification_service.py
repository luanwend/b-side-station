from flask import current_app

from .extensions import db, socketio
from .models import Notification, utcnow


NAMESPACE = "/notifications"


def user_room(user_id):
    return f"user:{user_id}"


def session_room(session_id):
    return f"session:{session_id}"


def follow_key(actor_id):
    return f"follow:{actor_id}"


def review_like_key(review_id, actor_id):
    return f"review-like:{review_id}:{actor_id}"


def review_reply_key(reply_id):
    return f"review-reply:{reply_id}"


def unread_count(recipient_id):
    return Notification.query.filter_by(
        recipient_id=recipient_id, read_at=None
    ).count()


def create_notification(
    *, recipient_id, actor_id, notification_type, dedupe_key, review_id=None, reply_id=None
):
    if recipient_id == actor_id:
        return None
    notification = Notification(
        recipient_id=recipient_id,
        actor_id=actor_id,
        type=notification_type,
        dedupe_key=dedupe_key,
        review_id=review_id,
        reply_id=reply_id,
    )
    db.session.add(notification)
    return notification


def remove_notification(recipient_id, dedupe_key):
    notification = Notification.query.filter_by(
        recipient_id=recipient_id, dedupe_key=dedupe_key
    ).first()
    if notification is None:
        return None
    notification_id = notification.id
    db.session.delete(notification)
    return notification_id


def remove_review_notifications(review_id, recipient_id):
    rows = Notification.query.filter_by(
        review_id=review_id, recipient_id=recipient_id
    ).all()
    ids = [item.id for item in rows]
    for item in rows:
        db.session.delete(item)
    return ids


def _emit(event, payload, recipient_id):
    try:
        socketio.emit(
            event,
            payload,
            to=user_room(recipient_id),
            namespace=NAMESPACE,
        )
    except Exception:
        current_app.logger.exception("Could not emit notification event %s.", event)


def emit_created(notification):
    _emit(
        "notification:new",
        {
            "notification": notification.to_dict(),
            "unread_count": unread_count(notification.recipient_id),
        },
        notification.recipient_id,
    )


def emit_removed(recipient_id, notification_id):
    if notification_id is None:
        return
    _emit(
        "notification:removed",
        {
            "id": notification_id,
            "unread_count": unread_count(recipient_id),
        },
        recipient_id,
    )


def emit_read(notification):
    _emit(
        "notification:read",
        {
            "id": notification.id,
            "read_at": notification.read_at.isoformat() + "Z",
            "unread_count": unread_count(notification.recipient_id),
        },
        notification.recipient_id,
    )


def emit_read_all(recipient_id, read_at=None):
    value = read_at or utcnow()
    _emit(
        "notifications:read-all",
        {"read_at": value.isoformat() + "Z", "unread_count": 0},
        recipient_id,
    )
