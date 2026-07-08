from fastapi.testclient import TestClient

from app.main import app


def test_health_route_does_not_require_external_services():
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_protected_route_without_token_fails_before_db_access():
    client = TestClient(app)

    response = client.get("/auth/me")

    assert response.status_code in (401, 403)
