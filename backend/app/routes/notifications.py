from flask import Blueprint
from sqlalchemy.orm import joinedload

from ..extensions import db
from ..models import Notification, Review, utcnow
from ..notification_service import emit_read, emit_read_all, unread_count
from ..utils import current_user_id, paginate_keyset, require_login


bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")
require_login(bp)


def notification_query(user_id):
    return Notification.query.options(
        joinedload(Notification.actor),
        joinedload(Notification.review).joinedload(Review.album),
    ).filter_by(recipient_id=user_id)


@bp.get("")
def list_notifications():
    user_id = current_user_id()
    try:
        items, pagination = paginate_keyset(
            notification_query(user_id),
            Notification.created_at,
            Notification.id,
            lambda item: item.created_at,
            lambda item: item.id,
        )
    except ValueError as exc:
        return {"error": str(exc)}, 400
    return {
        "notifications": [item.to_dict() for item in items],
        "unread_count": unread_count(user_id),
        "pagination": pagination,
    }


@bp.get("/unread-count")
def get_unread_count():
    return {"unread_count": unread_count(current_user_id())}


@bp.post("/<int:notification_id>/read")
def mark_read(notification_id):
    notification = notification_query(current_user_id()).filter_by(
        id=notification_id
    ).first()
    if notification is None:
        return {"error": "Notification not found."}, 404
    if notification.read_at is None:
        notification.read_at = utcnow()
        db.session.commit()
        emit_read(notification)
    return {
        "notification": notification.to_dict(),
        "unread_count": unread_count(notification.recipient_id),
    }


@bp.post("/read-all")
def mark_all_read():
    user_id = current_user_id()
    read_at = utcnow()
    Notification.query.filter_by(recipient_id=user_id, read_at=None).update(
        {Notification.read_at: read_at}, synchronize_session=False
    )
    db.session.commit()
    emit_read_all(user_id, read_at)
    return {"read_at": read_at.isoformat() + "Z", "unread_count": 0}
