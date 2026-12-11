"""Authentication API routes."""

from flask import Blueprint, g, jsonify, request, session
from flask_wtf.csrf import generate_csrf

from app.extensions import limiter
from app.services.audit_service import record_audit_event
from app.services.auth_service import (
    AuthError,
    authenticate_user,
    register_user,
    serialize_user,
    update_user_profile,
)
from app.utils.auth_decorators import login_required
from app.utils.validators import ValidationError

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.get("/csrf-token")
def get_csrf_token():
    """Issue a CSRF token bound to the current server-side session."""
    token = generate_csrf()
    return jsonify({"csrf_token": token}), 200


@auth_bp.post("/register")
@limiter.limit("10 per minute")
def register():
    """Register a new standard USER account."""
    payload = request.get_json(silent=True)
    try:
        user = register_user(payload)
    except (ValidationError, AuthError) as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"user": serialize_user(user)}), 201


@auth_bp.post("/login")
@limiter.limit("10 per minute")
def login():
    """Authenticate credentials and issue a regenerated server-side session."""
    payload = request.get_json(silent=True)
    try:
        user = authenticate_user(payload)
    except (ValidationError, AuthError) as exc:
        return jsonify({"error": exc.message}), exc.status_code

    # Preserve CSRF secret if any, clear stale auth state, and rotate session ID
    session.clear()
    session.regenerate = True
    session.permanent = True
    session["user_id"] = user.id
    session["role"] = user.role

    record_audit_event(
        actor_id=user.id,
        action="LOGIN_SUCCESS",
        metadata={"username": user.username, "role": user.role},
        commit=True,
    )

    return jsonify({"user": serialize_user(user)}), 200


@auth_bp.post("/logout")
@login_required
def logout():
    """Revoke the server-side session immediately."""
    session.clear()
    return jsonify({"message": "Logged out successfully."}), 200


@auth_bp.get("/me")
@login_required
def get_me():
    """Return the authenticated user's profile."""
    return jsonify({"user": serialize_user(g.current_user)}), 200


@auth_bp.patch("/me")
@login_required
def patch_me():
    """Update the authenticated user's allowed profile fields."""
    payload = request.get_json(silent=True)
    try:
        updated = update_user_profile(g.current_user, payload)
    except (ValidationError, AuthError) as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"user": serialize_user(updated)}), 200
