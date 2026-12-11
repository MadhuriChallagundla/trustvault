"""Reusable authentication and role-authorisation decorators."""

from functools import wraps

from flask import g, jsonify, session

from app.models.user import User


def login_required(view_func):
    """Authenticate the current user from the server-side session."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"error": "Authentication required."}), 401

        user = User.query.filter_by(id=user_id, is_active=True).first()
        if user is None:
            session.clear()
            return jsonify({"error": "Authentication required."}), 401

        g.current_user = user
        return view_func(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles: str):
    """Require an authenticated user holding one of the specified roles."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(*args, **kwargs):
            if g.current_user.role not in allowed_roles:
                return jsonify({"error": "Insufficient permissions."}), 403
            return view_func(*args, **kwargs)

        return wrapped

    return decorator
