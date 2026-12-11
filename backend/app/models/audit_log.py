"""Append-only, hash-chained audit log models."""

import uuid

from sqlalchemy import BigInteger, ForeignKey, Integer, JSON, String

from app.extensions import db
from app.models.user import UTC_DATETIME, utcnow_naive

GENESIS_HASH = "0" * 64


class AuditChainState(db.Model):
    """Single-row InnoDB lock target preserving sequential audit hash ordering."""

    __tablename__ = "audit_chain_state"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id = db.Column(Integer, primary_key=True, default=1)
    last_seq = db.Column(BigInteger, nullable=False, default=0)
    last_hash = db.Column(String(64), nullable=False, default=GENESIS_HASH)


class AuditLog(db.Model):
    """Immutable SHA-256 hash-chained audit trail record."""

    __tablename__ = "audit_logs"
    __table_args__ = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"}

    id = db.Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    seq = db.Column(BigInteger, unique=True, nullable=False, index=True)
    actor_id = db.Column(
        String(36),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    action = db.Column(String(64), nullable=False, index=True)
    # Stored as an immutable UUID reference (no ON DELETE SET NULL FK so deleting a document never mutates audit hashes)
    document_id = db.Column(
        String(36),
        nullable=True,
        index=True,
    )
    event_metadata = db.Column(JSON, nullable=False, default=dict)
    created_at = db.Column(
        UTC_DATETIME, nullable=False, default=utcnow_naive, index=True
    )
    prev_hash = db.Column(String(64), nullable=False)
    current_hash = db.Column(String(64), unique=True, nullable=False)

    actor = db.relationship("User", foreign_keys=[actor_id])

    def __repr__(self) -> str:
        return f"<AuditLog seq={self.seq} action={self.action!r}>"
