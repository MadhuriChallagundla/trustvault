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
