"""Append-only, SHA-256 hash-chained audit logging and verification service."""

import hashlib
import json
import uuid
from datetime import datetime

from sqlalchemy import func

from app.extensions import db
from app.models.audit_log import AuditChainState, AuditLog, GENESIS_HASH
from app.models.document import Document
from app.models.user import User, utcnow_naive

AUDIT_ACTIONS = (
    "LOGIN_SUCCESS",
    "DOCUMENT_UPLOAD",
    "DOCUMENT_SHARE",
    "PERMISSION_CHANGE",
    "DOCUMENT_REVOKE",
    "DOCUMENT_VIEW",
    "DOCUMENT_DOWNLOAD",
    "DOCUMENT_DELETE",
)


class AuditError(Exception):
    """Domain error for audit access or verification failures."""

    def __init__(self, message: str, status_code: int = 403):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def compute_audit_hash(
    *,
    seq: int,
    event_id: str,
    actor_id: str | None,
    action: str,
    document_id: str | None,
    event_metadata: dict,
    created_at: datetime,
    prev_hash: str,
) -> str:
    """Compute canonical SHA-256 digest binding event fields and previous hash."""
    canonical = json.dumps(
        {
            "seq": seq,
            "id": event_id,
            "actor_id": actor_id,
            "action": action,
            "document_id": document_id,
            "event_metadata": event_metadata or {},
            "created_at": created_at.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
            "prev_hash": prev_hash,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def record_audit_event(
    *,
    actor_id: str | None,
    action: str,
    document_id: str | None = None,
    metadata: dict | None = None,
    commit: bool = False,
) -> AuditLog:
    """Append a hash-chained audit record using InnoDB row locking on audit_chain_state.

    Must run inside the same transaction as the security-relevant operation so failed
    operations roll back atomically without writing false success entries.
    """
    if action not in AUDIT_ACTIONS:
        raise ValueError(f"Unsupported audit action: {action!r}")

    state = (
        db.session.query(AuditChainState)
        .filter_by(id=1)
        .with_for_update()
        .first()
    )
    if state is None:
        state = AuditChainState(id=1, last_seq=0, last_hash=GENESIS_HASH)
        db.session.add(state)
        db.session.flush()
        state = (
            db.session.query(AuditChainState)
            .filter_by(id=1)
            .with_for_update()
            .first()
        )

    next_seq = int(state.last_seq) + 1
    prev_hash = state.last_hash
    event_id = str(uuid.uuid4())
    created_at = utcnow_naive()
    clean_metadata = dict(metadata or {})

    current_hash = compute_audit_hash(
        seq=next_seq,
        event_id=event_id,
        actor_id=actor_id,
        action=action,
        document_id=document_id,
        event_metadata=clean_metadata,
        created_at=created_at,
        prev_hash=prev_hash,
    )

    entry = AuditLog(
        id=event_id,
        seq=next_seq,
        actor_id=actor_id,
        action=action,
        document_id=document_id,
        event_metadata=clean_metadata,
        created_at=created_at,
        prev_hash=prev_hash,
        current_hash=current_hash,
    )
    db.session.add(entry)
    state.last_seq = next_seq
    state.last_hash = current_hash

    if commit:
        db.session.commit()

    return entry


def serialize_audit_log(entry: AuditLog) -> dict:
    """Serialize an immutable audit record for API consumers."""
    return {
        "id": entry.id,
        "seq": entry.seq,
        "actor_id": entry.actor_id,
        "actor_username": entry.actor.username if entry.actor else None,
        "action": entry.action,
        "document_id": entry.document_id,
        "metadata": entry.event_metadata or {},
        "created_at": entry.created_at.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        "prev_hash": entry.prev_hash,
        "current_hash": entry.current_hash,
    }


def list_audit_logs_for_user(
    user: User,
    *,
    document_id: str | None = None,
    action: str | None = None,
) -> list[AuditLog]:
    """Return audit events visible to the caller (all for ADMIN; owned docs for USER)."""
    query = AuditLog.query

    if action:
        query = query.filter(AuditLog.action == action.strip().upper())

    if user.role == "ADMIN":
        if document_id:
            query = query.filter(AuditLog.document_id == document_id)
        return query.order_by(AuditLog.seq.desc()).limit(200).all()

    # Ordinary users can only inspect audit logs for documents they own
    if document_id:
        doc = db.session.get(Document, document_id)
        if doc is not None and doc.owner_id != user.id:
            raise AuditError(
                "You can only view audit logs for documents you own.", 403
            )
        if doc is None:
            # Allow owner to view historical logs of a deleted document they owned
            owned_check = (
                AuditLog.query.filter(
                    AuditLog.document_id == document_id,
                    func.json_unquote(
                        func.json_extract(AuditLog.event_metadata, "$.owner_id")
                    )
                    == user.id,
                ).first()
            )
            if owned_check is None:
                raise AuditError(
                    "Document not found or you do not have permission to view its audit logs.",
                    403,
                )
        query = query.filter(AuditLog.document_id == document_id)
        return query.order_by(AuditLog.seq.desc()).limit(200).all()

    owned_doc_ids = [
        row[0] for row in db.session.query(Document.id).filter_by(owner_id=user.id).all()
    ]
    owner_meta_filter = (
        func.json_unquote(func.json_extract(AuditLog.event_metadata, "$.owner_id"))
        == user.id
    )
    if owned_doc_ids:
        query = query.filter(
            AuditLog.document_id.in_(owned_doc_ids) | owner_meta_filter
        )
    else:
        query = query.filter(owner_meta_filter)

    return query.order_by(AuditLog.seq.desc()).limit(200).all()


def verify_audit_chain() -> dict:
    """Verify the entire SHA-256 hash chain against tampering, deletions, or reordering."""
    rows = AuditLog.query.order_by(AuditLog.seq.asc()).all()
    state = db.session.get(AuditChainState, 1)

    errors: list[str] = []
    expected_seq = 1
    expected_prev_hash = GENESIS_HASH

    for row in rows:
        if row.seq != expected_seq:
            errors.append(
                f"Sequence mismatch: expected seq={expected_seq}, found seq={row.seq} (id={row.id})."
            )
        if row.prev_hash != expected_prev_hash:
            errors.append(
                f"Chain break at seq={row.seq}: prev_hash does not match preceding event."
            )

        recomputed = compute_audit_hash(
            seq=row.seq,
            event_id=row.id,
            actor_id=row.actor_id,
            action=row.action,
            document_id=row.document_id,
            event_metadata=row.event_metadata or {},
            created_at=row.created_at,
            prev_hash=row.prev_hash,
        )
        if row.current_hash != recomputed:
            errors.append(
                f"Tampering detected at seq={row.seq} (id={row.id}): current_hash mismatch."
            )

        expected_seq = row.seq + 1
        expected_prev_hash = row.current_hash

    if state is not None:
        if len(rows) != state.last_seq:
            errors.append(
                f"Tail mismatch: audit_chain_state.last_seq={state.last_seq} != row count={len(rows)}."
            )
        elif rows and rows[-1].current_hash != state.last_hash:
            errors.append("Tail hash mismatch against audit_chain_state.last_hash.")
        elif not rows and state.last_hash != GENESIS_HASH:
            errors.append("Chain state hash non-genesis despite empty audit_logs.")

    return {
        "valid": len(errors) == 0,
        "total_events": len(rows),
        "latest_seq": rows[-1].seq if rows else 0,
        "latest_hash": rows[-1].current_hash if rows else GENESIS_HASH,
        "errors": errors,
    }
