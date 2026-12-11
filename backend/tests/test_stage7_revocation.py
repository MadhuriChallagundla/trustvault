"""Stage 7 tests: immediate access revocation and owner-only revocation checks."""

import io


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


def test_immediate_revocation_blocks_next_view_download_and_metadata_requests(app):
    alice_client = app.test_client()
    bob_client = app.test_client()
    charlie_client = app.test_client()

    _register_and_login(alice_client, "alice", "alice@example.com")
    bob = _register_and_login(bob_client, "bob", "bob@example.com")
    _register_and_login(charlie_client, "charlie", "charlie@example.com")

    secret_bytes = b"Confidential Acquisition Plan 2026"
    upload_resp = alice_client.post(
        "/api/documents",
        data={
            "title": "Acquisition Plan",
            "file": (io.BytesIO(secret_bytes), "plan.txt"),
        },
        content_type="multipart/form-data",
    )
    assert upload_resp.status_code == 201
    doc_id = upload_resp.get_json()["document"]["id"]

    # Grant DOWNLOAD access to Bob
    assert (
        alice_client.post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": bob["id"], "permission": "DOWNLOAD"},
        ).status_code
        == 201
    )

    view_url = f"/api/documents/{doc_id}/view"
    download_url = f"/api/documents/{doc_id}/download"
    meta_url = f"/api/documents/{doc_id}"

    # Verify Bob currently succeeds on all endpoints
    assert bob_client.get(meta_url).status_code == 200
    assert bob_client.get(view_url).data == secret_bytes
    assert bob_client.get(download_url).data == secret_bytes

    # Non-owners cannot revoke Bob's share
    assert charlie_client.delete(f"/api/documents/{doc_id}/shares/{bob['id']}").status_code == 403
    assert bob_client.delete(f"/api/documents/{doc_id}/shares/{bob['id']}").status_code == 403

    # Alice revokes Bob's access
    revoke_resp = alice_client.delete(f"/api/documents/{doc_id}/shares/{bob['id']}")
    assert revoke_resp.status_code == 200

    # Bob's very next requests using the exact previously-used URLs must fail immediately
    for url in (meta_url, view_url, download_url):
        resp = bob_client.get(url)
        assert resp.status_code == 403
        assert secret_bytes not in resp.data

    assert bob_client.get("/api/documents").get_json()["shared_with_me"] == []
    assert alice_client.get("/api/documents").get_json()["shared_by_me"] == []
