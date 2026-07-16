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


def test_document_progress_stream_reports_auth_failure():
    client = TestClient(app)

    with client.websocket_connect("/documents/stream/unknown-document?token=invalid") as websocket:
        event = websocket.receive_json()

    assert event["event"] == "error"
    assert event["message"]


def test_chat_requires_authentication():
    client = TestClient(app)

    response = client.post("/chat/", json={"question": "What is my next project?"})

    assert response.status_code in (401, 403)
