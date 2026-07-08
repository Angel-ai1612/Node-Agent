"""
Invoices router.

GET  /invoices/          — list invoices for current user
GET  /invoices/{id}      — get invoice + line items
GET  /invoices/{id}/pdf  — redirect to PDF download URL
POST /invoices/{id}/send — mark as sent (update status)
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse

from app.database import get_db
from app.routers.auth import CurrentUser, get_current_user

logger = logging.getLogger("routers.invoices")
router = APIRouter()


@router.get("/")
async def list_invoices(user: Annotated[CurrentUser, Depends(get_current_user)]):
    db = get_db()
    result = (
        db.table("invoices")
        .select("id, invoice_number, status, total, due_date, pdf_url, created_at, clients(name, company)")
        .eq("user_id", user.id)
        .order("created_at", desc=True)
        .execute()
    )
    return result.data


@router.get("/{invoice_id}")
async def get_invoice(
    invoice_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    db = get_db()
    result = (
        db.table("invoices")
        .select("*, invoice_items(*), clients(name, company, phone, email)")
        .eq("id", invoice_id)
        .eq("user_id", user.id)
        .single()
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return result.data


@router.get("/{invoice_id}/pdf")
async def get_invoice_pdf(
    invoice_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """Redirect to the Supabase Storage PDF URL."""
    db = get_db()
    result = (
        db.table("invoices")
        .select("pdf_url")
        .eq("id", invoice_id)
        .eq("user_id", user.id)
        .single()
        .execute()
    )
    if not result.data or not result.data.get("pdf_url"):
        raise HTTPException(status_code=404, detail="PDF not yet generated")
    return RedirectResponse(url=result.data["pdf_url"])


@router.post("/{invoice_id}/send")
async def mark_invoice_sent(
    invoice_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """Mark invoice as sent after user taps the WhatsApp link."""
    db = get_db()
    result = (
        db.table("invoices")
        .update({"status": "sent"})
        .eq("id", invoice_id)
        .eq("user_id", user.id)
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return {"status": "sent"}
