from app.agent.graph import build_tool_executor
from app.agent.state import ExtractedClient, ExtractedDeliverable, ExtractedProject, ExtractionResult


class Result:
    def __init__(self, data=None): self.data = data or []


class Query:
    def __init__(self, table):
        self.table = table
        self.payload = None

    def select(self, *_args, **_kwargs): return self
    def eq(self, *_args, **_kwargs): return self
    def ilike(self, *_args, **_kwargs): return self
    def limit(self, *_args, **_kwargs): return self
    def insert(self, payload): self.payload = payload; return self
    def update(self, payload): self.payload = payload; return self
    def execute(self):
        if self.payload is None:
            return Result([])
        if self.table == "clients": return Result([{"id": "client-1"}])
        if self.table == "projects": return Result([{"id": "project-1"}])
        if self.table == "deliverables": return Result([{"id": "deliverable-1"}])
        return Result([])


class Db:
    def table(self, name): return Query(name)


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
