"""Shared Pytest fixtures for PostgreSQL-backed TrustVault tests."""

import os
import re

import pytest
from sqlalchemy import event, text

from app import create_app
from app.extensions import db
from app.services.storage_service import StorageError
from app.utils.db_triggers import install_audit_triggers


class InMemoryPrivateStorage:
    """Deterministic private object storage mock for automated test isolation."""

    def __init__(self):
        self.objects: dict[str, tuple[bytes, str]] = {}

    def clear(self) -> None:
        self.objects.clear()

    def upload(self, storage_key: str, data: bytes, content_type: str) -> None:
        if storage_key in self.objects:
            raise StorageError("Object already exists.", 409)
        self.objects[storage_key] = (bytes(data), content_type)

    def download(self, storage_key: str) -> tuple[bytes, str]:
        if storage_key not in self.objects:
            raise StorageError("Document file not found in private storage.", 404)
        return self.objects[storage_key]

    def delete(self, storage_key: str) -> None:
        self.objects.pop(storage_key, None)


def _safe_test_schema() -> str:
    raw = os.getenv("TEST_DB_SCHEMA", "trustvault_test").strip()
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", raw):
        raise RuntimeError(f"Invalid TEST_DB_SCHEMA name: {raw!r}")
    if raw.lower() == "public":
        raise RuntimeError(
            "TEST_DB_SCHEMA must not be 'public' so test isolation never modifies production tables."
        )
    return raw


@pytest.fixture(scope="session")
def app():
    """Create a Flask app configured for isolated PostgreSQL integration testing."""
    app = create_app("testing")
    uri = app.config.get("SQLALCHEMY_DATABASE_URI")
    if not uri or not uri.startswith("postgresql"):
        pytest.fail(
            "TEST_DATABASE_URL must be configured in .env pointing to a PostgreSQL database "
            "(e.g. postgresql+psycopg://...)."
        )

    test_schema = _safe_test_schema()
    app.extensions["storage_backend"] = InMemoryPrivateStorage()

    with app.app_context():
        # Create isolated test schema if needed and bind search_path on every pooled connection
        with db.engine.begin() as conn:
            conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{test_schema}"'))

        @event.listens_for(db.engine, "connect")
        def _set_search_path(dbapi_conn, _connection_record):
            with dbapi_conn.cursor() as cur:
                cur.execute(f'SET search_path TO "{test_schema}"')
            # Commit immediately so subsequent test rollbacks never revert search_path to public
            dbapi_conn.commit()

        # Dispose initial connections so all pooled connections pick up the test search_path
        db.engine.dispose()

        db.session.execute(text("SELECT 1"))
        db.session.commit()
        db.drop_all()
        db.create_all()
        with db.engine.begin() as conn:
            install_audit_triggers(conn)
        db.session.remove()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture(autouse=True)
def clean_tables(app):
    """Truncate test-schema tables between tests while keeping audit triggers intact."""
    with app.app_context():
        app.extensions["storage_backend"].clear()
        table_list = ", ".join(f'"{t.name}"' for t in reversed(db.metadata.sorted_tables))
        if table_list:
            db.session.execute(text(f"TRUNCATE TABLE {table_list} RESTART IDENTITY CASCADE"))
        db.session.commit()
        db.session.remove()
        yield
        db.session.remove()


@pytest.fixture()
def client(app):
    """Return a Flask test client."""
    return app.test_client()


@pytest.fixture()
def storage_backend(app):
    """Return the active in-memory private storage backend for test assertions."""
    return app.extensions["storage_backend"]
