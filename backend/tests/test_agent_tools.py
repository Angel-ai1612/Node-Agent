from app.agent.graph import build_tool_executor
from app.agent.state import ExtractedClient, ExtractedDeliverable, ExtractedProject, ExtractionResult


class Result:
    def __init__(self, data=None): self.data = data or []


class Query:
    def __init__(self, db, table):
        self.db = db
        self.table = table
        self.payload = None
        self.operation = "select"

    def select(self, *_args, **_kwargs): return self
    def eq(self, *_args, **_kwargs): return self
    def ilike(self, *_args, **_kwargs): return self
    def is_(self, *_args, **_kwargs): return self
    def limit(self, *_args, **_kwargs): return self
    def insert(self, payload): self.operation = "insert"; self.payload = payload; return self
    def update(self, payload): self.operation = "update"; self.payload = payload; return self
    def execute(self):
        if self.payload is None:
            if self.table == "projects" and self.db.project_exists:
                return Result([{"id": "project-1"}])
            return Result([])
        if self.table == "clients": return Result([{"id": "client-1"}])
        if self.table == "projects":
            if self.operation == "insert": self.db.project_exists = True
            return Result([{"id": "project-1"}])
        if self.table == "deliverables": return Result([{"id": "deliverable-1"}])
        return Result([])


class Db:
    def __init__(self): self.project_exists = False
    def table(self, name): return Query(self, name)


def test_successful_extraction_creates_client_project_and_deliverables():
    extraction = ExtractionResult(
        client=ExtractedClient(name="Mira"),
        project=ExtractedProject(
            title="Mobile app",
            budget=75000,
            deliverables=[ExtractedDeliverable(title="Final APK")],
        ),
        confidence=0.9,
        needs_human_review=False,
    )
    state = {
        "user_id": "user-1", "doc_id": "doc-1", "doc_type": "whatsapp_export", "raw_text": "brief",
        "doc_intent": "new_project", "doc_summary": "New app", "retrieved_context": None,
        "extraction": extraction,
        "planned_tools": ["create_client", "create_project", "create_deliverables"],
        "tool_calls": [], "client_id": None, "project_id": None, "invoice_id": None,
        "summary": None, "error": None,
    }

    result = build_tool_executor(Db())(state)

    assert result["client_id"] == "client-1"
    assert result["project_id"] == "project-1"
    assert [call.tool for call in result["tool_calls"]] == ["create_client", "create_project", "create_deliverables"]
    assert all(call.success for call in result["tool_calls"])


class ExistingQuery:
    def __init__(self, db, table):
        self.db = db
        self.table = table
        self.operation = "select"
        self.payload = None
        self.filters = []

    def select(self, *_args, **_kwargs): return self
    def eq(self, field, value): self.filters.append((field, value)); return self
    def ilike(self, field, value): self.filters.append((field, value)); return self
    def is_(self, field, value): self.filters.append((field, value)); return self
    def limit(self, *_args, **_kwargs): return self
    def update(self, payload): self.operation = "update"; self.payload = payload; return self
    def insert(self, payload): self.operation = "insert"; self.payload = payload; return self

    def execute(self):
        self.db.calls.append((self.table, self.operation, self.filters, self.payload))
        if self.operation == "update":
            return Result([])
        if self.operation == "insert":
            if self.table == "deliverables":
                return Result([{"id": "unexpected-deliverable"}])
            return Result([])
        if self.table == "clients":
            return Result([{"id": "client-1"}])
        if self.table == "projects":
            return Result([{"id": "project-1"}])
        if self.table == "deliverables":
            return Result([{"id": "deliverable-1", "title": "Final APK", "due_date": None}])
        return Result([])


class ExistingDb:
    def __init__(self): self.calls = []
    def table(self, name): return ExistingQuery(self, name)


def test_repeated_extraction_reuses_project_and_skips_duplicate_deliverables():
    extraction = ExtractionResult(
        client=ExtractedClient(name="Mira", company="Mira Labs", email="mira@example.com"),
        project=ExtractedProject(
            title="Mobile app",
            budget=75000,
            deadline="2026-09-20",
            deliverables=[ExtractedDeliverable(title="Final APK")],
        ),
        confidence=0.9,
        needs_human_review=False,
    )
    state = {
        "user_id": "user-1", "doc_id": "doc-1", "doc_type": "whatsapp_export", "raw_text": "brief",
        "doc_intent": "new_project", "doc_summary": "New app", "retrieved_context": None,
        "extraction": extraction,
        "planned_tools": ["create_client", "create_project", "create_deliverables"],
        "tool_calls": [], "client_id": None, "project_id": None, "invoice_id": None,
        "summary": None, "error": None,
    }
    db = ExistingDb()

    result = build_tool_executor(db)(state)

    assert result["client_id"] == "client-1"
    assert result["project_id"] == "project-1"
    assert result["tool_calls"][1].output["action"] == "updated"
    assert result["tool_calls"][2].output == {"inserted": 0, "skipped": 1}
    assert not any(table == "projects" and operation == "insert" for table, operation, *_ in db.calls)
    assert not any(table == "deliverables" and operation == "insert" for table, operation, *_ in db.calls)
    assert any(
        table == "projects" and ("user_id", "user-1") in filters
        for table, _operation, filters, _payload in db.calls
    )
