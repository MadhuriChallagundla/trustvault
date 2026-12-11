"""Stage 5 tests: document sharing, user search, permission updates, and owner-only guards."""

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


def _upload_doc(client, title="Confidential Spec"):
    resp = client.post(
        "/api/documents",
        data={"title": title, "file": (io.BytesIO(b"spec-bytes"), "spec.txt")},
        content_type="multipart/form-data",
    )
    assert resp.status_code == 201
    return resp.get_json()["document"]["id"]


def test_owner_can_search_share_and_update_permission(app):
    alice_client = app.test_client()
    bob_client = app.test_client()

    _register_and_login(alice_client, "alice", "alice@example.com")
    bob = _register_and_login(bob_client, "bob", "bob@example.com")

    doc_id = _upload_doc(alice_client)

    # Alice searches for Bob
    search_resp = alice_client.get("/api/users/search?q=bob")
    assert search_resp.status_code == 200
    assert [u["id"] for u in search_resp.get_json()["users"]] == [bob["id"]]

    # Alice grants VIEW permission
    grant_resp = alice_client.post(
        f"/api/documents/{doc_id}/shares",
        json={"user_id": bob["id"], "permission": "VIEW"},
    )
    assert grant_resp.status_code == 201
    assert grant_resp.get_json()["share"]["permission"] == "VIEW"

    # Alice upgrades Bob to DOWNLOAD via PATCH
    patch_resp = alice_client.patch(
        f"/api/documents/{doc_id}/shares/{bob['id']}",
        json={"permission": "DOWNLOAD"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.get_json()["share"]["permission"] == "DOWNLOAD"

    # Shares list, Alice's shared_by_me, and Bob's shared_with_me all reflect DOWNLOAD
    shares_resp = alice_client.get(f"/api/documents/{doc_id}/shares")
    assert shares_resp.status_code == 200
    assert len(shares_resp.get_json()["shares"]) == 1
    assert shares_resp.get_json()["shares"][0]["permission"] == "DOWNLOAD"

    alice_docs = alice_client.get("/api/documents").get_json()
    assert len(alice_docs["shared_by_me"]) == 1
    bob_docs = bob_client.get("/api/documents").get_json()
    assert len(bob_docs["shared_with_me"]) == 1
    assert bob_docs["shared_with_me"][0]["permission"] == "DOWNLOAD"


def test_non_owner_cannot_view_or_modify_sharing_permissions(app):
    alice_client = app.test_client()
    bob_client = app.test_client()
    charlie_client = app.test_client()

    alice = _register_and_login(alice_client, "alice", "alice@example.com")
    bob = _register_and_login(bob_client, "bob", "bob@example.com")
    charlie = _register_and_login(charlie_client, "charlie", "charlie@example.com")

    doc_id = _upload_doc(alice_client)
    assert (
        alice_client.post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": bob["id"], "permission": "VIEW"},
        ).status_code
        == 201
    )

    # Charlie (unauthorised) cannot grant himself access or list shares
    assert charlie_client.get(f"/api/documents/{doc_id}/shares").status_code == 403
    assert (
        charlie_client.post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": charlie["id"], "permission": "DOWNLOAD"},
        ).status_code
        == 403
    )

    # Bob (recipient with VIEW) cannot escalate his own permission or share with Charlie
    assert bob_client.get(f"/api/documents/{doc_id}/shares").status_code == 403
    assert (
        bob_client.patch(
            f"/api/documents/{doc_id}/shares/{bob['id']}",
            json={"permission": "DOWNLOAD"},
        ).status_code
        == 403
    )
    assert (
        bob_client.post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": charlie["id"], "permission": "VIEW"},
        ).status_code
        == 403
    )

    # Owner cannot share with herself or assign invalid permission
    assert (
        alice_client.post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": alice["id"], "permission": "VIEW"},
        ).status_code
        == 400
    )
    assert (
        alice_client.post(
            f"/api/documents/{doc_id}/shares",
            json={"user_id": charlie["id"], "permission": "ADMIN"},
        ).status_code
        == 400
    )
