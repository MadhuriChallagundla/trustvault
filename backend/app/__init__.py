"""Flask application factory for TrustVault."""

import os
from pathlib import Path

from flask import Flask, jsonify, make_response, request, send_from_directory
from flask_wtf.csrf import CSRFError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.middleware.proxy_fix import ProxyFix

from app.config import CONFIG_MAP, is_localhost_uri
from app.extensions import csrf, db, limiter, migrate
from app.utils.session_interface import MySQLSessionInterface

FRONTEND_DIST_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def create_app(
    config_name: str | None = None, config_overrides: dict | None = None
) -> Flask:
    """Create and configure a Flask application instance."""
    env_name = config_name or os.getenv("FLASK_ENV", "development")
    config_cls = CONFIG_MAP.get(env_name)
    if config_cls is None:
        raise ValueError(f"Unsupported FLASK_ENV / config_name: {env_name!r}")

    flask_app = Flask(__name__)
    flask_app.config.from_object(config_cls)
    if config_overrides:
        flask_app.config.update(config_overrides)

    if env_name == "production":
        if (
            not flask_app.config.get("SECRET_KEY")
            or flask_app.config["SECRET_KEY"] == "dev-insecure-change-me"
        ):
            raise RuntimeError("SECRET_KEY must be set to a strong secret in production.")
        prod_uri = flask_app.config.get("SQLALCHEMY_DATABASE_URI")
        if not prod_uri:
            raise RuntimeError("DATABASE_URL must be set in production.")
        if is_localhost_uri(prod_uri):
            raise RuntimeError(
                "Production DATABASE_URL cannot point to localhost or loopback addresses."
            )
        flask_app.wsgi_app = ProxyFix(
            flask_app.wsgi_app, x_for=1, x_proto=1, x_host=1
        )
    elif not flask_app.config.get("SQLALCHEMY_DATABASE_URI"):
        missing_var = "TEST_DATABASE_URL" if env_name == "testing" else "DATABASE_URL"
        raise RuntimeError(
            f"{missing_var} is not set. Create D:\\TrustVault\\.env from .env.example "
            f"and configure your Supabase PostgreSQL connection string."
        )

    flask_app.session_interface = MySQLSessionInterface()

    db.init_app(flask_app)
    migrate.init_app(flask_app, db)
    csrf.init_app(flask_app)
    limiter.enabled = flask_app.config.get("RATELIMIT_ENABLED", True)
    limiter.init_app(flask_app)

    # Register all models so SQLAlchemy and Flask-Migrate detect every table
    from app import models  # noqa: F401
    from app.routes.admin import admin_bp
    from app.routes.audit import audit_bp
    from app.routes.auth import auth_bp
    from app.routes.documents import documents_bp
    from app.routes.sharing import sharing_bp

    flask_app.register_blueprint(auth_bp)
    flask_app.register_blueprint(documents_bp)
    flask_app.register_blueprint(sharing_bp)
    flask_app.register_blueprint(audit_bp)
    flask_app.register_blueprint(admin_bp)

    @flask_app.errorhandler(CSRFError)
    def handle_csrf_error(exc):
        return jsonify({"error": f"CSRF validation failed: {exc.description}"}), 400

    @flask_app.errorhandler(429)
    def handle_rate_limit(exc):
        return jsonify({"error": "Too many requests. Please try again later."}), 429

    @flask_app.before_request
    def handle_cors_preflight():
        if request.method == "OPTIONS" and request.path.startswith("/api/"):
            origin = (request.headers.get("Origin") or "").rstrip("/")
            allowed = set(flask_app.config.get("FRONTEND_ORIGINS") or [])
            if origin and origin in allowed:
                resp = make_response("", 204)
                return resp
        return None

    @flask_app.after_request
    def apply_security_headers(response):
        origin = (request.headers.get("Origin") or "").rstrip("/")
        allowed = set(flask_app.config.get("FRONTEND_ORIGINS") or [])
        if origin and origin in allowed:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
            response.headers["Access-Control-Allow-Headers"] = (
                "Content-Type, X-CSRFToken, Authorization"
            )
            response.headers["Access-Control-Allow-Methods"] = (
                "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            )
            response.headers["Access-Control-Expose-Headers"] = "Content-Disposition"
            response.headers.add("Vary", "Origin")

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    @flask_app.get("/api/health")
    def health_check():
        """Verify application and MySQL database connectivity."""
        try:
            db.session.execute(text("SELECT 1"))
            return jsonify({"status": "ok", "database": "connected"}), 200
        except SQLAlchemyError:
            return jsonify({"status": "error", "database": "unavailable"}), 503

    @flask_app.get("/")
    @flask_app.get("/<path:path>")
    def serve_frontend(path: str = ""):
        """Serve the built React SPA in production while keeping /api/* strictly JSON."""
        if path == "api" or path.startswith("api/"):
            return jsonify({"error": "Endpoint not found."}), 404

        if FRONTEND_DIST_DIR.exists():
            candidate = (FRONTEND_DIST_DIR / path).resolve()
            if (
                path
                and candidate.is_file()
                and FRONTEND_DIST_DIR.resolve() in candidate.parents
            ):
                return send_from_directory(FRONTEND_DIST_DIR, path)
            index_file = FRONTEND_DIST_DIR / "index.html"
            if index_file.is_file():
                return send_from_directory(FRONTEND_DIST_DIR, "index.html")

        return jsonify({"service": "TrustVault API", "status": "ok"}), 200

    @flask_app.cli.command("create-admin")
    def create_admin_command():
        """Create or promote an ADMIN account interactively via Flask CLI."""
        import click
        from app.models.user import User
        from app.utils.security import hash_password
        from app.utils.validators import validate_email, validate_password, validate_username

        username = validate_username(click.prompt("Admin username"))
        email = validate_email(click.prompt("Admin email"))
        existing = User.query.filter(
            (User.email == email) | (User.username == username)
        ).first()
        if existing is not None:
            existing.role = "ADMIN"
            existing.is_active = True
            db.session.commit()
            click.echo(f"Promoted existing user {existing.username} ({existing.email}) to ADMIN.")
            return

        password = validate_password(
            click.prompt("Admin password", hide_input=True, confirmation_prompt=True)
        )
        admin = User(
            username=username,
            email=email,
            password_hash=hash_password(password),
            role="ADMIN",
            is_active=True,
        )
        db.session.add(admin)
        db.session.commit()
        click.echo(f"Created ADMIN user {admin.username} ({admin.email}).")

    return flask_app
