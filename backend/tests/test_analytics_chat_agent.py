import asyncio
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.agent.graph import build_tool_executor
from app.agent.nodes import classifier, extractor, planner
from app.agent.state import ExtractionResult
from app.config import get_settings
from app.main import app
from app.routers import agent as agent_router, analytics, chat
from app.routers.auth import CurrentUser, get_current_user
from app.services import llm_client


async def fake_user():
    return CurrentUser(id="user-1", email="user@example.com")


class Result:
    def __init__(self, data=None, count=0):
        self.data = data if data is not None else []
        self.count = count


class Query:
    def __init__(self, db, table):
        self.db = db
        self.table = table

    def select(self, *_args, **_kwargs): return self
    def eq(self, *_args, **_kwargs): return self
    def in_(self, *_args, **_kwargs): return self
    def gte(self, *_args, **_kwargs): return self
    def order(self, *_args, **_kwargs): return self
    def limit(self, *_args, **_kwargs): return self
    def single(self): return self
    def execute(self): return self.db.results.get(self.table, Result())


class FakeDb:
    def __init__(self, results=None):
        self.results = results or {}

    def table(self, name): return Query(self, name)


def test_analytics_summary_returns_zero_safe_defaults(monkeypatch):
    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(analytics, "get_db", lambda: FakeDb())
    try:
        response = TestClient(app).get("/analytics/summary")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["total_documents"] == 0
    assert response.json()["pending_deliverables"] == 0


def test_analytics_month_series_contains_twelve_unique_months():
    series = analytics._month_series({})
    assert len(series) == 12
    assert len({entry["month"] for entry in series}) == 12


def test_analytics_includes_live_usage_and_recent_activity(monkeypatch):
    created_at = datetime.now(timezone.utc).isoformat()
    db = FakeDb({
        "usage_events": Result([{"id": "usage-1", "event_type": "ask", "metadata": {}, "created_at": created_at}]),
        "agent_runs": Result([{"id": "run-1", "status": "completed", "summary": "Created project.", "created_at": created_at}]),
    })
    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(analytics, "get_db", lambda: db)
    try:
        response = TestClient(app).get("/analytics/summary")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["ask_queries_today"] == 1
    assert {item["type"] for item in response.json()["recent_activity"]} == {"ask", "agent_run"}


def test_chat_returns_no_documents_message_without_llm(monkeypatch):
    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(chat, "get_db", lambda: FakeDb({"documents": Result([], 0)}))
    try:
        response = TestClient(app).post("/chat/", json={"question": "What did Rohan ask for?"})
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["answer"].startswith("No indexed documents found yet")


