"""Application configuration classes for TrustVault."""

import base64
import os
import re
import ssl
import textwrap
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from dotenv import load_dotenv

# Load .env from project root (D:\TrustVault\.env) if present
PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

_PEM_BLOCK_RE = re.compile(
    r"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----",
    re.DOTALL,
)


def _normalize_pem_text(raw: str) -> str:
    """Normalize raw, \\n-escaped, space-flattened, or base64-encoded PEM certificates."""
    cleaned = raw.strip().strip('"').strip("'").replace("\\n", "\n").replace("\\r", "")

    if "-----BEGIN CERTIFICATE-----" not in cleaned:
        try:
            decoded = base64.b64decode(re.sub(r"\s+", "", cleaned), validate=True).decode(
                "utf-8", errors="ignore"
            )
            if "-----BEGIN CERTIFICATE-----" in decoded:
                cleaned = decoded
        except Exception:
            pass

    blocks = _PEM_BLOCK_RE.findall(cleaned)
    if not blocks:
        raise ValueError(
            "MYSQL_SSL_CA_PEM does not contain a PEM certificate "
            "(expected '-----BEGIN CERTIFICATE-----...-----END CERTIFICATE-----' or base64-encoded PEM)."
        )

    formatted_blocks = []
    for body in blocks:
        compact = re.sub(r"\s+", "", body)
        wrapped = "\n".join(textwrap.wrap(compact, 64))
        formatted_blocks.append(
            f"-----BEGIN CERTIFICATE-----\n{wrapped}\n-----END CERTIFICATE-----"
        )
    return "\n".join(formatted_blocks) + "\n"


def _parse_mysql_uri(uri: str | None) -> tuple[str | None, bool]:
    """Normalize mysql:// to mysql+pymysql:// and strip unsupported ssl-mode query params."""
    if not uri:
        return None, False

    if uri.startswith("mysql://"):
        uri = uri.replace("mysql://", "mysql+pymysql://", 1)

    parsed = urlparse(uri)
    query_items = parse_qsl(parsed.query, keep_blank_values=True)
    ssl_required = os.getenv("MYSQL_SSL_REQUIRED", "false").lower() == "true"
    filtered_items: list[tuple[str, str]] = []

    for key, value in query_items:
        lower_key = key.lower()
        if lower_key in ("ssl-mode", "ssl_mode"):
            if value.upper() in ("REQUIRED", "VERIFY_CA", "VERIFY_IDENTITY"):
                ssl_required = True
            continue
        filtered_items.append((key, value))

    cleaned = urlunparse(parsed._replace(query=urlencode(filtered_items)))
    return cleaned, ssl_required


def _build_engine_options(ssl_required: bool) -> dict:
    """Build SQLAlchemy engine options with optional TLS for cloud MySQL."""
    options: dict = {
        "pool_pre_ping": True,
        "pool_recycle": 45,
    }
    ssl_ca = os.getenv("MYSQL_SSL_CA", "").strip()
    ssl_ca_pem = os.getenv("MYSQL_SSL_CA_PEM", "").strip()

    if ssl_ca:
        ca_path = Path(ssl_ca)
        if not ca_path.is_absolute():
            ca_path = PROJECT_ROOT / ca_path
        if ca_path.is_file():
            options["connect_args"] = {"ssl": {"ca": str(ca_path)}}
            return options

    if ssl_ca_pem:
        pem_text = _normalize_pem_text(ssl_ca_pem)
        ctx = ssl.create_default_context(cadata=pem_text)
        options["connect_args"] = {"ssl": ctx}
    elif ssl_required:
        try:
            import certifi

            ctx = ssl.create_default_context(cafile=certifi.where())
            options["connect_args"] = {"ssl": ctx}
        except Exception:
            options["connect_args"] = {"ssl": {}}

    return options


_DEV_URI, _DEV_SSL = _parse_mysql_uri(os.getenv("DATABASE_URL"))
_TEST_URI, _TEST_SSL = _parse_mysql_uri(os.getenv("TEST_DATABASE_URL"))


class BaseConfig:
    """Shared defaults across all environments."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-insecure-change-me")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 45,
    }

    # Cookie & Session security defaults
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    PERMANENT_SESSION_LIFETIME = timedelta(
        minutes=int(os.getenv("SESSION_LIFETIME_MINUTES", "60"))
    )

    # Request size limit (default 10 MB)
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH_MB", "10")) * 1024 * 1024

    # Supabase private storage configuration (backend-only)
    SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
    SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    SUPABASE_BUCKET = os.getenv("SUPABASE_BUCKET", "trustvault-documents")

    # Rate limiting storage
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", "memory://")


class DevelopmentConfig(BaseConfig):
    """Local development configuration."""

    DEBUG = True
    SQLALCHEMY_DATABASE_URI = _DEV_URI
    SQLALCHEMY_ENGINE_OPTIONS = _build_engine_options(_DEV_SSL)


class TestingConfig(BaseConfig):
    """Automated MySQL-backed test configuration."""

    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = _TEST_URI
    SQLALCHEMY_ENGINE_OPTIONS = _build_engine_options(_TEST_SSL)
    RATELIMIT_ENABLED = False


class ProductionConfig(BaseConfig):
    """Hardened production configuration for Render deployment."""

    DEBUG = False
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
    SQLALCHEMY_DATABASE_URI = _DEV_URI
    SQLALCHEMY_ENGINE_OPTIONS = _build_engine_options(_DEV_SSL or True)


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
