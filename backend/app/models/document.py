"""Document metadata model (actual bytes live in private Supabase Storage)."""

import uuid

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, Text

from app.extensions import db
from app.models.user import UTC_DATETIME, utcnow_naive


class Document(db.Model):
    """Confidential document metadata persisted in MySQL."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="ck_documents_size_positive"),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id = db.Column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = db.Column(String(200), nullable=False)
    description = db.Column(Text, nullable=True)
    original_filename = db.Column(String(255), nullable=False)
    mime_type = db.Column(String(120), nullable=False)
    size_bytes = db.Column(BigInteger, nullable=False)
    storage_key = db.Column(String(255), unique=True, nullable=False)
    created_at = db.Column(UTC_DATETIME, nullable=False, default=utcnow_naive)
    updated_at = db.Column(
        UTC_DATETIME, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )

    owner = db.relationship(
        "User",
        back_populates="owned_documents",
        foreign_keys=[owner_id],
    )
    permissions = db.relationship(
        "DocumentPermission",
        back_populates="document",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Document {self.id} title={self.title!r}>"
