from flask import Blueprint
from sqlalchemy.orm import selectinload

from ..models import Review, UserFollow
from ..services import serialize_reviews
from ..utils import current_user_id, paginate_keyset, require_login

bp = Blueprint("feed", __name__, url_prefix="/api")
require_login(bp)


@bp.get("/feed")
def activity_feed():
    viewer_id = current_user_id()
    query = (
        Review.query.options(selectinload(Review.user), selectinload(Review.album))
        .join(UserFollow, UserFollow.followed_id == Review.user_id)
        .filter(UserFollow.follower_id == viewer_id)
        .filter((Review.rating.isnot(None)) | (Review.body.isnot(None)))
    )
    try:
        items, pagination = paginate_keyset(
            query,
            Review.updated_at,
            Review.id,
            lambda item: item.updated_at,
            lambda item: item.id,
        )
    except ValueError as exc:
        return {"error": str(exc)}, 400
    return {
        "activities": serialize_reviews(items, viewer_id, include_album=True),
        "pagination": pagination,
    }
