"""Authentication and user profile service logic."""

from sqlalchemy import or_

from app.extensions import db
from app.models.user import User
from app.utils.security import hash_password, needs_password_rehash, verify_password
from app.utils.validators import (
    ValidationError,
    validate_email,
    validate_password,
    validate_username,
)


class AuthError(Exception):
    """Domain error raised for authentication or privilege failures."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def serialize_user(user: User) -> dict:
    """Return safe public user fields (never expose password_hash)."""
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() + "Z",
    }


def register_user(data: dict) -> User:
    """Register a standard USER account using Argon2id password hashing."""
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")

    if "role" in data or "is_active" in data:
        raise AuthError("Privileged fields cannot be set during registration.", 403)

    username = validate_username(data.get("username"))
    email = validate_email(data.get("email"))
    password = validate_password(data.get("password"))

    existing = User.query.filter(
        or_(User.email == email, User.username == username)
    ).first()
    if existing is not None:
        if existing.email == email:
            raise AuthError("An account with this email already exists.", 409)
        raise AuthError("This username is already taken.", 409)

    user = User(
        username=username,
        email=email,
        password_hash=hash_password(password),
        role="USER",
        is_active=True,
    )
    db.session.add(user)
    db.session.commit()
    return user


def authenticate_user(data: dict) -> User:
    """Verify credentials against MySQL and return the authenticated user."""
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")

    raw_identifier = data.get("identifier") or data.get("email") or data.get("username")
    raw_password = data.get("password")

    if not isinstance(raw_identifier, str) or not isinstance(raw_password, str):
        raise ValidationError("Identifier and password are required.")

    identifier = raw_identifier.strip()
    if not identifier or not raw_password:
        raise ValidationError("Identifier and password are required.")

    normalized_email = identifier.lower()
    user = User.query.filter(
        or_(User.email == normalized_email, User.username == identifier)
    ).first()

    if user is None or not verify_password(user.password_hash, raw_password):
        raise AuthError("Invalid credentials.", 401)

    if not user.is_active:
        raise AuthError("Account is disabled.", 403)

    if needs_password_rehash(user.password_hash):
        user.password_hash = hash_password(raw_password)
        db.session.commit()

    return user


def update_user_profile(user: User, data: dict) -> User:
    """Update allowed profile fields; block role or privilege escalation."""
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")

    if "role" in data or "is_active" in data:
        raise AuthError("You cannot modify role or account status.", 403)

    if "username" in data:
        new_username = validate_username(data["username"])
        conflict = User.query.filter(
            User.username == new_username, User.id != user.id
        ).first()
        if conflict is not None:
            raise AuthError("This username is already taken.", 409)
        user.username = new_username

    if "email" in data:
        new_email = validate_email(data["email"])
        conflict = User.query.filter(
            User.email == new_email, User.id != user.id
        ).first()
        if conflict is not None:
            raise AuthError("An account with this email already exists.", 409)
        user.email = new_email

    if "new_password" in data:
        current_password = data.get("current_password")
        if not isinstance(current_password, str) or not verify_password(
            user.password_hash, current_password
        ):
            raise AuthError("Current password is incorrect.", 401)
        user.password_hash = hash_password(validate_password(data["new_password"]))

    db.session.commit()
    return user
