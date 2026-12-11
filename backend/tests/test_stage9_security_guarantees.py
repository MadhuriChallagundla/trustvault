"""Stage 9 comprehensive security guarantee tests (G1, G2, G3, G4, G5)
using Alice (owner), Bob (recipient), Charlie (unauthorised), and Admin.
"""

import io

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, InternalError, OperationalError

from app.extensions import db
from app.models import AuditLog, User
from app.services.audit_service import verify_audit_chain
from app.utils.db_triggers import drop_audit_triggers, install_audit_triggers
from app.utils.security import hash_password


def _setup_actors(app):
    """Create and authenticate Alice (owner), Bob (recipient), Charlie (unauthorised), and Admin."""
    alice_client = app.test_client()
    bob_client = app.test_client()
    charlie_client = app.test_client()
    admin_client = app.test_client()
    anon_client = app.test_client()

    actors = {}
    for name, client in (
        ("alice", alice_client),
        ("bob", bob_client),
        ("charlie", charlie_client),
    ):
        reg = client.post(
            "/api/auth/register",
            json={
                "username": name,
                "email": f"{name}@example.com",
                "password": "Password123",
            },
        )
        assert reg.status_code == 201
        login = client.post(
            "/api/auth/login",
            json={"identifier": f"{name}@example.com", "password": "Password123"},
        )
        assert login.status_code == 200
        actors[name] = {"client": client, "user": reg.get_json()["user"]}

    with app.app_context():
        admin_user = User(
            username="admin",
            email="admin@example.com",
            password_hash=hash_password("AdminPass123"),
            role="ADMIN",
            is_active=True,
        )
        db.session.add(admin_user)
        db.session.commit()
        admin_id = admin_user.id

    admin_login = admin_client.post(
        "/api/auth/login",
        json={"identifier": "admin@example.com", "password": "AdminPass123"},
    )
    assert admin_login.status_code == 200
    actors["admin"] = {"client": admin_client, "user": {"id": admin_id, "role": "ADMIN"}}
    actors["anon"] = {"client": anon_client, "user": None}
    return actors


def _upload_as_alice(alice_client, title="Secret Merger", content=b"CONFIDENTIAL_BYTES_123"):
    resp = alice_client.post(
        "/api/documents",
        data={"title": title, "file": (io.BytesIO(content), "merger.pdf")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    return resp.get_json()["document"]


def test_g1_no_unauthorised_access(app, storage_backend):
    """G1: Unauthenticated and unauthorised users cannot read private docs or guess IDs/storage paths."""
    actors = _setup_actors(app)
    payload = b"%PDF-1.4 G1_SECRET_DOCUMENT"
    doc = _upload_as_alice(actors["alice"]["client"], content=payload)
    doc_id = doc["id"]

    # Metadata never leaks storage keys or Supabase URLs
    assert "storage_key" not in doc
    assert "supabase" not in str(doc).lower()
    assert len(storage_backend.objects) == 1

    # Unauthenticated access is rejected on all document endpoints
    for endpoint in (
        f"/api/documents/{doc_id}",
        f"/api/documents/{doc_id}/view",
        f"/api/documents/{doc_id}/download",
        f"/api/documents/{doc_id}/shares",
    ):
        r = actors["anon"]["client"].get(endpoint)
        assert r.status_code == 401
        assert payload not in r.data

    # Charlie (unauthorised) cannot access Alice's private document directly via API
    for endpoint in (
        f"/api/documents/{doc_id}",
        f"/api/documents/{doc_id}/view",
        f"/api/documents/{doc_id}/download",
    ):
        r = actors["charlie"]["client"].get(endpoint)
        assert r.status_code == 403
        assert payload not in r.data

    # Guessing / modifying document IDs fails cleanly without exposing data
    guessed_id = doc_id[:-4] + ("0000" if doc_id[-4:] != "0000" else "1111")
    for endpoint in (
        f"/api/documents/{guessed_id}",
        f"/api/documents/{guessed_id}/view",
        f"/api/documents/{guessed_id}/download",
    ):
        r = actors["charlie"]["client"].get(endpoint)
        assert r.status_code in (403, 404)
        assert payload not in r.data


def test_g2_immediate_revocation_and_old_link_denial(app):
    """G2: Revoking Bob immediately denies next view, download, and saved-link requests."""
    actors = _setup_actors(app)
    payload = b"G2_REVOCATION_PAYLOAD"
    doc = _upload_as_alice(actors["alice"]["client"], content=payload)
    doc_id = doc["id"]
    bob_id = actors["bob"]["user"]["id"]

    assert (
        actors["alice"]["client"]
        .post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": bob_id, "permission": "DOWNLOAD"},
        )
        .status_code
        == 201
    )

    saved_view_link = f"/api/documents/{doc_id}/view"
    saved_dl_link = f"/api/documents/{doc_id}/download"
    saved_meta_link = f"/api/documents/{doc_id}"

    # Verify Bob currently succeeds
    assert actors["bob"]["client"].get(saved_view_link).data == payload
    assert actors["bob"]["client"].get(saved_dl_link).data == payload

    # Alice revokes Bob
    assert (
        actors["alice"]["client"]
        .delete(f"/api/documents/{doc_id}/shares/{bob_id}")
        .status_code
        == 200
    )

    # Next requests using saved links are immediately refused
    for old_link in (saved_meta_link, saved_view_link, saved_dl_link):
        r = actors["bob"]["client"].get(old_link)
        assert r.status_code == 403
        assert payload not in r.data


def test_g3_view_vs_download_permission_enforcement(app):
    """G3: VIEW denies download; DOWNLOAD allows download; changes apply immediately."""
    actors = _setup_actors(app)
    payload = b"G3_PERMISSION_PAYLOAD"
    doc = _upload_as_alice(actors["alice"]["client"], content=payload)
    doc_id = doc["id"]
    bob_id = actors["bob"]["user"]["id"]

    assert (
        actors["alice"]["client"]
        .post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": bob_id, "permission": "VIEW"},
        )
        .status_code
        == 201
    )

    view_r = actors["bob"]["client"].get(f"/api/documents/{doc_id}/view")
    assert view_r.status_code == 200
    assert view_r.data == payload
    assert "no-store" in view_r.headers["Cache-Control"]

    dl_r = actors["bob"]["client"].get(f"/api/documents/{doc_id}/download")
    assert dl_r.status_code == 403
    assert payload not in dl_r.data

    # Upgrade to DOWNLOAD -> immediately works; downgrade back to VIEW -> immediately blocked
    assert (
        actors["alice"]["client"]
        .patch(
            f"/api/documents/{doc_id}/shares/{bob_id}",
            json={"permission": "DOWNLOAD"},
        )
        .status_code
        == 200
    )
    assert actors["bob"]["client"].get(f"/api/documents/{doc_id}/download").data == payload

    assert (
        actors["alice"]["client"]
        .patch(
            f"/api/documents/{doc_id}/shares/{bob_id}",
            json={"permission": "VIEW"},
        )
        .status_code
        == 200
    )
    downgraded = actors["bob"]["client"].get(f"/api/documents/{doc_id}/download")
    assert downgraded.status_code == 403
    assert payload not in downgraded.data


