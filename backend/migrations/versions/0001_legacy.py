"""Baseline for the schema that existed before migrations."""
from alembic import op
import sqlalchemy as sa

revision = "0001_legacy"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("username", sa.String(30), nullable=False, unique=True),
        sa.Column("email", sa.String(120), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("bio", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "albums",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("artist_id", sa.BigInteger()),
        sa.Column("artist_name", sa.String(255)),
        sa.Column("cover_url", sa.String(255)),
        sa.Column("genre_id", sa.Integer()),
        sa.Column("genre_name", sa.String(100)),
        sa.Column("release_date", sa.String(10)),
    )
    op.create_table(
        "reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("album_id", sa.BigInteger(), sa.ForeignKey("albums.id"), nullable=False),
        sa.Column("rating", sa.Numeric(2, 1)),
        sa.Column("body", sa.Text()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "album_id", name="uq_review_user_album"),
    )
    op.create_index("ix_reviews_album_id", "reviews", ["album_id"])
    op.create_table("review_likes", sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True), sa.Column("review_id", sa.Integer(), sa.ForeignKey("reviews.id"), primary_key=True), sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_table("replies", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("review_id", sa.Integer(), sa.ForeignKey("reviews.id"), nullable=False), sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False), sa.Column("body", sa.Text(), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_index("ix_replies_review_id", "replies", ["review_id"])
    op.create_table("album_likes", sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True), sa.Column("album_id", sa.BigInteger(), sa.ForeignKey("albums.id"), primary_key=True), sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_table("shelf_items", sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True), sa.Column("album_id", sa.BigInteger(), sa.ForeignKey("albums.id"), primary_key=True), sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_table("favorite_albums", sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True), sa.Column("album_id", sa.BigInteger(), sa.ForeignKey("albums.id"), primary_key=True), sa.Column("position", sa.Integer(), nullable=False))
    op.create_table("favorite_artists", sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True), sa.Column("artist_id", sa.BigInteger(), primary_key=True, autoincrement=False), sa.Column("name", sa.String(255), nullable=False), sa.Column("picture_url", sa.String(255)), sa.Column("position", sa.Integer(), nullable=False))
    op.create_table("favorite_genres", sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True), sa.Column("genre_id", sa.Integer(), primary_key=True, autoincrement=False), sa.Column("name", sa.String(100), nullable=False))


def downgrade():
    for table in ("favorite_genres", "favorite_artists", "favorite_albums", "shelf_items", "album_likes", "replies", "review_likes", "reviews", "albums", "users"):
        op.drop_table(table)
