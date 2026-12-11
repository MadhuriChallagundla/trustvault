"""Stage 6 tests: server-side document viewing, downloading, and cache-control headers."""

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


def test_view_vs_download_permissions_and_non_cacheable_headers(app):
    alice_client = app.test_client()
    bob_client = app.test_client()
    charlie_client = app.test_client()
    anon_client = app.test_client()

    _register_and_login(alice_client, "alice", "alice@example.com")
    bob = _register_and_login(bob_client, "bob", "bob@example.com")
    _register_and_login(charlie_client, "charlie", "charlie@example.com")

    payload_bytes = b"%PDF-1.4 TrustVault Top Secret Contents"
    upload_resp = alice_client.post(
        "/api/documents",
        data={
            "title": "Merger Brief",
            "file": (io.BytesIO(payload_bytes), "merger.pdf"),
        },
        content_type="multipart/form-data",
    )
    assert upload_resp.status_code == 201
    doc_id = upload_resp.get_json()["document"]["id"]

    # Unauthenticated requests must fail with 401
    assert anon_client.get(f"/api/documents/{doc_id}/view").status_code == 401
    assert anon_client.get(f"/api/documents/{doc_id}/download").status_code == 401

    # Owner can view inline and download as attachment with no-store headers
    owner_view = alice_client.get(f"/api/documents/{doc_id}/view")
    assert owner_view.status_code == 200
    assert owner_view.data == payload_bytes
    assert "inline" in owner_view.headers["Content-Disposition"]
    assert "no-store" in owner_view.headers["Cache-Control"]
    assert owner_view.headers["X-Content-Type-Options"] == "nosniff"

    owner_dl = alice_client.get(f"/api/documents/{doc_id}/download")
    assert owner_dl.status_code == 200
    assert owner_dl.data == payload_bytes
    assert "attachment" in owner_dl.headers["Content-Disposition"]
    assert "no-store" in owner_dl.headers["Cache-Control"]

    # Share VIEW with Bob -> Bob can /view, CANNOT /download
    assert (
        alice_client.post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": bob["id"], "permission": "VIEW"},
        ).status_code
        == 201
    )

    bob_view = bob_client.get(f"/api/documents/{doc_id}/view")
    assert bob_view.status_code == 200
    assert bob_view.data == payload_bytes
    assert "inline" in bob_view.headers["Content-Disposition"]

    bob_dl_denied = bob_client.get(f"/api/documents/{doc_id}/download")
    assert bob_dl_denied.status_code == 403
    assert payload_bytes not in bob_dl_denied.data

    # Upgrade Bob to DOWNLOAD -> Bob can now /download immediately
    assert (
        alice_client.patch(
            f"/api/documents/{doc_id}/shares/{bob['id']}",
            json={"permission": "DOWNLOAD"},
        ).status_code
        == 200
    )
    bob_dl_ok = bob_client.get(f"/api/documents/{doc_id}/download")
    assert bob_dl_ok.status_code == 200
    assert bob_dl_ok.data == payload_bytes

    # Unauthorised Charlie is blocked on both endpoints
    charlie_view = charlie_client.get(f"/api/documents/{doc_id}/view")
    charlie_dl = charlie_client.get(f"/api/documents/{doc_id}/download")
    assert charlie_view.status_code == 403
    assert charlie_dl.status_code == 403
    assert payload_bytes not in charlie_view.data
    assert payload_bytes not in charlie_dl.data

    # Nonexistent ID returns 404
    assert alice_client.get("/api/documents/00000000-0000-0000-0000-000000000000/view").status_code == 404
