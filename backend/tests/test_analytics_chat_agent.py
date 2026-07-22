import asyncio
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.agent.graph import build_tool_executor
from app.agent.nodes import classifier, extractor, planner
from app.agent.state import ExtractionResult, ToolCall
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
    payload = response.json()
    assert payload["total_documents"] == 0
    assert payload["pending_deliverables"] == 0
    assert payload["total_deliverables"] == 0
    assert payload["total_invoices"] == 0
    assert payload["draft_invoices"] == 0
    assert payload["sent_invoices"] == 0
    assert payload["paid_invoices"] == 0
    assert payload["revenue_total"] == 0
    assert payload["pending_total"] == 0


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


def test_analytics_includes_invoice_counts_revenue_and_pending_total(monkeypatch):
    db = FakeDb({
        "projects": Result([{"id": "project-1", "status": "active"}], 1),
        "deliverables": Result([
            {"id": "deliverable-1", "status": "pending"},
            {"id": "deliverable-2", "status": "done"},
        ], 2),
        "invoices": Result([
            {"id": "invoice-1", "status": "draft", "total": "1000", "created_at": "2026-07-01T00:00:00+00:00"},
            {"id": "invoice-2", "status": "sent", "total": "2000", "created_at": "2026-07-02T00:00:00+00:00"},
            {"id": "invoice-3", "status": "paid", "total": "3000", "created_at": "2026-07-03T00:00:00+00:00"},
            {"id": "invoice-4", "status": "cancelled", "total": "4000", "created_at": "2026-07-04T00:00:00+00:00"},
        ], 4),
    })
    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(analytics, "get_db", lambda: db)
    try:
        response = TestClient(app).get("/analytics/summary")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_deliverables"] == 2
    assert payload["pending_deliverables"] == 1
    assert payload["draft_invoices"] == 1
    assert payload["sent_invoices"] == 1
    assert payload["paid_invoices"] == 1
    assert payload["revenue_total"] == 3000
    assert payload["pending_total"] == 3000


def test_chat_returns_no_documents_message_without_llm(monkeypatch):
    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(chat, "get_db", lambda: FakeDb({"documents": Result([], 0)}))
    monkeypatch.setattr(chat, "reserve_usage", lambda *_args, **_kwargs: None)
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
    def gte(self, *_args, **_kwargs): return self
    def order(self, *_args, **_kwargs): return self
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
    monkeypatch.setattr(agent_router, "reserve_usage", lambda user_id, event_type, *_args, **_kwargs: recorded.append((user_id, event_type)))
    call_options = []
    monkeypatch.setattr(agent_router, "run_agent", lambda *_args, **kwargs: call_options.append(kwargs) or {**_state(ExtractionResult(confidence=0.2, needs_human_review=True)), "doc_intent": "unclear", "summary": "Review required."})
    try:
        response = TestClient(app).post("/agent/run/doc-1")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["status"] == "pending_review"
    assert response.json()["actions"] == []
    assert ("documents", "user_id", "user-1") in db.filters
    assert recorded == [("user-1", "agent_run")]
    assert len(call_options) == 1
    assert call_options[0]["execute_tools"] is False
    assert "execution_id" in call_options[0]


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


class ReviewQuery:
    def __init__(self, db, table):
        self.db, self.table = db, table
        self.operation = "select"
        self.payload = None
        self.filters = []

    def select(self, *_args, **_kwargs): return self
    def eq(self, field, value): self.filters.append((field, value)); return self
    def single(self): return self
    def update(self, payload): self.operation = "update"; self.payload = payload; return self

    def execute(self):
        self.db.calls.append((self.table, self.operation, list(self.filters), self.payload))
        if self.table == "documents":
            return Result(dict(self.db.document)) if self._matches(self.db.document) else Result(None)
        if self.table == "agent_runs":
            if not self._matches(self.db.run): return Result(None)
            if self.operation == "update": self.db.run.update(self.payload)
            return Result(dict(self.db.run))
        return Result([])

    def _matches(self, row):
        return all(row.get(field) == value for field, value in self.filters)


