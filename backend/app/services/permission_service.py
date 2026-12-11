"""Centralised document authorisation and sharing permission service."""

from sqlalchemy import or_

from app.extensions import db
from app.models.document import Document
from app.models.document_permission import DocumentPermission
from app.models.user import User
from app.services.audit_service import record_audit_event
from app.utils.validators import ValidationError

VALID_SHARE_PERMISSIONS = ("VIEW", "DOWNLOAD")


class PermissionErrorDomain(Exception):
    """Domain error for authorisation and sharing failures."""

    def __init__(self, message: str, status_code: int = 403):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def can_manage_document(user: User, document: Document) -> bool:
    """Return True if user owns the document or holds ADMIN role."""
    return document.owner_id == user.id or user.role == "ADMIN"


def get_effective_permission(user: User, document: Document) -> str | None:
    """Resolve user's effective access level on a document: OWNER, DOWNLOAD, VIEW, ADMIN, or None."""
    if document.owner_id == user.id:
        return "OWNER"

    perm = DocumentPermission.query.filter_by(
        document_id=document.id, user_id=user.id
    ).first()
    if perm is not None:
        return perm.permission

    if user.role == "ADMIN":
        return "ADMIN"

    return None


def can_view_document(user: User, document: Document) -> bool:
    """Return True if user is permitted to view the document inline."""
    return get_effective_permission(user, document) in (
        "OWNER",
        "VIEW",
        "DOWNLOAD",
        "ADMIN",
    )


def can_download_document(user: User, document: Document) -> bool:
    """Return True if user is permitted to use the download endpoint."""
    return get_effective_permission(user, document) in (
        "OWNER",
        "DOWNLOAD",
        "ADMIN",
    )


def serialize_share(perm: DocumentPermission) -> dict:
    """Return safe representation of a document sharing permission."""
    return {
        "id": perm.id,
        "document_id": perm.document_id,
        "user_id": perm.user_id,
        "username": perm.user.username if perm.user else None,
        "email": perm.user.email if perm.user else None,
        "permission": perm.permission,
        "granted_by": perm.granted_by,
        "created_at": perm.created_at.isoformat() + "Z",
        "updated_at": perm.updated_at.isoformat() + "Z",
    }


def _escape_like(value: str) -> str:
    """Escape SQL LIKE wildcards so user queries match literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search_shareable_users(actor: User, query: str) -> list[dict]:
    """Search active registered users (excluding actor) by username or email."""
    term = (query or "").strip()
    if not term:
        return []

    escaped = f"%{_escape_like(term)}%"
    users = (
        User.query.filter(
            User.is_active.is_(True),
            User.id != actor.id,
            or_(
                User.username.ilike(escaped, escape="\\"),
                User.email.ilike(escaped, escape="\\"),
            ),
        )
        .order_by(User.username.asc())
        .limit(10)
        .all()
    )
    return [
        {"id": u.id, "username": u.username, "email": u.email}
        for u in users
    ]


def list_document_shares(actor: User, document_id: str) -> list[DocumentPermission]:
    """List all active shares for a document (owner or ADMIN only)."""
    doc = db.session.get(Document, document_id)
    if doc is None:
        raise PermissionErrorDomain("Document not found.", 404)
    if not can_manage_document(actor, doc):
        raise PermissionErrorDomain(
            "Only the document owner or an admin can view sharing permissions.", 403
        )

    return (
        DocumentPermission.query.filter_by(document_id=doc.id)
        .order_by(DocumentPermission.created_at.desc())
        .all()
    )


def grant_or_update_share(
    actor: User,
    document_id: str,
    target_user_id: object,
    permission_raw: object,
) -> tuple[DocumentPermission, bool]:
    """Grant or update VIEW/DOWNLOAD permission for a recipient (owner or ADMIN only)."""
    if not isinstance(permission_raw, str):
        raise ValidationError("Permission must be 'VIEW' or 'DOWNLOAD'.")
    permission = permission_raw.strip().upper()
    if permission not in VALID_SHARE_PERMISSIONS:
        raise ValidationError("Permission must be 'VIEW' or 'DOWNLOAD'.")

    if not isinstance(target_user_id, str) or not target_user_id.strip():
        raise ValidationError("Target user_id is required.")
    target_user_id = target_user_id.strip()

    doc = db.session.get(Document, document_id)
    if doc is None:
        raise PermissionErrorDomain("Document not found.", 404)

    if not can_manage_document(actor, doc):
        raise PermissionErrorDomain(
            "Only the document owner or an admin can manage sharing.", 403
        )

    target_user = User.query.filter_by(id=target_user_id, is_active=True).first()
    if target_user is None:
        raise PermissionErrorDomain("Target user not found.", 404)

    if target_user.id == doc.owner_id:
        raise ValidationError("The document owner already has full access.")

    existing = DocumentPermission.query.filter_by(
        document_id=doc.id, user_id=target_user.id
    ).first()
    if existing is not None:
        old_permission = existing.permission
        existing.permission = permission
        existing.granted_by = actor.id
        if old_permission != permission:
            record_audit_event(
                actor_id=actor.id,
                action="PERMISSION_CHANGE",
                document_id=doc.id,
                metadata={
                    "owner_id": doc.owner_id,
                    "target_user_id": target_user.id,
                    "target_username": target_user.username,
                    "old_permission": old_permission,
                    "new_permission": permission,
                },
            )
        db.session.commit()
        return existing, False

    perm = DocumentPermission(
        document_id=doc.id,
        user_id=target_user.id,
        permission=permission,
        granted_by=actor.id,
    )
    db.session.add(perm)
    record_audit_event(
        actor_id=actor.id,
        action="DOCUMENT_SHARE",
        document_id=doc.id,
        metadata={
            "owner_id": doc.owner_id,
            "target_user_id": target_user.id,
            "target_username": target_user.username,
            "permission": permission,
        },
    )
    db.session.commit()
    return perm, True


def revoke_share(actor: User, document_id: str, target_user_id: str) -> None:
    """Immediately revoke a recipient's access to a document (owner or ADMIN only)."""
    doc = db.session.get(Document, document_id)
    if doc is None:
        raise PermissionErrorDomain("Document not found.", 404)

    if not can_manage_document(actor, doc):
        raise PermissionErrorDomain(
            "Only the document owner or an admin can revoke access.", 403
        )

    perm = DocumentPermission.query.filter_by(
        document_id=doc.id, user_id=target_user_id
    ).first()
    if perm is None:
        raise PermissionErrorDomain("Sharing permission not found.", 404)

    revoked_permission = perm.permission
    target_username = perm.user.username if perm.user else None
    db.session.delete(perm)
    record_audit_event(
        actor_id=actor.id,
        action="DOCUMENT_REVOKE",
        document_id=doc.id,
        metadata={
            "owner_id": doc.owner_id,
            "target_user_id": target_user_id,
            "target_username": target_username,
            "revoked_permission": revoked_permission,
        },
    )
    db.session.commit()
