"""Authenticated invoice draft, WhatsApp preview, and PDF endpoints."""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field

from app.database import get_db
from app.routers.auth import CurrentUser, get_current_user
from app.services.invoice_service import (
    InvoiceServiceError,
    create_pdf_link,
    fetch_invoice_detail,
    generate_and_store_pdf,
    update_invoice_draft,
)
from app.services.whatsapp_service import (
    build_invoice_followup_message,
    build_whatsapp_link,
    normalize_indian_phone,
)
from app.services.usage import record_usage

logger = logging.getLogger("routers.invoices")
router = APIRouter()


class InvoiceItemPatch(BaseModel):
    id: str | None = None
    description: str = Field(min_length=1, max_length=500)
    quantity: Decimal = Field(gt=0, le=10000)
    unit_price: Decimal = Field(ge=0, le=100000000)


class InvoicePatch(BaseModel):
    status: Literal["draft", "sent", "paid", "cancelled", "overdue"] | None = None
    due_date: date | None = None
    gst_rate: Decimal | None = Field(default=None, ge=0, le=30)
    items: list[InvoiceItemPatch] | None = Field(default=None, min_length=1, max_length=100)


@router.get("/")
async def list_invoices(user: Annotated[CurrentUser, Depends(get_current_user)]):
    db = get_db()
    result = (
        db.table("invoices")
        .select("id,user_id,client_id,project_id,invoice_number,status,subtotal,gst_rate,gst_amount,total,due_date,pdf_url,created_at")
        .eq("user_id", user.id)
        .order("created_at", desc=True)
        .execute()
    )
    rows = result.data or []
    client_ids = list({row["client_id"] for row in rows if row.get("client_id")})
    project_ids = list({row["project_id"] for row in rows if row.get("project_id")})
    clients = {}
    if client_ids:
        client_rows = db.table("clients").select("id,name,company").eq(
            "user_id", user.id
        ).in_("id", client_ids).execute().data or []
        clients = {row["id"]: row for row in client_rows}
    projects = {}
    if project_ids:
        project_rows = db.table("projects").select("id,title,currency").eq(
            "user_id", user.id
        ).in_("id", project_ids).execute().data or []
        projects = {row["id"]: row for row in project_rows}
    return [
        {**row, "clients": clients.get(row.get("client_id")), "projects": projects.get(row.get("project_id"))}
        for row in rows
    ]


@router.get("/{invoice_id}")
async def get_invoice(
    invoice_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    try:
        return fetch_invoice_detail(get_db(), user.id, invoice_id)
    except InvoiceServiceError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.patch("/{invoice_id}")
async def patch_invoice(
    invoice_id: str,
    body: InvoicePatch,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    try:
        return update_invoice_draft(
            get_db(),
            user.id,
            invoice_id,
            status=body.status,
            due_date=body.due_date.isoformat() if body.due_date else None,
            gst_rate=body.gst_rate,
            items=[item.model_dump() for item in body.items] if body.items is not None else None,
        )
    except InvoiceServiceError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    except Exception as exc:
        logger.exception("Invoice update failed for user-scoped invoice %s", invoice_id)
        raise HTTPException(503, "Invoice generation failed while saving the draft") from exc


@router.post("/{invoice_id}/whatsapp-link")
async def invoice_whatsapp_link(
    invoice_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    db = get_db()
    try:
        invoice = fetch_invoice_detail(db, user.id, invoice_id)
    except InvoiceServiceError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    client = invoice.get("clients") or {}
    message = build_invoice_followup_message(
        client_name=client.get("name") or "there",
        invoice_number=invoice["invoice_number"],
        amount=float(invoice.get("total") or 0),
        project_title=invoice.get("project_title"),
        due_date=invoice.get("due_date"),
    )
    phone = normalize_indian_phone(client.get("phone"))
    masked = f"********{phone[-4:]}" if phone else "missing"
    logger.info("Generated WhatsApp preview for invoice %s phone=%s", invoice_id, masked)
    url = build_whatsapp_link(phone, message) if phone else None
    if url:
        record_usage(
            user.id,
            "whatsapp_link_generated",
            {"invoice_id": invoice_id},
            db=db,
        )
    return {
        "message": message,
        "url": url,
        "phone_available": bool(phone),
    }


@router.post("/{invoice_id}/pdf")
async def create_invoice_pdf(
    invoice_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    db = get_db()
    try:
        result = generate_and_store_pdf(db, user.id, invoice_id)
        record_usage(
            user.id,
            "invoice_pdf_generated",
            {"invoice_id": invoice_id},
            db=db,
        )
        return result
    except InvoiceServiceError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    except Exception as exc:
        logger.exception("PDF generation failed for user-scoped invoice %s", invoice_id)
        raise HTTPException(503, "PDF generation failed. Verify Supabase Storage configuration.") from exc


@router.get("/{invoice_id}/pdf")
async def get_invoice_pdf(
    invoice_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    try:
        pdf_url = create_pdf_link(get_db(), user.id, invoice_id)
    except InvoiceServiceError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    return RedirectResponse(url=pdf_url)


@router.get("/{invoice_id}/pdf-link")
async def get_invoice_pdf_link(
    invoice_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    try:
        return {"pdf_url": create_pdf_link(get_db(), user.id, invoice_id)}
    except InvoiceServiceError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc


@router.post("/{invoice_id}/send")
async def mark_invoice_sent(
    invoice_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    try:
        updated = update_invoice_draft(get_db(), user.id, invoice_id, status="sent")
    except InvoiceServiceError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    return {"status": updated["status"]}