def test_llm_client_reports_missing_provider(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("GROQ_API_KEY", "")
    get_settings.cache_clear()
    try:
        with pytest.raises(HTTPException, match="LLM provider is not configured"):
            llm_client.configured_provider()
    finally:
        get_settings.cache_clear()


def test_chat_reports_missing_llm_after_documents_exist(monkeypatch):
    monkeypatch.setattr(chat, "get_db", lambda: FakeDb({"documents": Result([{"id": "doc-1"}], 1)}))
    monkeypatch.setattr(chat, "is_llm_configured", lambda: False)
    with pytest.raises(HTTPException, match="Ask feature requires a backend LLM API key"):
        asyncio.run(chat.answer_question("What did Rohan ask for?", CurrentUser(id="user-1", email="user@example.com")))


def _state(extraction_result=None):
    return {
        "user_id": "user-1", "doc_id": "doc-1", "doc_type": "whatsapp_export", "raw_text": "Rohan needs a website.",
        "doc_intent": None, "doc_summary": None, "retrieved_context": None, "extraction": extraction_result,
        "planned_tools": [], "tool_calls": [], "client_id": None, "project_id": None, "invoice_id": None,
        "summary": None, "error": None,
    }


def test_classifier_uses_mocked_structured_response(monkeypatch):
    monkeypatch.setattr(classifier, "call_json", lambda _prompt: {"intent": "new_project", "summary": "Website brief."})
    result = classifier.classifier_node(_state())
    assert result["doc_intent"] == "new_project"


def test_extractor_validates_mocked_schema(monkeypatch):
    monkeypatch.setattr(extractor, "call_json", lambda *_args, **_kwargs: {"client": {"name": "Rohan"}, "project": {"title": "Restaurant website"}, "confidence": 0.9, "needs_human_review": False})
    result = extractor.extractor_node(_state())
    assert result["extraction"].client.name == "Rohan"
    assert result["extraction"].project.title == "Restaurant website"


def test_low_confidence_blocks_all_tool_execution():
    executor = build_tool_executor(FakeDb())
    result = executor(_state(ExtractionResult(confidence=0.2, needs_human_review=True)))
    assert result["tool_calls"] == []


class AgentQuery:
    def __init__(self, db, table):
        self.db, self.table = db, table
        self.operation = None

    def select(self, *_args, **_kwargs): return self
    def eq(self, field, value):
        self.db.filters.append((self.table, field, value))
        return self
    def single(self): return self
    def insert(self, _payload): self.operation = "insert"; return self
    def update(self, _payload): self.operation = "update"; return self
    def execute(self):
        if self.table == "documents":
            return Result({"id": "doc-1", "doc_type": "whatsapp_export", "raw_text": "Website brief", "status": "indexed"})
        return Result([{"id": "run-1"}])


class AgentDb:
    def __init__(self): self.filters = []
    def table(self, table): return AgentQuery(self, table)


def test_agent_run_scopes_document_lookup_to_authenticated_user(monkeypatch):
    db = AgentDb()
    recorded = []
    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(agent_router, "get_db", lambda: db)
    monkeypatch.setattr(agent_router, "record_usage", lambda user_id, event_type, *_args, **_kwargs: recorded.append((user_id, event_type)))
    monkeypatch.setattr(agent_router, "run_agent", lambda *_args: {**_state(ExtractionResult(confidence=0.2, needs_human_review=True)), "doc_intent": "unclear", "summary": "Review required."})
    try:
        response = TestClient(app).post("/agent/run/doc-1")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert ("documents", "user_id", "user-1") in db.filters
    assert recorded == [("user-1", "analyze"), ("user-1", "agent_run")]


def test_agent_run_rejects_unowned_document(monkeypatch):
    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(agent_router, "get_db", lambda: FakeDb({"documents": Result([])}))
    monkeypatch.setattr(agent_router, "is_llm_configured", lambda: True)
    try:
        response = TestClient(app).post("/agent/run/not-owned")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404


class HistoryQuery:
    def __init__(self, row): self.row = row; self.is_single = False
    def select(self, *_args, **_kwargs): return self
    def eq(self, *_args, **_kwargs): return self
    def order(self, *_args, **_kwargs): return self
    def limit(self, *_args, **_kwargs): return self
    def single(self): self.is_single = True; return self
    def execute(self): return Result(self.row if self.is_single else [self.row])


class HistoryDb:
    def __init__(self, row): self.row = row
    def table(self, _name): return HistoryQuery(self.row)


def test_agent_history_endpoints_match_frontend_shape(monkeypatch):
    row = {
        "id": "run-1", "document_id": "doc-1", "status": "completed", "intent": "new_project",
        "summary": "Created project.", "extraction": {"client": {"name": "Mira"}}, "confidence": 0.9,
        "needs_human_review": False, "actions_taken": [{"tool": "create_client", "success": True}],
        "error": None, "created_at": "2026-07-14T10:00:00+00:00", "documents": {"filename": "brief.txt"},
    }
    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(agent_router, "get_db", lambda: HistoryDb(row))
    try:
        list_response = TestClient(app).get("/agent/runs")
        detail_response = TestClient(app).get("/agent/runs/run-1")
    finally:
        app.dependency_overrides.clear()

    assert list_response.status_code == detail_response.status_code == 200
    assert list_response.json()[0]["document_filename"] == "brief.txt"
    assert detail_response.json()["actions"][0]["tool"] == "create_client"
