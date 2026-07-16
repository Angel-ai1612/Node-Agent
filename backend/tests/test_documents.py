from fastapi.testclient import TestClient
from fastapi import HTTPException
from datetime import datetime, timedelta, timezone

from app.main import app
from app.routers.auth import CurrentUser, get_current_user
from app.routers import documents
from app.services.ingestion_progress import get_progress


async def fake_current_user():
    return CurrentUser(id="user-1", email="user@example.com")


def test_upload_rejects_invalid_file_type_before_db_access():
    app.dependency_overrides[get_current_user] = fake_current_user
    client = TestClient(app)
    try:
        response = client.post(
            "/documents/upload",
            files={"file": ("sample.png", b"not a document", "image/png")},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 415
    assert "Unsupported file type" in response.text


class FakeExecuteResult:
    data = [{"id": "ok"}]


class FakeQuery:
    def __init__(self, db, table_name):
        self.db = db
        self.table_name = table_name
        self.operation = None
        self.payload = None

    def upsert(self, payload):
        self.operation = "upsert"
        self.payload = payload
        return self

    def insert(self, payload):
        self.operation = "insert"
        self.payload = payload
        return self

    def update(self, payload):
        self.operation = "update"
        self.payload = payload
        return self

    def eq(self, *_args):
        return self

    def execute(self):
        self.db.calls.append((self.table_name, self.operation, self.payload))
        return FakeExecuteResult()


class FakeDb:
    def __init__(self):
        self.calls = []

    def table(self, table_name):
        return FakeQuery(self, table_name)


def test_valid_txt_upload_is_accepted_with_mocked_services(monkeypatch):
    fake_db = FakeDb()

    async def fake_embed_texts(texts):
        return [[0.0] * 384 for _ in texts]

    async def fake_upsert_document_chunks(**kwargs):
        return len(kwargs["chunks"])

    app.dependency_overrides[get_current_user] = fake_current_user
    monkeypatch.setattr(documents, "get_db", lambda: fake_db)
    monkeypatch.setattr(documents, "embed_texts", fake_embed_texts)
    monkeypatch.setattr(documents, "upsert_document_chunks", fake_upsert_document_chunks)
    client = TestClient(app)
    try:
        response = client.post(
            "/documents/upload",
            files={
                "file": (
                    "sample_chat.txt",
                    b"01/07/2026, 09:15 - Rohan: Need a website invoice of 15000 rupees",
                    "text/plain",
                )
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["status"] == "processing"
    assert any(call[0] == "documents" and call[1] == "insert" for call in fake_db.calls)
    assert any(call[0] == "documents" and call[1] == "update" and call[2]["status"] == "indexed" for call in fake_db.calls)


def test_valid_txt_upload_accepts_weak_content_type(monkeypatch):
    fake_db = FakeDb()

    async def fake_embed_texts(texts):
        return [[0.0] * 384 for _ in texts]

    async def fake_upsert_document_chunks(**kwargs):
        return len(kwargs["chunks"])

    app.dependency_overrides[get_current_user] = fake_current_user
    monkeypatch.setattr(documents, "get_db", lambda: fake_db)
    monkeypatch.setattr(documents, "embed_texts", fake_embed_texts)
    monkeypatch.setattr(documents, "upsert_document_chunks", fake_upsert_document_chunks)
    client = TestClient(app)
    try:
        response = client.post(
            "/documents/upload",
            files={
                "file": (
                    "sample_chat.txt",
                    b"01/07/2026, 09:15 - Rohan: Need a website invoice of 15000 rupees",
                    "application/octet-stream",
                )
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["doc_type"] == "whatsapp_export"


def test_valid_pdf_upload_is_accepted_with_mocked_services(monkeypatch):
    fake_db = FakeDb()

    async def fake_embed_texts(texts):
        return [[0.0] * 384 for _ in texts]

    async def fake_upsert_document_chunks(**kwargs):
        return len(kwargs["chunks"])

    class FakeParsedPdf:
        full_text = "Invoice for website project INR 15000"

    app.dependency_overrides[get_current_user] = fake_current_user
    monkeypatch.setattr(documents, "get_db", lambda: fake_db)
    monkeypatch.setattr(documents, "embed_texts", fake_embed_texts)
    monkeypatch.setattr(documents, "upsert_document_chunks", fake_upsert_document_chunks)
    monkeypatch.setattr(documents, "parse_pdf", lambda _bytes: FakeParsedPdf())
    client = TestClient(app)
    try:
        response = client.post(
            "/documents/upload",
            files={
                "file": (
                    "sample_invoice.pdf",
                    b"%PDF-1.4 sample",
                    "application/octet-stream",
                )
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["doc_type"] == "pdf"
    assert any(call[0] == "documents" and call[1] == "update" and call[2]["status"] == "indexed" for call in fake_db.calls)


def test_background_ingestion_fails_clearly_when_embeddings_missing(monkeypatch):
    fake_db = FakeDb()

    async def fake_embed_texts(_texts):
        raise HTTPException(
            status_code=503,
            detail="Embeddings service is not configured. Set EMBEDDINGS_SERVICE_URL, for example http://localhost:8001.",
        )

    monkeypatch.setattr(documents, "get_db", lambda: fake_db)
    monkeypatch.setattr(documents, "embed_texts", fake_embed_texts)

    asyncio_run = __import__("asyncio").run
    asyncio_run(
        documents._process_document_upload(
            doc_id="doc-missing-embeddings",
            user_id="user-1",
            filename="sample_chat.txt",
            doc_type="whatsapp_export",
            file_bytes=b"01/07/2026, 09:15 - Rohan: Need a website invoice of 15000 rupees",
        )
    )

    failed_updates = [call for call in fake_db.calls if call[0] == "documents" and call[1] == "update"]
    assert failed_updates[-1][2]["status"] == "failed"
    assert get_progress("doc-missing-embeddings").status == "failed"
    assert "Embeddings service is not configured" in get_progress("doc-missing-embeddings").message
    assert not any(call[2].get("status") == "indexed" for call in failed_updates)


def test_background_ingestion_does_not_mark_indexed_when_vector_store_fails(monkeypatch):
    fake_db = FakeDb()

    async def fake_embed_texts(texts):
        return [[0.0] * 384 for _ in texts]

    async def fake_upsert_document_chunks(**_kwargs):
        raise HTTPException(status_code=503, detail="Qdrant is not configured. Set QDRANT_URL.")

    monkeypatch.setattr(documents, "get_db", lambda: fake_db)
    monkeypatch.setattr(documents, "embed_texts", fake_embed_texts)
    monkeypatch.setattr(documents, "upsert_document_chunks", fake_upsert_document_chunks)

    asyncio_run = __import__("asyncio").run
    asyncio_run(
        documents._process_document_upload(
            doc_id="doc-qdrant-fails",
            user_id="user-1",
            filename="sample_chat.txt",
            doc_type="whatsapp_export",
            file_bytes=b"01/07/2026, 09:15 - Rohan: Need a website invoice of 15000 rupees",
        )
    )

    updates = [call for call in fake_db.calls if call[0] == "documents" and call[1] == "update"]
    assert updates[-1][2]["status"] == "failed"
    assert not any(call[2].get("status") == "indexed" for call in updates)
    assert "Qdrant is not configured" in get_progress("doc-qdrant-fails").message


def test_stale_processing_document_is_user_scoped_and_marked_failed(monkeypatch):
    fake_db = FakeDb()
    recorded = []
    row = {
        "id": "doc-stale",
        "status": "processing",
        "created_at": (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
    }
    monkeypatch.setattr(
        documents,
        "record_usage",
        lambda user_id, event_type, metadata, **_kwargs: recorded.append((user_id, event_type, metadata)),
    )

    documents._mark_stale_processing_as_failed([row], "user-1", fake_db)

    assert row["status"] == "failed"
    update = next(call for call in fake_db.calls if call[0] == "documents" and call[1] == "update")
    assert update[2] == {"status": "failed"}
    assert recorded == [("user-1", "document_failed", {"document_id": "doc-stale", "reason": "stale_processing"})]
