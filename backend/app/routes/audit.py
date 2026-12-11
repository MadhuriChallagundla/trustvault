"""Read-only audit log viewing and hash-chain verification routes."""

from flask import Blueprint, g, jsonify, request

from app.services.audit_service import (
    AuditError,
    list_audit_logs_for_user,
    serialize_audit_log,
    verify_audit_chain,
)
from app.utils.auth_decorators import login_required, roles_required

audit_bp = Blueprint("audit", __name__, url_prefix="/api/audit-logs")


@audit_bp.get("")
@login_required
def get_audit_logs():
    """Return read-only audit events (all for ADMIN; owned documents only for USER)."""
    document_id = request.args.get("document_id") or None
    action = request.args.get("action") or None
    try:
        entries = list_audit_logs_for_user(
            g.current_user, document_id=document_id, action=action
        )
    except AuditError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"audit_logs": [serialize_audit_log(e) for e in entries]}), 200


@audit_bp.get("/verify")
@roles_required("ADMIN")
def verify_audit_integrity():
    """Verify the entire SHA-256 hash chain (ADMIN only)."""
    result = verify_audit_chain()
    return jsonify(result), 200
