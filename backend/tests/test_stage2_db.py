"""Stage 2 tests: Flask app factory, MySQL connection, schema constraints, and relationships."""

import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError, OperationalError

from app.extensions import db
from app.models import AuditChainState, AuditLog, Document, DocumentPermission, User


def test_health_endpoint_connects_to_mysql(client):
    """GET /api/health returns 200 when MySQL is reachable."""
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok", "database": "connected"}


def test_expected_tables_exist(app):
    """Verify all core Stage 2 MySQL tables are created."""
    with app.app_context():
        table_names = set(inspect(db.engine).get_table_names())
        assert {
            "users",
            "documents",
            "document_permissions",
            "audit_logs",
            "audit_chain_state",
        }.issubset(table_names)


def test_user_unique_and_role_constraints(app):
    """MySQL enforces unique email/username and valid role CHECK constraint."""
    with app.app_context():
        alice = User(
            username="alice",
            email="alice@example.com",
            password_hash="placeholder-hash",
            role="USER",
        )
        db.session.add(alice)
        db.session.commit()

        dup_email = User(
            username="alice2",
            email="alice@example.com",
            password_hash="placeholder-hash",
            role="USER",
        )
        db.session.add(dup_email)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()

        bad_role = User(
            username="mallory",
            email="mallory@example.com",
            password_hash="placeholder-hash",
            role="SUPERADMIN",
        )
        db.session.add(bad_role)
        with pytest.raises((IntegrityError, OperationalError)) as exc_info:
            db.session.commit()
        assert "ck_users_role" in str(exc_info.value)
        db.session.rollback()


def test_document_and_permission_constraints(app):
    """MySQL enforces unique (document_id, user_id), permission values, and positive size."""
    with app.app_context():
        alice = User(username="alice", email="alice@example.com", password_hash="h")
        bob = User(username="bob", email="bob@example.com", password_hash="h")
        db.session.add_all([alice, bob])
        db.session.flush()

        doc = Document(
            owner_id=alice.id,
            title="Q4 Report",
            original_filename="q4.pdf",
            mime_type="application/pdf",
            size_bytes=1024,
            storage_key=f"{alice.id}/doc-1",
        )
        db.session.add(doc)
        db.session.flush()

        perm = DocumentPermission(
            document_id=doc.id,
            user_id=bob.id,
            permission="VIEW",
            granted_by=alice.id,
        )
        db.session.add(perm)
        db.session.commit()

        # Duplicate permission row for same (document, user) must fail
        dup_perm = DocumentPermission(
            document_id=doc.id,
            user_id=bob.id,
            permission="DOWNLOAD",
            granted_by=alice.id,
        )
        db.session.add(dup_perm)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()

        # Invalid permission level must fail CHECK constraint
        bad_perm = DocumentPermission(
            document_id=doc.id,
            user_id=alice.id,
            permission="ADMIN",
            granted_by=alice.id,
        )
        db.session.add(bad_perm)
        with pytest.raises((IntegrityError, OperationalError)) as exc_info:
            db.session.commit()
        assert "ck_document_permissions_level" in str(exc_info.value)
        db.session.rollback()

        # Zero-byte document must fail CHECK constraint
        bad_doc = Document(
            owner_id=alice.id,
            title="Empty",
            original_filename="empty.txt",
            mime_type="text/plain",
            size_bytes=0,
            storage_key=f"{alice.id}/doc-0",
        )
        db.session.add(bad_doc)
        with pytest.raises((IntegrityError, OperationalError)) as exc_info:
            db.session.commit()
        assert "ck_documents_size_positive" in str(exc_info.value)
        db.session.rollback()
