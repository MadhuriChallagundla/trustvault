"""Application configuration classes for TrustVault (Supabase PostgreSQL + Psycopg 3)."""

import os
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qsl, urlparse, urlunparse

from dotenv import load_dotenv

# Load .env from project root (D:\TrustVault\.env) if present
PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


def normalize_postgres_uri(uri: str | None) -> str | None:
    """Normalize postgres:// or postgresql:// URIs to use the Psycopg 3 driver."""
    if not uri:
        return None
    cleaned = uri.strip()
    if cleaned.startswith("postgres://"):
        return cleaned.replace("postgres://", "postgresql+psycopg://", 1)
    if cleaned.startswith("postgresql+psycopg2://"):
        return cleaned.replace("postgresql+psycopg2://", "postgresql+psycopg://", 1)
    if cleaned.startswith("postgresql://"):
        return cleaned.replace("postgresql://", "postgresql+psycopg://", 1)
    return cleaned


def is_localhost_uri(uri: str | None) -> bool:
    """Return True if URI is missing or targets a loopback/localhost host."""
    if not uri:
        return True
    parsed = urlparse(uri)
    host = (parsed.hostname or "").strip().lower()
    return host in ("", "localhost", "127.0.0.1", "::1")


def _uri_has_sslmode(uri: str | None) -> bool:
    if not uri:
        return False
    parsed = urlparse(uri)
    return any(k.lower() == "sslmode" for k, _ in parse_qsl(parsed.query))


def build_engine_options(uri: str | None, *, is_production: bool = False) -> dict:
    """Build SQLAlchemy engine options compatible with Supabase PostgreSQL & PgBouncer."""
    connect_args: dict = {
        # Disable server-side prepared statements for Supabase Transaction Pooler (port 6543) compatibility
        "prepare_threshold": None,
    }

    if uri and not _uri_has_sslmode(uri):
        env_sslmode = os.getenv("DB_SSLMODE", "").strip()
        if env_sslmode:
            connect_args["sslmode"] = env_sslmode
        elif is_production or not is_localhost_uri(uri):
            connect_args["sslmode"] = "require"

    ssl_root_cert = os.getenv("DB_SSL_ROOT_CERT", "").strip()
    if ssl_root_cert:
        cert_path = Path(ssl_root_cert)
        if not cert_path.is_absolute():
            cert_path = PROJECT_ROOT / cert_path
        if cert_path.is_file():
            connect_args["sslrootcert"] = str(cert_path)

    return {
        "pool_pre_ping": True,
        "pool_recycle": 300,
        "connect_args": connect_args,
    }


_DEV_URI = normalize_postgres_uri(os.getenv("DATABASE_URL"))
_TEST_URI = normalize_postgres_uri(os.getenv("TEST_DATABASE_URL"))


def parse_frontend_origins(raw: str | None) -> list[str]:
    """Parse comma-separated allowed frontend origins (no trailing slashes)."""
    if not raw:
        return []
    return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]


_PROD_ORIGINS = parse_frontend_origins(os.getenv("FRONTEND_ORIGINS"))


class BaseConfig:
    """Shared defaults across all environments."""

    SECRET_KEY = os.getenv("SECRET_KEY", "dev-insecure-change-me")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }

    # Cookie & Session security defaults
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = os.getenv("SESSION_COOKIE_SAMESITE", "Lax")
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    PERMANENT_SESSION_LIFETIME = timedelta(
        minutes=int(os.getenv("SESSION_LIFETIME_MINUTES", "60"))
    )

    # Allow cross-origin HTTPS SPAs (e.g., Vercel -> Render) to validate via X-CSRFToken header
    WTF_CSRF_SSL_STRICT = False
    FRONTEND_ORIGINS = _PROD_ORIGINS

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
    SQLALCHEMY_ENGINE_OPTIONS = build_engine_options(_DEV_URI, is_production=False)
    FRONTEND_ORIGINS = parse_frontend_origins(
        os.getenv("FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    )


class TestingConfig(BaseConfig):
    """Automated PostgreSQL-backed test configuration."""

    TESTING = True
    WTF_CSRF_ENABLED = False
    SQLALCHEMY_DATABASE_URI = _TEST_URI
    SQLALCHEMY_ENGINE_OPTIONS = build_engine_options(_TEST_URI, is_production=False)
    RATELIMIT_ENABLED = False


class ProductionConfig(BaseConfig):
    """Hardened production configuration for Render + Supabase PostgreSQL."""

    DEBUG = False
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    # Cross-site Vercel -> Render requests require SameSite=None; Secure cookies
    SESSION_COOKIE_SAMESITE = os.getenv(
        "SESSION_COOKIE_SAMESITE", "None" if _PROD_ORIGINS else "Lax"
    )
    SQLALCHEMY_DATABASE_URI = _DEV_URI
    SQLALCHEMY_ENGINE_OPTIONS = build_engine_options(_DEV_URI, is_production=True)


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
