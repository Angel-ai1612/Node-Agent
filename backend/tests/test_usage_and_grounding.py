import asyncio
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.main import app
from app.routers import chat
from app.routers.auth import CurrentUser, get_current_user
from app.services.usage import VALID_EVENT_TYPES, get_usage_summary, record_usage


class Result:
    def __init__(self, data=None):
        self.data = data or []


class UsageQuery:
    def __init__(self, db):
        self.db = db
        self.payload = None
        self.descending = False
        self.row_limit = None

    def insert(self, payload):
        self.payload = payload
        return self

    def select(self, *_args, **_kwargs): return self
    def eq(self, field, value): self.db.filters.append((field, value)); return self
    def gte(self, *_args, **_kwargs): return self
    def order(self, *_args, **kwargs): self.descending = bool(kwargs.get("desc")); return self
    def limit(self, value): self.row_limit = value; return self

    def execute(self):
        if self.payload is not None:
            self.db.inserted.append(self.payload)
        if self.db.error:
            raise RuntimeError("usage table missing")
        rows = list(self.db.rows)
        if self.descending:
            rows.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)
        if self.row_limit is not None:
            rows = rows[:self.row_limit]
        return Result(rows)


class UsageDb:
    def __init__(self, rows=None, error=False):
        self.rows = rows or []
        self.error = error
        self.inserted = []
        self.filters = []

    def table(self, name):
        assert name == "usage_events"
        return UsageQuery(self)


def test_record_usage_creates_event():
    db = UsageDb()
    assert record_usage("user-1", "ask", {"document_id": "doc-1"}, db=db) is True
    assert db.inserted == [{"user_id": "user-1", "event_type": "ask", "metadata": {"document_id": "doc-1"}}]


def test_all_stage_eight_usage_events_are_accepted():
    db = UsageDb()
    for event_type in VALID_EVENT_TYPES:
        assert record_usage("user-1", event_type, db=db) is True
    assert {row["event_type"] for row in db.inserted} == VALID_EVENT_TYPES
    assert record_usage("user-1", "unknown_event", db=db) is False


def test_usage_summary_counts_today_and_month():
    now = datetime.now(timezone.utc)
    today = now.isoformat()
    latest = (now + timedelta(seconds=1)).isoformat()
    earlier_this_month = now.replace(day=1, hour=1).isoformat()
    db = UsageDb([
        {"event_type": "ask", "created_at": today},
        {"event_type": "upload", "created_at": today},
        {"event_type": "ask", "created_at": earlier_this_month},
        {"event_type": "agent_run", "created_at": earlier_this_month},
        {"event_type": "invoice_drafted", "metadata": {"invoice_id": "invoice-1"}, "created_at": latest},
    ])

    summary = get_usage_summary("user-1", db=db)

    assert summary["today"]["uploads"] == 1
    assert summary["today"]["asks"] >= 1
    assert summary["month"]["asks"] == 2
    assert summary["month"]["agent_runs"] == 1
    assert summary["today"]["invoice_drafts"] == 1
    assert summary["last_activity"]["event_type"] == "invoice_drafted"
    assert ("user_id", "user-1") in db.filters


def test_usage_failure_does_not_break_primary_action():
    assert record_usage("user-1", "upload", db=UsageDb(error=True)) is False


def test_grounded_chat_passes_full_chunks_and_returns_source_metadata(monkeypatch):
    captured = {}

    async def indexed(_user_id): return 1
    async def embed(_texts): return [[0.1] * 384]
    async def search(**kwargs):
        captured["search"] = kwargs
        return [{
            "score": 0.91,
            "payload": {
                "user_id": "user-1",
                "document_id": "doc-1",
                "filename": "brief.txt",
                "doc_type": "whatsapp_export",
                "chunk_index": 3,
                "text": "Client: Mira. " + ("Project context. " * 30) + "Budget: INR 75000.",
            },
        }]

    def complete(prompt, **_kwargs):
        captured["prompt"] = prompt
        return "Client: Mira\nBudget: INR 75,000"

    monkeypatch.setattr(chat, "_indexed_document_count", indexed)
    monkeypatch.setattr(chat, "is_llm_configured", lambda: True)
    monkeypatch.setattr(chat, "embed_texts", embed)
    monkeypatch.setattr(chat, "search_document_chunks", search)
    monkeypatch.setattr(chat, "complete", complete)

    response = asyncio.run(chat.answer_question("Who is the client and what is the budget?", CurrentUser(id="user-1", email="u@example.com")))

    assert captured["search"]["user_id"] == "user-1"
    assert "Budget: INR 75000" in captured["prompt"]
    assert "Do not use general knowledge" in captured["prompt"]
    assert response.sources[0].chunk_index == 3
    assert response.sources[0].filename == "brief.txt"


def test_chat_with_no_retrieved_chunks_does_not_call_llm(monkeypatch):
    async def indexed(_user_id): return 1
    async def embed(_texts): return [[0.1] * 384]
    async def search(**_kwargs): return []

    monkeypatch.setattr(chat, "_indexed_document_count", indexed)
    monkeypatch.setattr(chat, "is_llm_configured", lambda: True)
    monkeypatch.setattr(chat, "embed_texts", embed)
    monkeypatch.setattr(chat, "search_document_chunks", search)
    monkeypatch.setattr(chat, "complete", lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("LLM must not be called")))

    response = asyncio.run(chat.answer_question("Who is the client?", CurrentUser(id="user-1", email="u@example.com")))

    assert response.sources == []
    assert response.answer.startswith("No relevant indexed document chunks")


def test_chat_request_records_ask_usage(monkeypatch):
    recorded = []

    async def fake_user(): return CurrentUser(id="user-1", email="u@example.com")
    async def answer(*_args, **_kwargs): return chat.ChatResponse(answer="Grounded answer")

    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(chat, "answer_question", answer)
    monkeypatch.setattr(chat, "record_usage", lambda user_id, event_type: recorded.append((user_id, event_type)))
    try:
        response = TestClient(app).post("/chat/", json={"question": "Who is the client?"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert recorded == [("user-1", "ask")]
