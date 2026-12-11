"""Administrator oversight endpoints (strictly ADMIN role only)."""

from flask import Blueprint, g, jsonify, request

from app.extensions import db
from app.models.document import Document
from app.models.document_permission import DocumentPermission
from app.models.user import User
from app.services.audit_service import verify_audit_chain
from app.services.auth_service import serialize_user
from app.services.document_service import serialize_document
from app.utils.auth_decorators import roles_required

admin_bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@admin_bp.get("/overview")
@roles_required("ADMIN")
def admin_overview():
    """Return system-wide counts and audit chain integrity status."""
    integrity = verify_audit_chain()
    return (
        jsonify(
            {
                "stats": {
                    "users": User.query.count(),
                    "documents": Document.query.count(),
                    "active_shares": DocumentPermission.query.count(),
                    "audit_events": integrity["total_events"],
                },
                "audit_integrity": integrity,
            }
        ),
        200,
    )


@admin_bp.get("/users")
@roles_required("ADMIN")
def list_all_users():
    """List all registered accounts for administrative oversight."""
    users = User.query.order_by(User.created_at.desc()).all()
    return jsonify({"users": [serialize_user(u) for u in users]}), 200


@admin_bp.patch("/users/<user_id>/status")
@roles_required("ADMIN")
def toggle_user_status(user_id: str):
    """Enable or disable a user account (cannot deactivate self)."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("is_active"), bool):
        return jsonify({"error": "Boolean field 'is_active' is required."}), 400

    target = db.session.get(User, user_id)
    if target is None:
        return jsonify({"error": "User not found."}), 404

    if target.id == g.current_user.id and not payload["is_active"]:
        return jsonify({"error": "Administrators cannot deactivate their own account."}), 400

    target.is_active = payload["is_active"]
    db.session.commit()
    return jsonify({"user": serialize_user(target)}), 200


@admin_bp.get("/documents")
@roles_required("ADMIN")
def list_all_documents():
    """List all documents across the platform for administrative review."""
    docs = Document.query.order_by(Document.created_at.desc()).all()
    return (
        jsonify(
            {
                "documents": [
                    serialize_document(doc, permission="ADMIN", shared_count=len(doc.permissions))
                    for doc in docs
                ]
            }
        ),
        200,
    )
