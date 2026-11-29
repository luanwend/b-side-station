"""Add revocable sessions and query-oriented indexes."""

from alembic import op
import sqlalchemy as sa


revision = "0003_security_scale"
down_revision = "0002_social_avatar"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("refresh_jti_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("user_agent", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
    )
    op.create_index(
        "ix_user_sessions_user_revoked", "user_sessions", ["user_id", "revoked_at"]
    )
    op.create_index("ix_user_sessions_expires", "user_sessions", ["expires_at"])
    op.create_index(
        "ix_reviews_user_updated_id", "reviews", ["user_id", "updated_at", "id"]
    )
    op.create_index(
        "ix_reviews_album_created_id", "reviews", ["album_id", "created_at", "id"]
    )
    op.create_index(
        "ix_review_likes_review_user", "review_likes", ["review_id", "user_id"]
    )
    op.create_index(
        "ix_replies_review_created_id", "replies", ["review_id", "created_at", "id"]
    )
    op.create_index(
        "ix_album_likes_album_user", "album_likes", ["album_id", "user_id"]
    )
    op.create_index(
        "ix_user_follows_follower_created",
        "user_follows",
        ["follower_id", "created_at", "followed_id"],
    )


def downgrade():
    op.drop_index("ix_user_follows_follower_created", table_name="user_follows")
    op.drop_index("ix_album_likes_album_user", table_name="album_likes")
    op.drop_index("ix_replies_review_created_id", table_name="replies")
    op.drop_index("ix_review_likes_review_user", table_name="review_likes")
    op.drop_index("ix_reviews_album_created_id", table_name="reviews")
    op.drop_index("ix_reviews_user_updated_id", table_name="reviews")
    op.drop_index("ix_user_sessions_expires", table_name="user_sessions")
    op.drop_index("ix_user_sessions_user_revoked", table_name="user_sessions")
    op.drop_table("user_sessions")
