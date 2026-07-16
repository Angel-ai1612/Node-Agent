from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.agent.state import ExtractedClient, ExtractedDeliverable, ExtractedProject, ExtractionResult
from app.main import app
from app.routers import invoices as invoice_router
from app.routers.auth import CurrentUser, get_current_user
from app.services.invoice_generator import BusinessProfile, ClientProfile, InvoiceData, InvoiceLineItem, generate_invoice_pdf
from app.services.invoice_service import (
    InvoiceServiceError,
    build_draft_items,
    draft_invoice_for_run,
    fetch_invoice_detail,
    generate_and_store_pdf,
    tax_context,
    update_invoice_draft,
)
from app.services.whatsapp_service import normalize_indian_phone


async def fake_user():
    return CurrentUser(id="user-1", email="user@example.com")


class Result:
    def __init__(self, data=None, count=0):
        self.data = data if data is not None else []
        self.count = count


class Query:
    def __init__(self, db, table):
        self.db, self.table = db, table
        self.filters = []
        self.in_filters = []
        self.operation = "select"
        self.payload = None
        self.selection = ""

    def select(self, selection="*", **_kwargs): self.selection = selection; return self
    def eq(self, field, value): self.filters.append((field, value)); return self
    def in_(self, field, values): self.in_filters.append((field, values)); return self
    def limit(self, _value): return self
    def order(self, *_args, **_kwargs): return self
    def insert(self, payload): self.operation = "insert"; self.payload = payload; return self
    def update(self, payload): self.operation = "update"; self.payload = payload; return self
    def delete(self): self.operation = "delete"; return self

    def execute(self):
        self.db.calls.append((self.table, self.operation, list(self.filters), self.payload))
        rows = [row for row in self.db.tables[self.table] if self._matches(row)]
        if self.operation == "insert":
            payloads = self.payload if isinstance(self.payload, list) else [self.payload]
            inserted = []
            for payload in payloads:
                row = dict(payload)
                row.setdefault("id", f"{self.table}-{len(self.db.tables[self.table]) + 1}")
                self.db.tables[self.table].append(row)
                inserted.append(dict(row))
            return Result(inserted)
        if self.operation == "update":
            for row in rows: row.update(self.payload)
            return Result([dict(row) for row in rows])
        if self.operation == "delete":
            self.db.tables[self.table] = [row for row in self.db.tables[self.table] if row not in rows]
            return Result([dict(row) for row in rows])
        return Result([self._enrich(dict(row)) for row in rows], len(rows))

    def _matches(self, row):
        return all(row.get(field) == value for field, value in self.filters) and all(
            row.get(field) in values for field, values in self.in_filters
        )

    def _enrich(self, row):
        if self.table != "invoices": return row
        if "invoice_items" in self.selection:
            row["invoice_items"] = [dict(item) for item in self.db.tables["invoice_items"] if item["invoice_id"] == row["id"]]
        if "clients(" in self.selection:
            row["clients"] = next((dict(item) for item in self.db.tables["clients"] if item["id"] == row.get("client_id")), None)
        if "projects(" in self.selection:
            row["projects"] = next((dict(item) for item in self.db.tables["projects"] if item["id"] == row.get("project_id")), None)
        return row


class Storage:
    def __init__(self, buckets=None): self.buckets = buckets or []
    def list_buckets(self): return self.buckets


class Db:
    def __init__(self):
        self.calls = []
        self.storage = Storage()
        self.tables = {
            "users": [{"id": "user-1", "email": "user@example.com", "business_name": "Mira Studio", "gstin": None}],
            "clients": [{"id": "client-1", "user_id": "user-1", "name": "Aisha", "company": "LearnBridge", "phone": None, "notes": None}],
            "projects": [{"id": "project-1", "user_id": "user-1", "client_id": "client-1", "title": "App", "budget": 100, "currency": "INR"}],
            "invoices": [], "invoice_items": [], "agent_runs": [],
        }

    def table(self, name): return Query(self, name)


def approved_run():
    return {
        "status": "applied",
        "extraction": ExtractionResult(
            client=ExtractedClient(name="Aisha"),
            project=ExtractedProject(
                title="App", budget=100,
                deliverables=[ExtractedDeliverable(title="Design"), ExtractedDeliverable(title="Build"), ExtractedDeliverable(title="QA")],
            ),
            confidence=0.9,
        ).model_dump(),
        "actions_taken": [
            {"tool": "create_client", "success": True, "output": {"client_id": "client-1"}},
            {"tool": "create_project", "success": True, "output": {"project_id": "project-1"}},
        ],
    }


def test_invoice_draft_is_user_scoped_idempotent_and_totals_are_exact():
    db = Db()
    first = draft_invoice_for_run(db, "user-1", approved_run())
    second = draft_invoice_for_run(db, "user-1", approved_run())

    assert first["draft_action"] == "created"
    assert second["draft_action"] == "reused"
    assert len(db.tables["invoices"]) == 1
    assert sum(Decimal(str(item["amount"])) for item in db.tables["invoice_items"]) == Decimal("100.00")
    assert first["gst_rate"] == 0.0
    assert "Business GSTIN is missing" in first["gst_warning"]
    scoped_tables = {"projects", "clients", "invoices"}
    assert all(
        ("user_id", "user-1") in filters
        for table, operation, filters, _payload in db.calls
        if table in scoped_tables and operation == "select"
    )


