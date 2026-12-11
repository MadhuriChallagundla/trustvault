"""Stage 3 tests: registration, Argon2id hashing, server-side sessions, CSRF, and rate limiting."""

from app import create_app
from app.extensions import db
from app.models import User, UserSession
from app.utils.security import sha256_hex


def _register(client, username="alice", email="alice@example.com", password="Password123"):
    return client.post(
        "/api/auth/register",
        json={"username": username, "email": email, "password": password},
    )


def test_register_hashes_password_with_argon2id_and_forces_user_role(client, app):
    resp = _register(client)
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["user"]["username"] == "alice"
    assert body["user"]["email"] == "alice@example.com"
    assert body["user"]["role"] == "USER"
    assert "password_hash" not in body["user"]

    with app.app_context():
        user = User.query.filter_by(email="alice@example.com").first()
        assert user is not None
        assert user.password_hash.startswith("$argon2id$")


def test_register_rejects_privilege_escalation_and_duplicates(client, app):
    resp = client.post(
        "/api/auth/register",
        json={
            "username": "mallory",
            "email": "mallory@example.com",
            "password": "Password123",
            "role": "ADMIN",
        },
    )
    assert resp.status_code == 403
    with app.app_context():
        assert User.query.filter_by(email="mallory@example.com").first() is None

    assert _register(client).status_code == 201
    dup_email = _register(client, username="alice2", email="ALICE@example.com")
    assert dup_email.status_code == 409
    dup_user = _register(client, username="alice", email="other@example.com")
    assert dup_user.status_code == 409


def test_login_sets_httponly_cookie_and_persists_hashed_server_session(client, app):
    assert _register(client).status_code == 201

    resp = client.post(
        "/api/auth/login",
        json={"identifier": "alice@example.com", "password": "Password123"},
    )
    assert resp.status_code == 200
    assert resp.get_json()["user"]["username"] == "alice"

    set_cookie = resp.headers.get("Set-Cookie", "")
    assert "HttpOnly" in set_cookie
    assert "SameSite=Lax" in set_cookie

    cookie_val = client.get_cookie("session").value
    with app.app_context():
        # Raw cookie value must NOT appear as plaintext in user_sessions
        assert UserSession.query.filter_by(token_hash=cookie_val).first() is None
        stored = UserSession.query.filter_by(token_hash=sha256_hex(cookie_val)).first()
        assert stored is not None
        assert stored.is_revoked is False


def test_logout_invalidates_server_session_immediately(client, app):
    assert _register(client).status_code == 201
    assert (
        client.post(
            "/api/auth/login",
            json={"identifier": "alice", "password": "Password123"},
        ).status_code
        == 200
    )

    old_cookie = client.get_cookie("session").value
    assert client.get("/api/auth/me").status_code == 200

    logout_resp = client.post("/api/auth/logout")
    assert logout_resp.status_code == 200
    assert client.get("/api/auth/me").status_code == 401

    # Replaying the captured session cookie after logout must still be rejected
    client.set_cookie("session", old_cookie)
    assert client.get("/api/auth/me").status_code == 401
    with app.app_context():
        assert UserSession.query.filter_by(token_hash=sha256_hex(old_cookie)).first() is None


def test_profile_update_blocks_role_escalation(client):
    assert _register(client).status_code == 201
    assert (
        client.post(
            "/api/auth/login",
            json={"identifier": "alice", "password": "Password123"},
        ).status_code
        == 200
    )

    resp = client.patch("/api/auth/me", json={"role": "ADMIN"})
    assert resp.status_code == 403

    ok_resp = client.patch("/api/auth/me", json={"username": "alice_updated"})
    assert ok_resp.status_code == 200
    assert ok_resp.get_json()["user"]["username"] == "alice_updated"
    assert ok_resp.get_json()["user"]["role"] == "USER"


def test_csrf_protection_enforced_when_enabled(app):
    csrf_app = create_app("testing", {"WTF_CSRF_ENABLED": True})
    csrf_client = csrf_app.test_client()

    # POST without CSRF token must fail with 400
    no_csrf = csrf_client.post(
        "/api/auth/register",
        json={
            "username": "bob",
            "email": "bob@example.com",
            "password": "Password123",
        },
    )
    assert no_csrf.status_code == 400

    # Fetch CSRF token and retry with X-CSRFToken header
    token_resp = csrf_client.get("/api/auth/csrf-token")
    assert token_resp.status_code == 200
    token = token_resp.get_json()["csrf_token"]

    ok_resp = csrf_client.post(
        "/api/auth/register",
        headers={"X-CSRFToken": token},
        json={
            "username": "bob",
            "email": "bob@example.com",
            "password": "Password123",
        },
    )
    assert ok_resp.status_code == 201


def test_login_rate_limiting_enforced(app):
    from app.extensions import limiter

    rl_app = create_app("testing", {"RATELIMIT_ENABLED": True})
    rl_client = rl_app.test_client()
    try:
        assert (
            _register(rl_client, username="ratelimituser", email="rl@example.com").status_code
            == 201
        )

        statuses = []
        for _ in range(12):
            r = rl_client.post(
                "/api/auth/login",
                json={"identifier": "rl@example.com", "password": "WrongPassword1"},
            )
            statuses.append(r.status_code)

        assert 429 in statuses
    finally:
        limiter.reset()
        limiter.enabled = app.config.get("RATELIMIT_ENABLED", False)
