"""Stage 8 tests: append-only SHA-256 hash-chained audit logs, triggers, and tamper detection."""

import io

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, InternalError, OperationalError

from app.extensions import db
from app.models import AuditLog, User
from app.services.audit_service import verify_audit_chain
from app.services.storage_service import StorageError
from app.utils.db_triggers import drop_audit_triggers, install_audit_triggers
from app.utils.security import hash_password


def _register_and_login(client, username: str, email: str, password: str = "Password123"):
    reg = client.post(
        "/api/auth/register",
        json={"username": username, "email": email, "password": password},
    )
    assert reg.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={"identifier": email, "password": password},
    )
    assert login.status_code == 200
    return reg.get_json()["user"]


def test_all_eight_events_chain_cleanly_without_duplicates_and_survive_delete(app):
    alice_client = app.test_client()
    bob_client = app.test_client()

    _register_and_login(alice_client, "alice", "alice@example.com")
    bob = _register_and_login(bob_client, "bob", "bob@example.com")

    # Upload
    up = alice_client.post(
        "/api/documents",
        data={"title": "Audit Doc", "file": (io.BytesIO(b"audit-bytes"), "audit.txt")},
        content_type="multipart/form-data",
    )
    assert up.status_code == 201
    doc_id = up.get_json()["document"]["id"]

    # Share VIEW -> Change to DOWNLOAD -> Patch same DOWNLOAD (no duplicate) -> View -> Download -> Revoke -> Delete
    assert (
        alice_client.post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": bob["id"], "permission": "VIEW"},
        ).status_code
        == 201
    )
    assert (
        alice_client.patch(
            f"/api/documents/{doc_id}/shares/{bob['id']}",
            json={"permission": "DOWNLOAD"},
        ).status_code
        == 200
    )
    assert (
        alice_client.patch(
            f"/api/documents/{doc_id}/shares/{bob['id']}",
            json={"permission": "DOWNLOAD"},
        ).status_code
        == 200
    )
    assert bob_client.get(f"/api/documents/{doc_id}/view").status_code == 200
    assert bob_client.get(f"/api/documents/{doc_id}/download").status_code == 200
    assert alice_client.delete(f"/api/documents/{doc_id}/shares/{bob['id']}").status_code == 200
    assert alice_client.delete(f"/api/documents/{doc_id}").status_code == 200

    with app.app_context():
        entries = AuditLog.query.order_by(AuditLog.seq.asc()).all()
        actions = [e.action for e in entries]
        assert actions == [
            "LOGIN_SUCCESS",
            "LOGIN_SUCCESS",
            "DOCUMENT_UPLOAD",
            "DOCUMENT_SHARE",
            "PERMISSION_CHANGE",
            "DOCUMENT_VIEW",
            "DOCUMENT_DOWNLOAD",
            "DOCUMENT_REVOKE",
            "DOCUMENT_DELETE",
        ]
        for idx, entry in enumerate(entries):
            assert entry.seq == idx + 1
            if idx > 0:
                assert entry.prev_hash == entries[idx - 1].current_hash

        verification = verify_audit_chain()
        assert verification["valid"] is True
        assert verification["total_events"] == 9
        assert verification["errors"] == []


def test_failed_and_denied_operations_do_not_create_false_audit_entries(app, storage_backend):
    alice_client = app.test_client()
    bob_client = app.test_client()

    _register_and_login(alice_client, "alice", "alice@example.com")
    bob = _register_and_login(bob_client, "bob", "bob@example.com")

    # Failed login must not produce LOGIN_SUCCESS
    assert (
        bob_client.post(
            "/api/auth/login",
            json={"identifier": "bob@example.com", "password": "WrongPassword1"},
        ).status_code
        == 401
    )

    up = alice_client.post(
        "/api/documents",
        data={"title": "Private", "file": (io.BytesIO(b"secret"), "secret.txt")},
        content_type="multipart/form-data",
    )
    doc_id = up.get_json()["document"]["id"]

    # Denied view/download/share/delete by Bob
    assert bob_client.get(f"/api/documents/{doc_id}/view").status_code == 403
    assert bob_client.get(f"/api/documents/{doc_id}/download").status_code == 403
    assert (
        bob_client.post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": bob["id"], "permission": "DOWNLOAD"},
        ).status_code
        == 403
    )
    assert bob_client.delete(f"/api/documents/{doc_id}").status_code == 403

    # Simulate storage outage on download -> must NOT log DOCUMENT_VIEW
    storage_backend.objects.clear()
    assert alice_client.get(f"/api/documents/{doc_id}/view").status_code == 404

    with app.app_context():
        actions = [e.action for e in AuditLog.query.order_by(AuditLog.seq.asc()).all()]
        assert actions == ["LOGIN_SUCCESS", "LOGIN_SUCCESS", "DOCUMENT_UPLOAD"]
        assert verify_audit_chain()["valid"] is True


