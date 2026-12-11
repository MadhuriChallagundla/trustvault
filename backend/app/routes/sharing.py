"""Document sharing and user lookup API routes."""

from flask import Blueprint, g, jsonify, request

from app.services.permission_service import (
    PermissionErrorDomain,
    grant_or_update_share,
    list_document_shares,
    revoke_share,
    search_shareable_users,
    serialize_share,
)
from app.utils.auth_decorators import login_required
from app.utils.validators import ValidationError

sharing_bp = Blueprint("sharing", __name__, url_prefix="/api")


@sharing_bp.get("/users/search")
@login_required
def search_users():
    """Search active registered users for document sharing."""
    query = request.args.get("q", "")
    users = search_shareable_users(g.current_user, query)
    return jsonify({"users": users}), 200


@sharing_bp.get("/documents/<document_id>/shares")
@login_required
def get_shares(document_id: str):
    """List current sharing permissions on a document (owner/admin only)."""
    try:
        shares = list_document_shares(g.current_user, document_id)
    except PermissionErrorDomain as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"shares": [serialize_share(s) for s in shares]}), 200


@sharing_bp.post("/documents/<document_id>/shares")
@login_required
def create_or_update_share(document_id: str):
    """Grant or update VIEW/DOWNLOAD permission for a user (owner/admin only)."""
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    try:
        perm, created = grant_or_update_share(
            g.current_user,
            document_id,
            payload.get("user_id"),
            payload.get("permission"),
        )
    except (ValidationError, PermissionErrorDomain) as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"share": serialize_share(perm)}), 201 if created else 200


@sharing_bp.patch("/documents/<document_id>/shares/<target_user_id>")
@login_required
def update_share_permission(document_id: str, target_user_id: str):
    """Update an existing share's permission level (owner/admin only)."""
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    try:
        perm, created = grant_or_update_share(
            g.current_user,
            document_id,
            target_user_id,
            payload.get("permission"),
        )
    except (ValidationError, PermissionErrorDomain) as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"share": serialize_share(perm)}), 201 if created else 200


@sharing_bp.delete("/documents/<document_id>/shares/<target_user_id>")
@login_required
def delete_share(document_id: str, target_user_id: str):
    """Immediately revoke a recipient's permission (owner/admin only)."""
    try:
        revoke_share(g.current_user, document_id, target_user_id)
    except PermissionErrorDomain as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"message": "Access revoked immediately."}), 200
