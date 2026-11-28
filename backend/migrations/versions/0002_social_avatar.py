"""Add profile pictures and following relationships."""
from alembic import op
import sqlalchemy as sa

revision = "0002_social_avatar"
down_revision = "0001_legacy"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("users", sa.Column("avatar_filename", sa.String(80), nullable=True))
    op.create_table(
        "user_follows",
        sa.Column("follower_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("followed_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("follower_id <> followed_id", name="ck_user_follows_not_self"),
    )
    op.create_index("ix_user_follows_followed_created", "user_follows", ["followed_id", "created_at"])


def downgrade():
    op.drop_index("ix_user_follows_followed_created", table_name="user_follows")
    op.drop_table("user_follows")
    op.drop_column("users", "avatar_filename")
