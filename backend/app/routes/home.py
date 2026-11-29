from flask import Blueprint
from sqlalchemy.orm import selectinload
from ..extensions import limiter, user_rate_limit_key
from ..models import FavoriteArtist, FavoriteGenre, Review
from ..services import build_recommendations, serialize_reviews
from ..utils import current_user_id, require_login

bp = Blueprint("home", __name__, url_prefix="/api")
require_login(bp)

@bp.get("/home")
@limiter.limit("60 per minute", key_func=user_rate_limit_key)
def home():
    user_id = current_user_id()
    recent = (
        Review.query.options(selectinload(Review.user), selectinload(Review.album))
        .filter(Review.body.isnot(None))
        .order_by(Review.created_at.desc())
        .limit(10)
    )
    has_favorites = (
        FavoriteArtist.query.filter_by(user_id=user_id).first() is not None
        or FavoriteGenre.query.filter_by(user_id=user_id).first() is not None
    )
    sections, degraded = build_recommendations(user_id)
    return {
        "personalized": has_favorites,
        "sections": sections,
        "integration": {"available": not degraded},
        "recent_reviews": serialize_reviews(recent, user_id, include_album=True),
    }
