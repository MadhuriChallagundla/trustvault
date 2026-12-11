"""Server-side user session model persisted in MySQL."""

import uuid

from sqlalchemy import Boolean, ForeignKey, JSON, String

from app.extensions import db
from app.models.user import UTC_DATETIME, utcnow_naive


class UserSession(db.Model):
    """Server-side session state mapped by SHA-256 hash of the session cookie token."""

    __tablename__ = "user_sessions"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    token_hash = db.Column(String(64), unique=True, nullable=False, index=True)
    user_id = db.Column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    payload = db.Column(JSON, nullable=False, default=dict)
    is_revoked = db.Column(Boolean, nullable=False, default=False)
    expires_at = db.Column(UTC_DATETIME, nullable=False, index=True)
    created_at = db.Column(UTC_DATETIME, nullable=False, default=utcnow_naive)
    updated_at = db.Column(
        UTC_DATETIME, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )
