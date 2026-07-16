"""Deterministic, user-scoped invoice drafting and PDF storage helpers."""

from __future__ import annotations

import logging
import re
import uuid
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from app.agent.state import ExtractionResult
from app.services.invoice_generator import (
    BusinessProfile,
    ClientProfile,
    InvoiceData,
    InvoiceLineItem,
    generate_invoice_pdf,
)

logger = logging.getLogger("services.invoice")
MONEY = Decimal("0.01")
GSTIN_PATTERN = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b", re.I)


class InvoiceServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def draft_invoice_for_run(db, user_id: str, run: dict[str, Any]) -> dict[str, Any]:
    if run.get("status") != "applied":
        raise InvoiceServiceError("Only an approved and applied agent run can create an invoice draft", 409)

    try:
        extraction = ExtractionResult.model_validate(run.get("extraction") or {})
    except Exception as exc:
        raise InvoiceServiceError(f"Approved extraction is invalid: {exc}", 422) from exc
    project = extraction.project
    if not project or not project.title or not project.budget or project.budget <= 0:
        raise InvoiceServiceError("A project title and positive budget are required to draft an invoice", 422)

    client_id = _action_id(run.get("actions_taken"), "create_client", "client_id")
    project_id = _action_id(run.get("actions_taken"), "create_project", "project_id")
    if not project_id:
        raise InvoiceServiceError("The approved run has no applied project record", 409)

    project_row = _first(
        db.table("projects")
        .select("id,user_id,client_id,title,budget,currency")
        .eq("id", project_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not project_row:
        raise InvoiceServiceError("Applied project was not found for the authenticated user", 404)
    if client_id:
        client_row = _first(
            db.table("clients")
            .select("id,user_id,name,company,email,phone,notes")
            .eq("id", client_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if not client_row:
            raise InvoiceServiceError("Applied client was not found for the authenticated user", 404)

    existing = _first(
        db.table("invoices")
        .select("id")
        .eq("user_id", user_id)
        .eq("project_id", project_id)
        .eq("status", "draft")
        .limit(1)
        .execute()
    )
    if existing:
        detail = fetch_invoice_detail(db, user_id, existing["id"])
        detail["draft_action"] = "reused"
        return detail

    user = _first(
        db.table("users")
        .select("id,email,business_name,gstin,address,city,state,pincode,phone")
        .eq("id", user_id)
        .limit(1)
        .execute()
    ) or {}
    invoice_subtotal, is_advance = invoiceable_amount(project)
    gst_rate, warning = tax_context(extraction, user)
    gst_amount = _money(invoice_subtotal * gst_rate / Decimal("100"))
    total = _money(invoice_subtotal + gst_amount)
    due_date = (date.today() + timedelta(days=15)).isoformat()
    invoice_number = f"INV-{date.today():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"

    insert_result = db.table("invoices").insert({
        "user_id": user_id,
        "client_id": client_id,
        "project_id": project_id,
        "invoice_number": invoice_number,
        "status": "draft",
        "subtotal": float(invoice_subtotal),
        "gst_rate": float(gst_rate),
        "gst_amount": float(gst_amount),
        "total": float(total),
        "due_date": due_date,
    }).execute()
    invoice_row = _first(insert_result)
    if not invoice_row or not invoice_row.get("id"):
        raise InvoiceServiceError("Invoice generation failed while creating the draft", 503)
    invoice_id = invoice_row["id"]

    items = build_draft_items(extraction, invoice_subtotal, is_advance)
    db.table("invoice_items").insert([
        {"invoice_id": invoice_id, **item}
        for item in items
    ]).execute()
    detail = fetch_invoice_detail(db, user_id, invoice_id)
    detail["gst_warning"] = warning or detail.get("gst_warning")
    detail["draft_action"] = "created"
    logger.info("Created invoice draft %s for user-scoped project %s", invoice_id, project_id)
    return detail


def fetch_invoice_detail(db, user_id: str, invoice_id: str) -> dict[str, Any]:
    row = _first(
        db.table("invoices")
        .select("*,invoice_items(*)")
        .eq("id", invoice_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not row:
        raise InvoiceServiceError("Invoice not found", 404)
    client = None
    if row.get("client_id"):
        client = _first(
            db.table("clients")
            .select("id,name,company,phone,email,notes")
            .eq("id", row["client_id"])
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
    project = None
    if row.get("project_id"):
        project = _first(
            db.table("projects")
            .select("id,title,budget,currency")
            .eq("id", row["project_id"])
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
    user = _first(
        db.table("users")
        .select("id,gstin")
        .eq("id", user_id)
        .limit(1)
        .execute()
    ) or {}
    rate = _decimal(row.get("gst_rate"))
    client_gstin = extract_gstin((client or {}).get("notes"))
    warning = None
    if rate > 0 and not user.get("gstin"):
        warning = "Business GSTIN is missing. Confirm tax details before sending."
    elif rate > 0 and not client_gstin:
        warning = "Client GSTIN is missing. Confirm whether this should be a GST invoice before sending."

    result = dict(row)
    result["clients"] = client
    result["projects"] = project
    result["project_title"] = (project or {}).get("title")
    result["currency"] = (project or {}).get("currency") or "INR"
    result["tax_mode"] = "gst" if rate > 0 else "no_gst"
    result["gst_warning"] = warning
    result["client_gstin"] = client_gstin
    result["invoice_items"] = result.get("invoice_items") or []
    return result


def update_invoice_draft(
    db,
    user_id: str,
    invoice_id: str,
    *,
    status: str | None = None,
    due_date: str | None = None,
    gst_rate: Decimal | None = None,
    items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    current = fetch_invoice_detail(db, user_id, invoice_id)
    existing_items = {str(item["id"]): item for item in current.get("invoice_items") or []}

    if items is not None:
        retained: set[str] = set()
        for item in items:
            item_id = str(item.get("id") or "")
            payload = _normalise_item(item)
            if item_id:
                if item_id not in existing_items:
                    raise InvoiceServiceError("An invoice item does not belong to this invoice", 404)
                db.table("invoice_items").update(payload).eq("id", item_id).eq(
                    "invoice_id", invoice_id
                ).execute()
                retained.add(item_id)
            else:
                db.table("invoice_items").insert({"invoice_id": invoice_id, **payload}).execute()
        removed = [item_id for item_id in existing_items if item_id not in retained]
        if removed:
            db.table("invoice_items").delete().eq("invoice_id", invoice_id).in_("id", removed).execute()

    refreshed_items = items if items is not None else list(existing_items.values())
    subtotal = sum((_decimal(item.get("quantity")) * _decimal(item.get("unit_price")) for item in refreshed_items), Decimal("0"))
    subtotal = _money(subtotal)
    next_rate = gst_rate if gst_rate is not None else _decimal(current.get("gst_rate"))
    gst_amount = _money(subtotal * next_rate / Decimal("100"))
    total = _money(subtotal + gst_amount)
    payload: dict[str, Any] = {
        "subtotal": float(subtotal),
        "gst_rate": float(next_rate),
        "gst_amount": float(gst_amount),
        "total": float(total),
    }
    if status is not None:
        payload["status"] = status
    if due_date is not None:
        payload["due_date"] = due_date
    result = db.table("invoices").update(payload).eq("id", invoice_id).eq(
        "user_id", user_id
    ).execute()
    if not result.data:
        raise InvoiceServiceError("Invoice not found", 404)
    return fetch_invoice_detail(db, user_id, invoice_id)


def generate_and_store_pdf(db, user_id: str, invoice_id: str) -> dict[str, Any]:
    invoice = fetch_invoice_detail(db, user_id, invoice_id)
    buckets = db.storage.list_buckets()
    if not any(_bucket_name(bucket) == "invoices" for bucket in buckets):
        raise InvoiceServiceError(
            "PDF generation failed: Supabase Storage bucket 'invoices' is missing. Create it, then retry.",
            503,
        )
    user = _first(
        db.table("users")
        .select("id,email,business_name,gstin,address,city,state,pincode,phone")
        .eq("id", user_id)
        .limit(1)
        .execute()
    ) or {}
    client = invoice.get("clients") or {}
    project_context = latest_project_extraction(db, user_id, invoice.get("project_id"))
    extracted_client = (project_context or {}).get("client") or {}
    extracted_project = (project_context or {}).get("project") or {}
    line_items = [
        InvoiceLineItem(
            description=str(item.get("description") or "Services rendered"),
            quantity=float(item.get("quantity") or 0),
            unit_price=float(item.get("unit_price") or 0),
        )
        for item in invoice.get("invoice_items") or []
    ]
    if not line_items:
        raise InvoiceServiceError("PDF generation failed: invoice has no line items", 422)
    notes = [f"Project: {invoice.get('project_title') or 'Services'}"]
    if extracted_project.get("payment_terms"):
        notes.append(f"Payment terms: {extracted_project['payment_terms']}")
    invoice_data = InvoiceData(
        invoice_number=invoice["invoice_number"],
        invoice_date=_as_date(invoice.get("created_at")) or date.today(),
        due_date=_as_date(invoice.get("due_date")),
        business=BusinessProfile(
            name=user.get("business_name") or user.get("email") or "Freelancer",
            address=user.get("address") or "",
            city=user.get("city") or "",
            state=user.get("state") or "",
            pincode=user.get("pincode") or "",
            gstin=user.get("gstin"),
            email=user.get("email"),
            phone=user.get("phone"),
        ),
        client=ClientProfile(
            name=client.get("name") or extracted_client.get("name") or "Client",
            company=client.get("company") or extracted_client.get("company"),
            address=extracted_client.get("address"),
            gstin=extracted_client.get("gst_details") or invoice.get("client_gstin"),
        ),
        line_items=line_items,
        gst_rate=float(invoice.get("gst_rate") or 0),
        notes="\n".join(notes),
    )
    pdf_bytes = generate_invoice_pdf(invoice_data)
    path = f"{user_id}/{invoice_id}/{uuid.uuid4().hex}.pdf"
    try:
        bucket = db.storage.from_("invoices")
        bucket.upload(
            path=path,
            file=pdf_bytes,
            file_options={"content-type": "application/pdf"},
        )
        pdf_url = _signed_url(bucket, path)
    except Exception as exc:
        raise InvoiceServiceError(
            "PDF generation failed while uploading to Supabase Storage. Verify the invoices bucket policy.",
            503,
        ) from exc
    db.table("invoices").update({"pdf_url": path}).eq("id", invoice_id).eq(
        "user_id", user_id
    ).execute()
    logger.info("Generated invoice PDF for user-scoped invoice %s", invoice_id)
    return {"invoice_id": invoice_id, "pdf_url": str(pdf_url)}


def create_pdf_link(db, user_id: str, invoice_id: str) -> str:
    """Create a short-lived link for a stored private invoice PDF."""
    invoice = fetch_invoice_detail(db, user_id, invoice_id)
    stored = str(invoice.get("pdf_url") or "")
    if not stored:
        raise InvoiceServiceError("PDF not yet generated", 404)
    if stored.startswith(("https://", "http://")):
        return stored  # Legacy public URL rows.
    try:
        return _signed_url(db.storage.from_("invoices"), stored)
    except Exception as exc:
        raise InvoiceServiceError(
            "PDF generation failed while creating a secure download link. Verify the invoices bucket policy.",
            503,
        ) from exc


def invoiceable_amount(project) -> tuple[Decimal, bool]:
    budget = _decimal(project.budget)
    if project.advance_amount and project.advance_amount > 0:
        return min(_money(_decimal(project.advance_amount)), budget), True
    if project.advance_percent and 0 < project.advance_percent <= 100:
        return _money(budget * _decimal(project.advance_percent) / Decimal("100")), True
    return _money(budget), False


def build_draft_items(extraction: ExtractionResult, subtotal: Decimal, is_advance: bool) -> list[dict[str, Any]]:
    project = extraction.project
    if is_advance:
        description = f"Advance for {project.title}"
        return [_item_payload(description, subtotal)]
    deliverables = [item for item in (project.deliverables or []) if item.title.strip()]
    if not deliverables:
        return [_item_payload(project.title or "Services rendered", subtotal)]
    cents = int((subtotal * 100).to_integral_value(rounding=ROUND_HALF_UP))
    base, remainder = divmod(cents, len(deliverables))
    return [
        _item_payload(item.title, Decimal(base + (1 if index < remainder else 0)) / 100)
        for index, item in enumerate(deliverables)
    ]


def tax_context(extraction: ExtractionResult, user: dict[str, Any]) -> tuple[Decimal, str | None]:
    project = extraction.project
    text = " ".join(filter(None, [
        extraction.raw_notes,
        project.payment_terms if project else None,
        extraction.client.gst_details if extraction.client else None,
    ])).casefold()
    if any(phrase in text for phrase in ("no gst", "without gst", "non-gst", "nongst")):
        return Decimal("0"), None
    if not user.get("gstin"):
        return Decimal("0"), "Business GSTIN is missing; tax is excluded until reviewed."
    if not (extraction.client and extraction.client.gst_details):
        return Decimal("18"), "Client GSTIN is missing. Confirm whether this should be a GST invoice before sending."
    return Decimal("18"), None


def latest_project_extraction(db, user_id: str, project_id: str | None) -> dict[str, Any] | None:
    if not project_id:
        return None
    rows = (
        db.table("agent_runs")
        .select("extraction,actions_taken")
        .eq("user_id", user_id)
        .in_("status", ["applied", "completed"])
        .order("created_at", desc=True)
        .limit(50)
        .execute()
        .data
        or []
    )
    for row in rows:
        if _action_id(row.get("actions_taken"), "create_project", "project_id") == project_id:
            return row.get("extraction") or None
    return None


def extract_gstin(value: str | None) -> str | None:
    match = GSTIN_PATTERN.search(value or "")
    return match.group(0).upper() if match else None


def _normalise_item(item: dict[str, Any]) -> dict[str, Any]:
    description = str(item.get("description") or "").strip()
    quantity = _decimal(item.get("quantity"))
    unit_price = _decimal(item.get("unit_price"))
    if not description or quantity <= 0 or unit_price < 0:
        raise InvoiceServiceError("Invoice items require a description, positive quantity, and non-negative price", 422)
    return {
        "description": description,
        "quantity": float(quantity),
        "unit_price": float(_money(unit_price)),
        "amount": float(_money(quantity * unit_price)),
    }


def _item_payload(description: str, amount: Decimal) -> dict[str, Any]:
    return {
        "description": description,
        "quantity": 1.0,
        "unit_price": float(_money(amount)),
        "amount": float(_money(amount)),
    }


def _action_id(actions: Any, tool: str, key: str) -> str | None:
    for action in actions or []:
        if action.get("tool") == tool and action.get("success"):
            value = (action.get("output") or {}).get(key)
            if value:
                return str(value)
    return None


def _first(result) -> dict[str, Any] | None:
    data = result.data
    if isinstance(data, list):
        return data[0] if data else None
    return data if isinstance(data, dict) else None


def _decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value or 0))
    except Exception as exc:
        raise InvoiceServiceError("Invoice contains an invalid numeric value", 422) from exc


def _money(value: Decimal) -> Decimal:
    return value.quantize(MONEY, rounding=ROUND_HALF_UP)


def _as_date(value: Any) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _bucket_name(bucket: Any) -> str | None:
    if isinstance(bucket, dict):
        return bucket.get("name")
    return getattr(bucket, "name", None)


def _signed_url(bucket: Any, path: str) -> str:
    result = bucket.create_signed_url(path, 3600)
    if isinstance(result, dict):
        url = result.get("signedURL") or result.get("signedUrl") or result.get("signed_url")
    else:
        url = getattr(result, "signed_url", None) or getattr(result, "signedURL", None)
    if not url:
        raise InvoiceServiceError("Supabase Storage did not return a PDF download URL", 503)
    return str(url)
