"""Document sharing permission model."""

import uuid

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint

from app.extensions import db
from app.models.user import UTC_DATETIME, utcnow_naive


class DocumentPermission(db.Model):
    """Explicit VIEW or DOWNLOAD grant for a user on a document."""

    __tablename__ = "document_permissions"
    __table_args__ = (
        UniqueConstraint(
            "document_id", "user_id", name="uq_document_permissions_doc_user"
        ),
        CheckConstraint(
            "permission IN ('VIEW', 'DOWNLOAD')",
            name="ck_document_permissions_level",
        ),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    document_id = db.Column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = db.Column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    permission = db.Column(String(20), nullable=False)
    granted_by = db.Column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at = db.Column(UTC_DATETIME, nullable=False, default=utcnow_naive)
    updated_at = db.Column(
        UTC_DATETIME, nullable=False, default=utcnow_naive, onupdate=utcnow_naive
    )

    document = db.relationship("Document", back_populates="permissions")
    user = db.relationship(
        "User",
        back_populates="received_permissions",
        foreign_keys=[user_id],
    )
    granter = db.relationship("User", foreign_keys=[granted_by])

    def __repr__(self) -> str:
        return (
            f"<DocumentPermission doc={self.document_id} "
            f"user={self.user_id} perm={self.permission}>"
        )