class ReviewDb:
    def __init__(self):
        self.calls = []
        self.document = {"id": "doc-1", "user_id": "user-1", "doc_type": "pdf", "raw_text": "Brief"}
        self.run = {
            "id": "run-1", "user_id": "user-1", "document_id": "doc-1", "status": "pending_review",
            "intent": "new_project", "summary": "Ready", "confidence": 0.3, "needs_human_review": True,
            "extraction": {"client": {"name": "Mira"}, "project": {"title": "Website", "deliverables": []}, "confidence": 0.3, "needs_human_review": True},
            "actions_taken": [], "error": None, "created_at": "2026-07-16T10:00:00+00:00", "documents": {"filename": "brief.pdf"},
        }

    def table(self, name): return ReviewQuery(self, name)


def test_reviewed_run_can_be_edited_then_approved(monkeypatch):
    db = ReviewDb()
    executor_options = []
    recorded = []

    def fake_executor(_db, **kwargs):
        executor_options.append(kwargs)
        return lambda _state: {
            "client_id": "client-1", "project_id": "project-1",
            "tool_calls": [ToolCall(tool="create_client", input={}, output={"client_id": "client-1", "action": "updated"}, success=True)],
        }

    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(agent_router, "get_db", lambda: db)
    monkeypatch.setattr(agent_router, "build_tool_executor", fake_executor)
    monkeypatch.setattr(agent_router, "record_usage", lambda user_id, event_type, metadata, **_kwargs: recorded.append((user_id, event_type, metadata)))
    try:
        patch_response = TestClient(app).patch("/agent/runs/run-1/extraction", json={
            "client": {"name": "Mira Edited"}, "project": {"title": "Website"},
            "confidence": 0.3, "needs_human_review": False,
        })
        approve_response = TestClient(app).post("/agent/runs/run-1/approve")
    finally:
        app.dependency_overrides.clear()

    assert patch_response.status_code == 200
    assert patch_response.json()["extraction"]["client"]["name"] == "Mira Edited"
    assert approve_response.status_code == 200
    assert approve_response.json()["status"] == "applied"
    assert approve_response.json()["client_id"] == "client-1"
    assert executor_options == [{"allow_reviewed": True}]
    assert recorded == [("user-1", "review_approved", {"run_id": "run-1"})]
    assert ("agent_runs", "id", "run-1") in [
        (table, field, value)
        for table, _operation, filters, _payload in db.calls
        for field, value in filters
    ]
    assert ("agent_runs", "user_id", "user-1") in [
        (table, field, value)
        for table, _operation, filters, _payload in db.calls
        for field, value in filters
    ]


def test_new_invoice_draft_records_usage_once(monkeypatch):
    db = object()
    recorded = []
    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(agent_router, "get_db", lambda: db)
    monkeypatch.setattr(agent_router, "_get_owned_run", lambda *_args: {"status": "applied"})
    monkeypatch.setattr(agent_router, "draft_invoice_for_run", lambda *_args: {
        "id": "invoice-1", "draft_action": "created",
    })
    monkeypatch.setattr(agent_router, "record_usage", lambda user_id, event_type, metadata, **_kwargs: recorded.append((user_id, event_type, metadata)))
    try:
        response = TestClient(app).post("/agent/runs/run-1/draft-invoice")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert recorded == [("user-1", "invoice_drafted", {"run_id": "run-1", "invoice_id": "invoice-1"})]


def test_reject_review_performs_no_tool_execution(monkeypatch):
    db = ReviewDb()
    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(agent_router, "get_db", lambda: db)
    monkeypatch.setattr(agent_router, "build_tool_executor", lambda *_args, **_kwargs: pytest.fail("tools must not run on reject"))
    try:
        response = TestClient(app).post("/agent/runs/run-1/reject")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert response.json()["actions"] == []
