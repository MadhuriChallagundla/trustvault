"""Document upload, listing, metadata, and deletion routes."""

from flask import Blueprint, Response, g, jsonify, request

from app.services.document_service import (
    DocumentError,
    delete_owned_document,
    fetch_document_content,
    get_authorized_document,
    list_user_document_sections,
    serialize_document,
    upload_document,
)
from app.services.storage_service import StorageError
from app.utils.auth_decorators import login_required
from app.utils.validators import ValidationError

documents_bp = Blueprint("documents", __name__, url_prefix="/api/documents")


@documents_bp.post("")
@login_required
def create_document():
    """Upload a confidential document to private storage and persist metadata."""
    file_storage = request.files.get("file")
    title = request.form.get("title")
    description = request.form.get("description")

    try:
        doc = upload_document(g.current_user, file_storage, title, description)
    except (ValidationError, DocumentError, StorageError) as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return (
        jsonify({"document": serialize_document(doc, permission="OWNER", shared_count=0)}),
        201,
    )


@documents_bp.get("")
@login_required
def list_documents():
    """List owned, shared-with-me, and shared-by-me document sections."""
    sections = list_user_document_sections(g.current_user)
    return jsonify(sections), 200


@documents_bp.get("/<document_id>")
@login_required
def get_document_details(document_id: str):
    """Return authorized document metadata without exposing storage paths."""
    try:
        doc, effective_perm = get_authorized_document(g.current_user, document_id)
    except DocumentError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    shared_count = len(doc.permissions) if doc.owner_id == g.current_user.id else None
    return (
        jsonify(
            {
                "document": serialize_document(
                    doc, permission=effective_perm, shared_count=shared_count
                )
            }
        ),
        200,
    )


@documents_bp.delete("/<document_id>")
@login_required
def delete_document(document_id: str):
    """Delete an owned document (or admin override) from storage and MySQL."""
    try:
        delete_owned_document(g.current_user, document_id)
    except (DocumentError, StorageError) as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"message": "Document deleted successfully."}), 200


def _build_private_file_response(
    content: bytes, mime_type: str, filename: str, *, disposition: str
) -> Response:
    """Return a non-cacheable streamed file response through the backend."""
    resp = Response(content, status=200, mimetype=mime_type)
    resp.headers["Content-Disposition"] = f'{disposition}; filename="{filename}"'
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@documents_bp.get("/<document_id>/view")
@login_required
def view_document(document_id: str):
    """Stream an authorised document inline without exposing storage URLs."""
    try:
        doc, content, mime_type = fetch_document_content(
            g.current_user, document_id, require_download=False
        )
    except (DocumentError, StorageError) as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return _build_private_file_response(
        content, mime_type, doc.original_filename, disposition="inline"
    )


@documents_bp.get("/<document_id>/download")
@login_required
def download_document(document_id: str):
    """Stream a document as an attachment only for OWNER, DOWNLOAD, or ADMIN."""
    try:
        doc, content, mime_type = fetch_document_content(
            g.current_user, document_id, require_download=True
        )
    except (DocumentError, StorageError) as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return _build_private_file_response(
        content, mime_type, doc.original_filename, disposition="attachment"
    )
