from datetime import datetime, timezone

from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db


def utcnow():
    # Stored as naive UTC because MySQL DATETIME has no time zone.
    return datetime.now(timezone.utc).replace(tzinfo=None)

def iso(value):
    return value.isoformat() + "Z" if value else None

class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(30), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    bio = db.Column(db.String(500), nullable=False, default="")
    avatar_filename = db.Column(db.String(80))
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self, private=False):
        from .avatar_storage import public_url

        data = {
            "id": self.id,
            "username": self.username,
            "bio": self.bio,
            "avatar_url": public_url(self.avatar_filename),
            "created_at": iso(self.created_at),
        }
        if private:
            data["email"] = self.email
        return data

    def summary(self):
        from .avatar_storage import public_url

        return {
            "id": self.id,
            "username": self.username,
            "avatar_url": public_url(self.avatar_filename),
        }


class UserSession(db.Model):
    __tablename__ = "user_sessions"
    __table_args__ = (
        db.Index("ix_user_sessions_user_revoked", "user_id", "revoked_at"),
        db.Index("ix_user_sessions_expires", "expires_at"),
    )

    id = db.Column(db.String(32), primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    refresh_jti_hash = db.Column(db.String(64), unique=True, nullable=False)
    user_agent = db.Column(db.String(255), nullable=False, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    last_used_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    expires_at = db.Column(db.DateTime, nullable=False)
    revoked_at = db.Column(db.DateTime)

    user = db.relationship("User")

    def to_dict(self, current_session_id=None):
        return {
            "id": self.id,
            "user_agent": self.user_agent,
            "created_at": iso(self.created_at),
            "last_used_at": iso(self.last_used_at),
            "expires_at": iso(self.expires_at),
            "current": self.id == current_session_id,
        }


class UserFollow(db.Model):
    __tablename__ = "user_follows"
    __table_args__ = (
        db.CheckConstraint("follower_id <> followed_id", name="ck_user_follows_not_self"),
        db.Index("ix_user_follows_followed_created", "followed_id", "created_at"),
    )

    follower_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    followed_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    follower = db.relationship("User", foreign_keys=[follower_id])
    followed = db.relationship("User", foreign_keys=[followed_id])

class Album(db.Model):
    __tablename__ = "albums"

    id = db.Column(db.BigInteger, primary_key=True, autoincrement=False)  # Deezer album id
    title = db.Column(db.String(255), nullable=False)
    artist_id = db.Column(db.BigInteger)
    artist_name = db.Column(db.String(255))
    cover_url = db.Column(db.String(255))
    genre_id = db.Column(db.Integer)
    genre_name = db.Column(db.String(100))
    release_date = db.Column(db.String(10))

    def to_dict(self):
        return {
            "id": self.id,
            "title": self.title,
            "cover": self.cover_url,
            "artist": {"id": self.artist_id, "name": self.artist_name},
            "release_date": self.release_date,
        }

class Review(db.Model):
    __tablename__ = "reviews"
    __table_args__ = (
        db.UniqueConstraint("user_id", "album_id", name="uq_review_user_album"),
        db.Index("ix_reviews_user_updated_id", "user_id", "updated_at", "id"),
        db.Index("ix_reviews_album_created_id", "album_id", "created_at", "id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    album_id = db.Column(db.BigInteger, db.ForeignKey("albums.id"), nullable=False, index=True)
    rating = db.Column(db.Numeric(2, 1))  # 0.5 to 5.0
    body = db.Column(db.Text)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User")
    album = db.relationship("Album")
    likes = db.relationship("ReviewLike", cascade="all, delete-orphan")
    replies = db.relationship("Reply", cascade="all, delete-orphan", back_populates="review")

    def to_dict(
        self,
        viewer_id=None,
        include_album=False,
        like_count=None,
        liked_by_me=None,
        reply_count=None,
    ):
        data = {
            "id": self.id,
            "rating": float(self.rating) if self.rating is not None else None,
            "body": self.body,
            "created_at": iso(self.created_at),
            "updated_at": iso(self.updated_at),
            "user": self.user.summary(),
            "like_count": len(self.likes) if like_count is None else like_count,
            "liked_by_me": (
                any(like.user_id == viewer_id for like in self.likes)
                if liked_by_me is None
                else liked_by_me
            ),
            "reply_count": len(self.replies) if reply_count is None else reply_count,
        }
        if include_album:
            data["album"] = self.album.to_dict()
        return data

class ReviewLike(db.Model):
    __tablename__ = "review_likes"
    __table_args__ = (db.Index("ix_review_likes_review_user", "review_id", "user_id"),)

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    review_id = db.Column(db.Integer, db.ForeignKey("reviews.id"), primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

class Reply(db.Model):
    __tablename__ = "replies"
    __table_args__ = (
        db.Index("ix_replies_review_created_id", "review_id", "created_at", "id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    review_id = db.Column(db.Integer, db.ForeignKey("reviews.id"), nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User")
    review = db.relationship("Review", back_populates="replies")

    def to_dict(self):
        return {
            "id": self.id,
            "review_id": self.review_id,
            "body": self.body,
            "created_at": iso(self.created_at),
            "user": self.user.summary(),
        }


class Notification(db.Model):
    __tablename__ = "notifications"
    __table_args__ = (
        db.CheckConstraint(
            "type IN ('follow', 'review_like', 'review_reply')",
            name="ck_notifications_type",
        ),
        db.UniqueConstraint(
            "recipient_id", "dedupe_key", name="uq_notifications_recipient_dedupe"
        ),
        db.Index(
            "ix_notifications_recipient_created",
            "recipient_id",
            "created_at",
            "id",
        ),
        db.Index(
            "ix_notifications_recipient_read_created",
            "recipient_id",
            "read_at",
            "created_at",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    recipient_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    type = db.Column(db.String(32), nullable=False)
    review_id = db.Column(
        db.Integer,
        db.ForeignKey("reviews.id", ondelete="CASCADE"),
    )
    reply_id = db.Column(
        db.Integer,
        db.ForeignKey("replies.id", ondelete="CASCADE"),
    )
    dedupe_key = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    read_at = db.Column(db.DateTime)

    recipient = db.relationship("User", foreign_keys=[recipient_id])
    actor = db.relationship("User", foreign_keys=[actor_id])
    review = db.relationship("Review")
    reply = db.relationship("Reply")

    def to_dict(self):
        review = None
        target_url = f"/users/{self.actor.username}"
        if self.review is not None:
            review = {
                "id": self.review.id,
                "album": self.review.album.to_dict(),
            }
            target_url = f"/albums/{self.review.album_id}"
        return {
            "id": self.id,
            "type": self.type,
            "actor": self.actor.summary(),
            "review": review,
            "reply_id": self.reply_id,
            "target_url": target_url,
            "created_at": iso(self.created_at),
            "read_at": iso(self.read_at),
            "is_read": self.read_at is not None,
        }

class AlbumLike(db.Model):
    __tablename__ = "album_likes"
    __table_args__ = (db.Index("ix_album_likes_album_user", "album_id", "user_id"),)

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    album_id = db.Column(db.BigInteger, db.ForeignKey("albums.id"), primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    album = db.relationship("Album")

class ShelfItem(db.Model):
    __tablename__ = "shelf_items"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    album_id = db.Column(db.BigInteger, db.ForeignKey("albums.id"), primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    album = db.relationship("Album")

class FavoriteAlbum(db.Model):
    __tablename__ = "favorite_albums"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    album_id = db.Column(db.BigInteger, db.ForeignKey("albums.id"), primary_key=True)
    position = db.Column(db.Integer, nullable=False)

    album = db.relationship("Album")

class FavoriteArtist(db.Model):
    __tablename__ = "favorite_artists"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    artist_id = db.Column(db.BigInteger, primary_key=True, autoincrement=False)  # Deezer artist id
    name = db.Column(db.String(255), nullable=False)
    picture_url = db.Column(db.String(255))
    position = db.Column(db.Integer, nullable=False)

    def to_dict(self):
        return {"id": self.artist_id, "name": self.name, "picture": self.picture_url}

class FavoriteGenre(db.Model):
    __tablename__ = "favorite_genres"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), primary_key=True)
    genre_id = db.Column(db.Integer, primary_key=True, autoincrement=False)  # Deezer genre id
    name = db.Column(db.String(100), nullable=False)

    def to_dict(self):
        return {"id": self.genre_id, "name": self.name}