def test_unowned_invoice_is_not_returned():
    db = Db()
    db.tables["invoices"].append({"id": "invoice-other", "user_id": "user-2"})
    with pytest.raises(InvoiceServiceError, match="Invoice not found"):
        fetch_invoice_detail(db, "user-1", "invoice-other")
    assert ("user_id", "user-1") in db.calls[-1][2]


def test_invoice_edit_recalculates_server_side_totals():
    db = Db()
    invoice = draft_invoice_for_run(db, "user-1", approved_run())
    existing = invoice["invoice_items"]
    updated = update_invoice_draft(
        db, "user-1", invoice["id"], gst_rate=Decimal("18"),
        items=[
            {"id": existing[0]["id"], "description": "Milestone", "quantity": 2, "unit_price": 50},
            {"description": "Support", "quantity": 1, "unit_price": 25},
        ],
    )
    assert updated["subtotal"] == 125.0
    assert updated["gst_amount"] == 22.5
    assert updated["total"] == 147.5
    assert len(updated["invoice_items"]) == 2


def test_gst_and_no_gst_decisions_and_item_distribution():
    extraction = ExtractionResult(
        client=ExtractedClient(name="Aisha"),
        project=ExtractedProject(title="App", budget=100, payment_terms="without GST"),
    )
    assert tax_context(extraction, {"gstin": "29ABCDE1234F1Z5"}) == (Decimal("0"), None)
    extraction.project.payment_terms = None
    rate, warning = tax_context(extraction, {"gstin": "29ABCDE1234F1Z5"})
    assert rate == Decimal("18") and "Client GSTIN is missing" in warning
    items = build_draft_items(ExtractionResult(project=ExtractedProject(
        title="App", budget=100, deliverables=[ExtractedDeliverable(title="A"), ExtractedDeliverable(title="B"), ExtractedDeliverable(title="C")]
    )), Decimal("100.00"), False)
    assert sum(Decimal(str(item["amount"])) for item in items) == Decimal("100.00")


def test_indian_phone_normalization_is_conservative():
    assert normalize_indian_phone("98765 43210") == "919876543210"
    assert normalize_indian_phone("+91-98765-43210") == "919876543210"
    assert normalize_indian_phone("09876543210") == "919876543210"
    assert normalize_indian_phone("12345") is None


def test_whatsapp_endpoint_returns_message_without_phone(monkeypatch):
    recorded = []
    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(invoice_router, "get_db", lambda: object())
    monkeypatch.setattr(invoice_router, "record_usage", lambda *args, **kwargs: recorded.append((args, kwargs)))
    monkeypatch.setattr(invoice_router, "fetch_invoice_detail", lambda *_args: {
        "invoice_number": "INV-1", "total": 100, "due_date": "2026-08-01",
        "project_title": "App", "clients": {"name": "Aisha", "phone": None},
    })
    try:
        response = TestClient(app).post("/invoices/invoice-1/whatsapp-link")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["url"] is None
    assert "App" in response.json()["message"]
    assert response.json()["phone_available"] is False
    assert recorded == []


def test_whatsapp_and_pdf_success_record_usage(monkeypatch):
    db = object()
    recorded = []
    app.dependency_overrides[get_current_user] = fake_user
    monkeypatch.setattr(invoice_router, "get_db", lambda: db)
    monkeypatch.setattr(invoice_router, "fetch_invoice_detail", lambda *_args: {
        "invoice_number": "INV-1", "total": 100, "due_date": "2026-08-01",
        "project_title": "App", "clients": {"name": "Aisha", "phone": "9876543210"},
    })
    monkeypatch.setattr(invoice_router, "generate_and_store_pdf", lambda *_args: {
        "invoice_id": "invoice-1", "pdf_url": "https://signed.example/pdf",
    })
    monkeypatch.setattr(invoice_router, "record_usage", lambda user_id, event_type, metadata, **_kwargs: recorded.append((user_id, event_type, metadata)))
    try:
        whatsapp_response = TestClient(app).post("/invoices/invoice-1/whatsapp-link")
        pdf_response = TestClient(app).post("/invoices/invoice-1/pdf")
    finally:
        app.dependency_overrides.clear()

    assert whatsapp_response.status_code == 200
    assert whatsapp_response.json()["url"].startswith("https://wa.me/919876543210")
    assert pdf_response.status_code == 200
    assert recorded == [
        ("user-1", "whatsapp_link_generated", {"invoice_id": "invoice-1"}),
        ("user-1", "invoice_pdf_generated", {"invoice_id": "invoice-1"}),
    ]


def test_pdf_reports_missing_storage_bucket_and_renderer_supports_no_gst():
    db = Db()
    invoice = draft_invoice_for_run(db, "user-1", approved_run())
    with pytest.raises(InvoiceServiceError, match="bucket 'invoices' is missing"):
        generate_and_store_pdf(db, "user-1", invoice["id"])

    data = InvoiceData(
        invoice_number="INV-TEST", invoice_date=__import__("datetime").date.today(), due_date=None,
        business=BusinessProfile(name="Mira & Studio", address="", city="", state="", pincode=""),
        client=ClientProfile(name="Aisha <LearnBridge>"),
        line_items=[InvoiceLineItem(description="App", quantity=1, unit_price=100)],
        gst_rate=0, notes="Project: App\nPayment terms: on delivery",
    )
    pdf = generate_invoice_pdf(data)
    assert pdf.startswith(b"%PDF") and len(pdf) > 1000
