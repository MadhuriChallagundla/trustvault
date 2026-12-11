"""User model for authentication and role-based access control."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, String
from sqlalchemy.dialects.mysql import DATETIME as MYSQL_DATETIME

from app.extensions import db

UTC_DATETIME = DateTime().with_variant(MYSQL_DATETIME(fsp=6), "mysql")


def utcnow_naive() -> datetime:
    """Return current UTC timestamp as naive datetime for MySQL DATETIME storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    """Registered TrustVault user account."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('USER', 'ADMIN')", name="ck_users_role"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    username = db.Column(String(50), unique=True, nullable=False, index=True)
    email = db.Column(String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(String(255), nullable=False)
    role = db.Column(String(20), nullable=False, default="USER")
    is_active = db.Column(Boolean, nullable=False, default=True)
    created_at = db.Column(UTC_DATETIME, nullable=False, default=utcnow_naive)
    updated_at = db.Column(
        UTC_DATETIME, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )

    owned_documents = db.relationship(
        "Document",
        back_populates="owner",
        cascade="all, delete-orphan",
        foreign_keys="Document.owner_id",
    )
    received_permissions = db.relationship(
        "DocumentPermission",
        back_populates="user",
        cascade="all, delete-orphan",
        foreign_keys="DocumentPermission.user_id",
    )

    def __repr__(self) -> str:
        return f"<User {self.username} ({self.role})>"
