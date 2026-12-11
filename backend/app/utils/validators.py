"""Input validation helpers for TrustVault endpoints."""

import re

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,50}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

ALLOWED_DOCUMENT_MIME_TYPES = {
    "application/pdf",
    "text/plain",
    "text/csv",
    "text/markdown",
    "application/json",
    "image/png",
    "image/jpeg",
    "image/webp",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


class ValidationError(ValueError):
    """Raised when user-supplied input fails schema or format validation."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def validate_username(raw: object) -> str:
    """Validate and normalize a username."""
    if not isinstance(raw, str):
        raise ValidationError("Username must be a string.")
    username = raw.strip()
    if not USERNAME_RE.fullmatch(username):
        raise ValidationError(
            "Username must be 3-50 characters and contain only letters, digits, '_', '.', or '-'."
        )
    return username


def validate_email(raw: object) -> str:
    """Validate and normalize an email address."""
    if not isinstance(raw, str):
        raise ValidationError("Email must be a string.")
    email = raw.strip().lower()
    if not email or len(email) > 255 or not EMAIL_RE.fullmatch(email):
        raise ValidationError("Please provide a valid email address.")
    return email


def validate_password(raw: object) -> str:
    """Enforce password length and complexity requirements."""
    if not isinstance(raw, str):
        raise ValidationError("Password must be a string.")
    if len(raw) < 8 or len(raw) > 128:
        raise ValidationError("Password must be between 8 and 128 characters.")
    if not any(ch.isalpha() for ch in raw) or not any(ch.isdigit() for ch in raw):
        raise ValidationError("Password must contain at least one letter and one digit.")
    return raw


def validate_document_title(raw: object) -> str:
    """Validate document title."""
    if not isinstance(raw, str):
        raise ValidationError("Document title is required.")
    title = raw.strip()
    if not title or len(title) > 200:
        raise ValidationError("Document title must be between 1 and 200 characters.")
    return title


def validate_document_description(raw: object) -> str | None:
    """Validate optional document description."""
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ValidationError("Description must be text.")
    desc = raw.strip()
    if not desc:
        return None
    if len(desc) > 2000:
        raise ValidationError("Description cannot exceed 2000 characters.")
    return desc
