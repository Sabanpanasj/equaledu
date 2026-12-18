from datetime import datetime, timezone

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utcnow():
    """Timezone-aware replacement for the deprecated datetime.utcnow()."""
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    avatar = db.Column(db.String(255), default="default.svg")   # "default.svg" or a short version tag
    avatar_data = db.deferred(db.Column(db.LargeBinary, nullable=True))  # PNG bytes, loaded only when served
    created_at = db.Column(db.DateTime, default=utcnow)

    # --- added for email verification, admin and leaderboard privacy ---
    email_verified = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    verification_sent_at = db.Column(db.DateTime, nullable=True)
    is_admin = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    show_on_leaderboard = db.Column(db.Boolean, nullable=False, default=True, server_default="1")

    scores = db.relationship("Score", backref="user", lazy=True, cascade="all, delete-orphan")

    @property
    def avatar_url(self):
        if self.avatar and self.avatar != "default.svg":
            return f"/avatar/{self.id}?v={self.avatar}"
        return "/static/uploads/default.svg"


class Score(db.Model):
    __tablename__ = "scores"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    activity = db.Column(db.String(50), nullable=False)
    score = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    @property
    def percent(self):
        return round((self.score / self.total) * 100) if self.total else 0
