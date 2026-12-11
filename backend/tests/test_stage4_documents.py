"""Stage 4 tests: document upload, private storage isolation, metadata, and deletion."""

import io

from app.models import Document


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


def test_unauthenticated_document_endpoints_return_401(client):
    assert client.get("/api/documents").status_code == 401
    assert (
        client.post(
            "/api/documents",
            data={"title": "Secret", "file": (io.BytesIO(b"hello"), "secret.txt")},
            content_type="multipart/form-data",
        ).status_code
        == 401
    )
    assert client.get("/api/documents/nonexistent-id").status_code == 401
    assert client.delete("/api/documents/nonexistent-id").status_code == 401


def test_upload_stores_privately_with_non_predictable_key_and_hides_storage_path(
    client, app, storage_backend
):
    alice = _register_and_login(client, "alice", "alice@example.com")

    resp = client.post(
        "/api/documents",
        data={
            "title": "Board Minutes",
            "description": "Confidential Q4 notes",
            "file": (io.BytesIO(b"%PDF-1.4 confidential"), "board_minutes.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    doc_json = resp.get_json()["document"]
    assert doc_json["title"] == "Board Minutes"
    assert doc_json["permission"] == "OWNER"
    assert doc_json["is_shared"] is False
    assert "storage_key" not in doc_json
    assert "supabase" not in str(doc_json).lower()

    with app.app_context():
        db_doc = Document.query.filter_by(id=doc_json["id"]).first()
        assert db_doc is not None
        assert db_doc.storage_key.startswith(f"{alice['id']}/")
        assert "board_minutes" not in db_doc.storage_key
        assert db_doc.storage_key in storage_backend.objects


def test_private_by_default_and_owner_only_delete(app, storage_backend):
    alice_client = app.test_client()
    charlie_client = app.test_client()

    _register_and_login(alice_client, "alice", "alice@example.com")
    _register_and_login(charlie_client, "charlie", "charlie@example.com")

    upload_resp = alice_client.post(
        "/api/documents",
        data={
            "title": "Alice Secret",
            "file": (io.BytesIO(b"top secret"), "secret.txt"),
        },
        content_type="multipart/form-data",
    )
    doc_id = upload_resp.get_json()["document"]["id"]

    # Charlie cannot see Alice's private document in listing or metadata endpoint
    assert charlie_client.get("/api/documents").get_json()["owned"] == []
    assert charlie_client.get("/api/documents").get_json()["shared_with_me"] == []
    assert charlie_client.get(f"/api/documents/{doc_id}").status_code == 403

    # Charlie cannot delete Alice's document
    assert charlie_client.delete(f"/api/documents/{doc_id}").status_code == 403
    assert len(storage_backend.objects) == 1

    # Alice can delete her own document and storage object is removed
    assert alice_client.delete(f"/api/documents/{doc_id}").status_code == 200
    assert len(storage_backend.objects) == 0
    assert alice_client.get(f"/api/documents/{doc_id}").status_code == 404


def test_upload_validation_rejects_empty_and_disallowed_file_types(client):
    _register_and_login(client, "alice", "alice@example.com")

    empty_resp = client.post(
        "/api/documents",
        data={"title": "Empty", "file": (io.BytesIO(b""), "empty.txt")},
        content_type="multipart/form-data",
    )
    assert empty_resp.status_code == 400

    exe_resp = client.post(
        "/api/documents",
        data={
            "title": "Malware",
            "file": (io.BytesIO(b"MZ..."), "payload.exe"),
        },
        content_type="multipart/form-data",
    )
    assert exe_resp.status_code == 400