def test_audit_logs_immutable_via_api_and_mysql_triggers_and_detects_tampering(app):
    alice_client = app.test_client()
    _register_and_login(alice_client, "alice", "alice@example.com")

    # API mutation methods are not allowed
    assert alice_client.put("/api/audit-logs").status_code == 405
    assert alice_client.patch("/api/audit-logs").status_code == 405
    assert alice_client.delete("/api/audit-logs").status_code == 405

    with app.app_context():
        entry = AuditLog.query.first()
        assert entry is not None
        entry_id = entry.id

        # PostgreSQL BEFORE UPDATE and BEFORE DELETE triggers block direct SQL modification
        with pytest.raises((OperationalError, InternalError, DBAPIError)) as upd_exc:
            db.session.execute(
                text("UPDATE audit_logs SET action = 'DOCUMENT_DELETE' WHERE id = :id"),
                {"id": entry_id},
            )
        assert "append-only" in str(upd_exc.value).lower()
        db.session.rollback()

        with pytest.raises((OperationalError, InternalError, DBAPIError)) as del_exc:
            db.session.execute(
                text("DELETE FROM audit_logs WHERE id = :id"),
                {"id": entry_id},
            )
        assert "append-only" in str(del_exc.value).lower()
        db.session.rollback()
        db.session.remove()

        # Simulate offline/privileged DB tampering by dropping triggers temporarily
        try:
            with db.engine.begin() as conn:
                drop_audit_triggers(conn)
                conn.execute(
                    text("UPDATE audit_logs SET action = 'DOCUMENT_DELETE' WHERE id = :id"),
                    {"id": entry_id},
                )
            tampered_result = verify_audit_chain()
            assert tampered_result["valid"] is False
            assert any("Tampering detected" in err for err in tampered_result["errors"])
        finally:
            db.session.remove()
            with db.engine.begin() as conn:
                install_audit_triggers(conn)


def test_audit_log_viewing_permissions_for_owner_non_owner_and_admin(app):
    alice_client = app.test_client()
    bob_client = app.test_client()
    admin_client = app.test_client()

    _register_and_login(alice_client, "alice", "alice@example.com")
    bob = _register_and_login(bob_client, "bob", "bob@example.com")

    with app.app_context():
        admin = User(
            username="admin_user",
            email="admin@example.com",
            password_hash=hash_password("AdminPass123"),
            role="ADMIN",
            is_active=True,
        )
        db.session.add(admin)
        db.session.commit()

    assert (
        admin_client.post(
            "/api/auth/login",
            json={"identifier": "admin@example.com", "password": "AdminPass123"},
        ).status_code
        == 200
    )

    up = alice_client.post(
        "/api/documents",
        data={"title": "Audit Scope", "file": (io.BytesIO(b"data"), "doc.txt")},
        content_type="multipart/form-data",
    )
    doc_id = up.get_json()["document"]["id"]
    assert (
        alice_client.post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": bob["id"], "permission": "VIEW"},
        ).status_code
        == 201
    )

    # Alice sees only her document events (not global logins)
    alice_logs = alice_client.get("/api/audit-logs")
    assert alice_logs.status_code == 200
    alice_actions = [e["action"] for e in alice_logs.get_json()["audit_logs"]]
    assert set(alice_actions) == {"DOCUMENT_UPLOAD", "DOCUMENT_SHARE"}

    # Bob cannot read Alice's document audit logs or verify global chain
    assert bob_client.get(f"/api/audit-logs?document_id={doc_id}").status_code == 403
    assert bob_client.get("/api/audit-logs").get_json()["audit_logs"] == []
    assert bob_client.get("/api/audit-logs/verify").status_code == 403

    # Admin sees all events across app and can verify hash chain
    admin_logs = admin_client.get("/api/audit-logs")
    assert admin_logs.status_code == 200
    assert len(admin_logs.get_json()["audit_logs"]) >= 5

    verify_resp = admin_client.get("/api/audit-logs/verify")
    assert verify_resp.status_code == 200
    assert verify_resp.get_json()["valid"] is True
