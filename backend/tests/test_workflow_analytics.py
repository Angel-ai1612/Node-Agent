"""Tests for workflow analytics — event store, projections, and API endpoints."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi.testclient import TestClient
from supabase import Client

from app.agent.graph import run_agent
from app.agent.state import AgentState
from app.main import app
from app.routers import workflows as workflows_router
from app.routers.auth import CurrentUser, get_current_user
from app.services import workflow_events, workflow_projections

# ── Shared test helpers ─────────────────────────────────────────────────────────

async def _fake_current_user():
    return CurrentUser(id="user-1", email="user@example.com")


class Result:
    def __init__(self, data=None, count=0):
        self.data = data if data is not None else []
        self.count = count


class Query:
    def __init__(self, db, table):
        self.db = db
        self.table = table
        self._select_cols = []
        self._single = False
        self._insert_payload = None
        self._update_payload = None
        self._upsert_payload = None
        self._filters = {}
        self._in_filter = None
        self._gte_filter = None
        self._order_args = []
        self._limit_n = None

    def select(self, *cols): self._select_cols = list(cols); return self
    def eq(self, field, value): self._filters[field] = value; return self
    def in_(self, field, values): self._in_filter = (field, values); return self
    def gte(self, field, value): self._gte_filter = (field, value); return self
    def order(self, *a, **kw): self._order_args = (a, kw); return self
    def limit(self, n): self._limit_n = n; return self
    def single(self): self._single = True; return self
    def insert(self, payload): self._insert_payload = payload; return self
    def update(self, payload): self._update_payload = payload; return self
    def upsert(self, payload): self._upsert_payload = payload; return self

    def _matches(self, row: dict) -> bool:
        for field, value in self._filters.items():
            if row.get(field) != value:
                return False
        if self._in_filter is not None:
            field, values = self._in_filter
            if row.get(field) not in values:
                return False
        if self._gte_filter is not None:
            field, value = self._gte_filter
            if (row.get(field) or "") < value:
                return False
        return True

    def execute(self):
        tbl = self.table
        all_rows = self.db.data.get(tbl, [])
        if not isinstance(all_rows, list):
            all_rows = [all_rows]
        filtered = [r for r in all_rows if self._matches(r)]
        if self._single:
            return Result(filtered[0] if filtered else None)
        return Result(filtered)


class FakeDb:
    def __init__(self):
        self.data: dict = {}
        self.calls: list = []

    def table(self, name):
        q = Query(self, name)
        self.calls.append(q)
        return q

    def add_rows(self, table: str, rows: list[dict]):
        self.data[table] = rows

    def add_row(self, table: str, row: dict):
        existing = self.data.setdefault(table, [])
        if isinstance(existing, list):
            existing.append(row)


# ── Tests: workflow_events service ──────────────────────────────────────────────

def test_record_workflow_event_returns_true_on_success(monkeypatch):
    db = FakeDb()
    monkeypatch.setattr(workflow_events, "get_db", lambda: db)
    ok = workflow_events.record_workflow_event(
        execution_id="exec-1",
        user_id="user-1",
        event_type="started",
    )
    assert ok is True


def test_record_workflow_event_rejects_unknown_type(monkeypatch):
    db = FakeDb()
    monkeypatch.setattr(workflow_events, "get_db", lambda: db)
    ok = workflow_events.record_workflow_event(
        execution_id="exec-1",
        user_id="user-1",
        event_type="bogus_event",
    )
    assert ok is False


def test_make_event_recorder_produces_callable(monkeypatch):
    recorded: list[str] = []
    monkeypatch.setattr(workflow_events, "record_workflow_event",
        lambda exec_id, uid, evt_type, **kw: recorded.append(evt_type))

    record = workflow_events.make_event_recorder("exec-1", "user-1")
    record("node_started", event_name="classifier")
    assert recorded == ["node_started"]


# ── Tests: workflow_projections service ─────────────────────────────────────────

def test_project_execution_summary_computes_correct_counts(monkeypatch):
    db = FakeDb()
    monkeypatch.setattr(workflow_projections, "get_db", lambda: db)
    now = datetime.now(timezone.utc).isoformat()

    db.add_rows("workflow_events", [
        {"execution_id": "exec-1", "event_type": "started",      "event_name": None,         "duration_ms": None, "created_at": now},
        {"execution_id": "exec-1", "event_type": "node_started",  "event_name": "classifier", "duration_ms": None, "created_at": now},
        {"execution_id": "exec-1", "event_type": "node_completed","event_name": "classifier", "duration_ms": 120,   "created_at": now},
        {"execution_id": "exec-1", "event_type": "tool_executed", "event_name": "create_client", "duration_ms": None, "created_at": now},
        {"execution_id": "exec-1", "event_type": "completed",     "event_name": None,         "duration_ms": None, "created_at": now},
    ])

    result = workflow_projections.project_execution_summary("exec-1", "user-1", db=db)
    assert result is not None
    assert result["status"] == "completed"
    assert result["node_count"] == 1
    assert result["tool_count"] == 1


def test_workflow_timeline_returns_ordered_events(monkeypatch):
    db = FakeDb()
    monkeypatch.setattr(workflow_projections, "get_db", lambda: db)
    now = datetime.now(timezone.utc).isoformat()

    db.add_rows("workflow_events", [
        {"id": "e1", "execution_id": "exec-1", "event_type": "started",      "event_name": None, "duration_ms": None, "payload": {}, "created_at": now},
        {"id": "e2", "execution_id": "exec-1", "event_type": "completed",    "event_name": None, "duration_ms": None, "payload": {}, "created_at": now},
    ])

    events = workflow_projections.get_workflow_timeline("exec-1", db=db)
    assert len(events) == 2
    assert events[0]["event_type"] == "started"
    assert events[1]["event_type"] == "completed"


# ── Tests: instrumented run_agent ───────────────────────────────────────────────

def test_run_agent_with_execution_id_records_events(monkeypatch):
    db = FakeDb()
    recorded: list[str] = []

    monkeypatch.setattr(workflow_events, "record_workflow_event",
        lambda exec_id, uid, evt_type, **kw: recorded.append(evt_type) or True)

    # Mock each node to return predictable output
    def fake_classifier(state):
        return {"doc_intent": "new_project", "doc_summary": "Test"}
    def fake_memory(state):
        return {"retrieved_context": None}
    def fake_extractor(state):
        from app.agent.state import ExtractionResult
        return {"extraction": ExtractionResult(confidence=0.9, needs_human_review=False)}
    def fake_planner(state):
        return {"planned_tools": []}
    def fake_summariser(state):
        return {"summary": "Done."}

    monkeypatch.setattr("app.agent.graph.classifier_node", fake_classifier)
    monkeypatch.setattr("app.agent.graph.memory_retriever_node", fake_memory)
    monkeypatch.setattr("app.agent.graph.extractor_node", fake_extractor)
    monkeypatch.setattr("app.agent.graph.planner_node", fake_planner)
    monkeypatch.setattr("app.agent.graph.summariser_node", fake_summariser)

    result = run_agent("user-1", "doc-1", "pdf", "sample text", db, execute_tools=True, execution_id="exec-instr-1")
    assert result is not None
    assert "started" in recorded
    assert "completed" in recorded or "node_completed" in recorded


# ── Tests: workflows API endpoints ──────────────────────────────────────────────

def test_workflows_metrics_returns_zero_safe_defaults(monkeypatch):
    app.dependency_overrides[get_current_user] = _fake_current_user
    monkeypatch.setattr(workflows_router, "get_db", lambda: FakeDb())
    try:
        response = TestClient(app).get("/workflows/metrics")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_executions"] == 0
    assert payload["success_rate"] == 0.0


def test_workflows_metrics_with_data(monkeypatch):
    db = FakeDb()
    now = datetime.now(timezone.utc).isoformat()
    db.add_rows("workflow_execution_summary", [
        {"user_id": "user-1", "status": "completed", "duration_ms": 500, "created_at": now},
        {"user_id": "user-1", "status": "completed", "duration_ms": 1500, "created_at": now},
        {"user_id": "user-1", "status": "failed",    "duration_ms": 200,  "created_at": now},
    ])
    db.add_rows("workflow_hourly_metrics", [])

    app.dependency_overrides[get_current_user] = _fake_current_user
    monkeypatch.setattr(workflows_router, "get_db", lambda: db)
    try:
        response = TestClient(app).get("/workflows/metrics")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_executions"] == 3
    assert payload["completed"] == 2
    assert payload["failed"] == 1
    assert payload["success_rate"] == round(2 / 3, 3)
    assert payload["avg_duration_ms"] == (500 + 1500 + 200) // 3


def test_workflows_runs_enriched_with_analytics(monkeypatch):
    db = FakeDb()
    now = datetime.now(timezone.utc).isoformat()
    db.add_rows("agent_runs", [
        {"id": "run-1", "user_id": "user-1", "status": "completed", "intent": "new_project", "summary": "Done",
         "confidence": 0.9, "needs_human_review": False, "error": None, "created_at": now},
    ])
    db.add_rows("workflow_execution_summary", [
        {"execution_id": "run-1", "status": "completed", "duration_ms": 500, "node_count": 3, "tool_count": 1},
    ])

    app.dependency_overrides[get_current_user] = _fake_current_user
    monkeypatch.setattr(workflows_router, "get_db", lambda: db)
    try:
        response = TestClient(app).get("/workflows/runs")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    run = data[0]
    assert run["id"] == "run-1"
    assert run["analytics"]["duration_ms"] == 500
    assert run["analytics"]["node_count"] == 3
    assert run["analytics"]["tool_count"] == 1


def test_workflows_timeline_returns_events(monkeypatch):
    db = FakeDb()
    now = datetime.now(timezone.utc).isoformat()
    db.add_rows("agent_runs", [
        {"id": "run-1", "user_id": "user-1"},
    ])
    db.add_rows("workflow_events", [
        {"id": "e1", "execution_id": "run-1", "event_type": "started",       "event_name": None, "duration_ms": None, "payload": {}, "created_at": now},
        {"id": "e2", "execution_id": "run-1", "event_type": "node_completed", "event_name": "classifier", "duration_ms": 120, "payload": {}, "created_at": now},
    ])

    app.dependency_overrides[get_current_user] = _fake_current_user
    monkeypatch.setattr(workflows_router, "get_db", lambda: db)
    try:
        response = TestClient(app).get("/workflows/runs/run-1/timeline")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["execution_id"] == "run-1"
    assert len(payload["events"]) == 2


def test_workflows_timeline_rejects_unowned_run(monkeypatch):
    db = FakeDb()
    db.add_rows("agent_runs", [
        {"id": "run-other", "user_id": "user-2"},
    ])

    app.dependency_overrides[get_current_user] = _fake_current_user
    monkeypatch.setattr(workflows_router, "get_db", lambda: db)
    try:
        response = TestClient(app).get("/workflows/runs/run-other/timeline")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 404


def test_node_metrics_returns_breakdown(monkeypatch):
    db = FakeDb()
    now = datetime.now(timezone.utc).isoformat()
    db.add_rows("workflow_events", [
        {"user_id": "user-1", "event_type": "node_completed", "event_name": "classifier", "duration_ms": 100, "created_at": now},
        {"user_id": "user-1", "event_type": "node_completed", "event_name": "classifier", "duration_ms": 200, "created_at": now},
        {"user_id": "user-1", "event_type": "node_completed", "event_name": "extractor",  "duration_ms": 500, "created_at": now},
    ])

    app.dependency_overrides[get_current_user] = _fake_current_user
    monkeypatch.setattr(workflows_router, "get_db", lambda: db)
    try:
        response = TestClient(app).get("/workflows/metrics/nodes")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    nodes = response.json()["nodes"]
    assert len(nodes) == 2
    by_name = {n["node"]: n for n in nodes}
    assert by_name["classifier"]["calls"] == 2
    assert by_name["classifier"]["avg_duration_ms"] == 150
    assert by_name["extractor"]["calls"] == 1
    assert by_name["extractor"]["avg_duration_ms"] == 500
