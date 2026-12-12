"""Stage 10-12 tests: Flask single-origin SPA serving, security headers, and API 404 isolation."""


def test_flask_serves_built_spa_and_keeps_api_404_json(client):
    root = client.get("/")
    assert root.status_code == 200
    assert b"TrustVault" in root.data
    assert root.headers["X-Content-Type-Options"] == "nosniff"
    assert root.headers["X-Frame-Options"] == "SAMEORIGIN"

    spa_route = client.get("/dashboard")
    assert spa_route.status_code == 200
    assert b"TrustVault" in spa_route.data

    api_missing = client.get("/api/does-not-exist")
    assert api_missing.status_code == 404
    assert api_missing.get_json() == {"error": "Endpoint not found."}


def test_cors_allows_configured_frontend_origin_and_blocks_unknown_origin():
    from app import create_app

    cors_app = create_app(
        "testing",
        {"FRONTEND_ORIGINS": ["https://trustvault.vercel.app"]},
    )
    cors_client = cors_app.test_client()

    preflight = cors_client.options(
        "/api/auth/login",
        headers={"Origin": "https://trustvault.vercel.app"},
    )
    assert preflight.status_code == 204
    assert preflight.headers.get("Access-Control-Allow-Origin") == "https://trustvault.vercel.app"
    assert preflight.headers.get("Access-Control-Allow-Credentials") == "true"

    blocked = cors_client.options(
        "/api/auth/login",
        headers={"Origin": "https://evil.example.com"},
    )
    assert blocked.headers.get("Access-Control-Allow-Origin") is None
