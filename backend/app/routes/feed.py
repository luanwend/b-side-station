from flask import Blueprint

from ..models import Review, UserFollow
from ..utils import current_user_id, paginate_keyset, require_login

bp = Blueprint("feed", __name__, url_prefix="/api")
require_login(bp)


@bp.get("/feed")
def activity_feed():
    viewer_id = current_user_id()
    query = (
        Review.query.join(UserFollow, UserFollow.followed_id == Review.user_id)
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
        "activities": [review.to_dict(viewer_id, include_album=True) for review in items],
        "pagination": pagination,
    }