def test_g4_owner_only_operations_admin_access_and_privilege_escalation(app):
    """G4: Only owner/admin can share/revoke/delete; ordinary users cannot escalate to ADMIN."""
    actors = _setup_actors(app)
    doc = _upload_as_alice(actors["alice"]["client"])
    doc_id = doc["id"]
    bob_id = actors["bob"]["user"]["id"]
    charlie_id = actors["charlie"]["user"]["id"]

    # Bob & Charlie cannot share, revoke, or delete Alice's document
    assert (
        actors["charlie"]["client"]
        .post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": charlie_id, "permission": "DOWNLOAD"},
        )
        .status_code
        == 403
    )
    assert actors["charlie"]["client"].delete(f"/api/documents/{doc_id}").status_code == 403

    assert (
        actors["alice"]["client"]
        .post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": bob_id, "permission": "VIEW"},
        )
        .status_code
        == 201
    )
    assert (
        actors["bob"]["client"]
        .delete(f"/api/documents/{doc_id}/shares/{bob_id}")
        .status_code
        == 403
    )

    # Ordinary users cannot escalate role or access /api/admin/* endpoints
    assert actors["charlie"]["client"].patch("/api/auth/me", json={"role": "ADMIN"}).status_code == 403
    assert actors["bob"]["client"].get("/api/admin/overview").status_code == 403
    assert actors["bob"]["client"].get("/api/admin/users").status_code == 403
    assert actors["bob"]["client"].get("/api/admin/documents").status_code == 403

    # Admin CAN inspect platform overview, users, documents, and manage sharing/deletion if needed
    assert actors["admin"]["client"].get("/api/admin/overview").status_code == 200
    assert len(actors["admin"]["client"].get("/api/admin/users").get_json()["users"]) == 4
    assert len(actors["admin"]["client"].get("/api/admin/documents").get_json()["documents"]) == 1
    assert (
        actors["admin"]["client"]
        .delete(f"/api/documents/{doc_id}/shares/{bob_id}")
        .status_code
        == 200
    )


def test_g5_tamper_evident_audit_deletion_and_reordering_detection(app):
    """G5: Audit trail resists API/SQL edits and detects deletion and reordering tampering."""
    actors = _setup_actors(app)
    doc = _upload_as_alice(actors["alice"]["client"])
    doc_id = doc["id"]
    bob_id = actors["bob"]["user"]["id"]

    assert (
        actors["alice"]["client"]
        .post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": bob_id, "permission": "VIEW"},
        )
        .status_code
        == 201
    )
    assert actors["bob"]["client"].get(f"/api/documents/{doc_id}/view").status_code == 200
    # Denied download must NOT generate DOCUMENT_DOWNLOAD
    assert actors["bob"]["client"].get(f"/api/documents/{doc_id}/download").status_code == 403

    with app.app_context():
        entries = AuditLog.query.order_by(AuditLog.seq.asc()).all()
        assert len(entries) == 7  # 4 logins + upload + share + view
        assert all(e.action != "DOCUMENT_DOWNLOAD" for e in entries)
        assert verify_audit_chain()["valid"] is True

        second_id = entries[1].id
        third_id = entries[2].id

        # Direct SQL update/delete blocked by PostgreSQL triggers
        with pytest.raises((OperationalError, InternalError, DBAPIError)):
            db.session.execute(
                text("DELETE FROM audit_logs WHERE id = :id"), {"id": second_id}
            )
        db.session.rollback()
        db.session.remove()

        # Simulate privileged tampering: delete a middle row and verify chain fails
        try:
            with db.engine.begin() as conn:
                drop_audit_triggers(conn)
                conn.execute(
                    text("DELETE FROM audit_logs WHERE id = :id"), {"id": second_id}
                )
            res_deleted = verify_audit_chain()
            assert res_deleted["valid"] is False
            assert len(res_deleted["errors"]) > 0

            # Also test reordering (swapping seq numbers breaks chain)
            with db.engine.begin() as conn:
                conn.execute(
                    text("UPDATE audit_logs SET seq = 99 WHERE id = :id"),
                    {"id": third_id},
                )
            res_reordered = verify_audit_chain()
            assert res_reordered["valid"] is False
        finally:
            db.session.remove()
            with db.engine.begin() as conn:
                install_audit_triggers(conn)
