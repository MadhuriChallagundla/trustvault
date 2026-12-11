"""Document management and ownership authorisation service."""

import mimetypes
import uuid

from flask import current_app
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models.document import Document
from app.models.document_permission import DocumentPermission
from app.models.user import User
from app.services.audit_service import record_audit_event
from app.services.permission_service import (
    can_download_document,
    can_manage_document,
    can_view_document,
    get_effective_permission,
)
from app.services.storage_service import StorageError, get_storage_service
from app.utils.validators import (
    ALLOWED_DOCUMENT_MIME_TYPES,
    ValidationError,
    validate_document_description,
    validate_document_title,
)


class DocumentError(Exception):
    """Domain error for document access, upload, or lifecycle failures."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def serialize_document(
    doc: Document,
    *,
    permission: str | None = None,
    shared_count: int | None = None,
) -> dict:
    """Return safe document metadata (never expose storage_key or storage URLs)."""
    data = {
        "id": doc.id,
        "owner_id": doc.owner_id,
        "owner_username": doc.owner.username if doc.owner else None,
        "title": doc.title,
        "description": doc.description,
        "original_filename": doc.original_filename,
        "mime_type": doc.mime_type,
        "size_bytes": doc.size_bytes,
        "created_at": doc.created_at.isoformat() + "Z",
        "updated_at": doc.updated_at.isoformat() + "Z",
    }
    if permission is not None:
        data["permission"] = permission
    if shared_count is not None:
        data["shared_count"] = shared_count
        data["is_shared"] = shared_count > 0
    return data


def _resolve_mime_type(filename: str, provided_mime: str | None) -> str:
    """Determine and validate MIME type against allowlist."""
    cleaned = (provided_mime or "").split(";")[0].strip().lower()
    if cleaned in ("", "application/octet-stream"):
        guessed, _ = mimetypes.guess_type(filename)
        cleaned = (guessed or "").lower()

    if cleaned not in ALLOWED_DOCUMENT_MIME_TYPES:
        raise ValidationError(
            "Unsupported file type. Allowed formats: PDF, TXT, CSV, MD, JSON, PNG, JPEG, WEBP, DOC/DOCX, XLS/XLSX."
        )
    return cleaned


def upload_document(
    owner: User,
    file_storage,
    title_raw: object,
    description_raw: object = None,
) -> Document:
    """Validate, upload privately to Supabase Storage, and persist metadata in MySQL."""
    title = validate_document_title(title_raw)
    description = validate_document_description(description_raw)

    if file_storage is None or not getattr(file_storage, "filename", ""):
        raise ValidationError("A document file is required.")

    safe_name = secure_filename(file_storage.filename) or "document"
    raw_bytes = file_storage.read()
    if not raw_bytes:
        raise ValidationError("Uploaded file cannot be empty.")

    max_bytes = current_app.config.get("MAX_CONTENT_LENGTH", 10 * 1024 * 1024)
    if len(raw_bytes) > max_bytes:
        raise ValidationError("File exceeds maximum allowed size.", 413)

    mime_type = _resolve_mime_type(safe_name, getattr(file_storage, "mimetype", None))

    doc_id = str(uuid.uuid4())
    # Non-predictable UUID object key; never includes original filename
    storage_key = f"{owner.id}/{uuid.uuid4()}"

    storage = get_storage_service()
    storage.upload(storage_key, raw_bytes, mime_type)

    doc = Document(
        id=doc_id,
        owner_id=owner.id,
        title=title,
        description=description,
        original_filename=safe_name,
        mime_type=mime_type,
        size_bytes=len(raw_bytes),
        storage_key=storage_key,
    )
    try:
        db.session.add(doc)
        db.session.flush()
        record_audit_event(
            actor_id=owner.id,
            action="DOCUMENT_UPLOAD",
            document_id=doc.id,
            metadata={
                "owner_id": owner.id,
                "title": doc.title,
                "mime_type": doc.mime_type,
                "size_bytes": doc.size_bytes,
            },
        )
        db.session.commit()
    except Exception:
        db.session.rollback()
        # Clean up uploaded private object if MySQL commit fails
        try:
            storage.delete(storage_key)
        except StorageError:
            pass
        raise

    return doc


def list_user_document_sections(user: User) -> dict:
    """Return owned, shared_with_me, and shared_by_me document lists."""
    owned_docs = (
        Document.query.filter_by(owner_id=user.id)
        .order_by(Document.created_at.desc())
        .all()
    )
    owned_list = []
    shared_by_me_list = []
    for doc in owned_docs:
        share_count = len(doc.permissions)
        serialized = serialize_document(
            doc, permission="OWNER", shared_count=share_count
        )
        owned_list.append(serialized)
        if share_count > 0:
            shared_by_me_list.append(serialized)

    received_perms = (
        DocumentPermission.query.filter_by(user_id=user.id)
        .order_by(DocumentPermission.created_at.desc())
        .all()
    )
    shared_with_me_list = [
        serialize_document(perm.document, permission=perm.permission)
        for perm in received_perms
    ]

    return {
        "owned": owned_list,
        "shared_with_me": shared_with_me_list,
        "shared_by_me": shared_by_me_list,
    }


def get_authorized_document(user: User, document_id: str) -> tuple[Document, str]:
    """Retrieve a document only if user is owner, active recipient, or ADMIN."""
    doc = db.session.get(Document, document_id)
    if doc is None:
        raise DocumentError("Document not found.", 404)

    effective_perm = get_effective_permission(user, doc)
    if effective_perm is None:
        raise DocumentError("You do not have permission to access this document.", 403)

    return doc, effective_perm


def delete_owned_document(user: User, document_id: str) -> None:
    """Delete a document (only owner or ADMIN) and remove its private storage object."""
    doc = db.session.get(Document, document_id)
    if doc is None:
        raise DocumentError("Document not found.", 404)

    if not can_manage_document(user, doc):
        raise DocumentError("Only the document owner or an admin can delete this document.", 403)

    storage_key = doc.storage_key
    doc_id = doc.id
    doc_owner_id = doc.owner_id
    doc_title = doc.title
    orig_name = doc.original_filename

    storage = get_storage_service()
    storage.delete(storage_key)

    db.session.delete(doc)
    record_audit_event(
        actor_id=user.id,
        action="DOCUMENT_DELETE",
        document_id=doc_id,
        metadata={
            "owner_id": doc_owner_id,
            "title": doc_title,
            "original_filename": orig_name,
        },
    )
    db.session.commit()


def fetch_document_content(
    user: User, document_id: str, *, require_download: bool
) -> tuple[Document, bytes, str]:
    """Authorise VIEW or DOWNLOAD access and retrieve bytes from private storage."""
    doc = db.session.get(Document, document_id)
    if doc is None:
        raise DocumentError("Document not found.", 404)

    allowed = (
        can_download_document(user, doc)
        if require_download
        else can_view_document(user, doc)
    )
    if not allowed:
        if require_download and can_view_document(user, doc):
            raise DocumentError(
                "Your VIEW permission does not allow downloading this document.", 403
            )
        raise DocumentError("You do not have permission to access this document.", 403)

    storage = get_storage_service()
    content, content_type = storage.download(doc.storage_key)

    effective_perm = get_effective_permission(user, doc)
    record_audit_event(
        actor_id=user.id,
        action="DOCUMENT_DOWNLOAD" if require_download else "DOCUMENT_VIEW",
        document_id=doc.id,
        metadata={
            "owner_id": doc.owner_id,
            "title": doc.title,
            "effective_permission": effective_perm,
        },
        commit=True,
    )

    return doc, content, (doc.mime_type or content_type or "application/octet-stream")
