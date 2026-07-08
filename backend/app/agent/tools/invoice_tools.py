"""
Invoice tools.

draft_invoice:       Creates invoice + line items in Supabase.
generate_invoice_pdf: Generates PDF via ReportLab, uploads to Supabase Storage,
                      attaches URL to invoice record.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, timedelta

from supabase import Client

from app.agent.state import AgentState, ToolCall
from app.services.invoice_generator import (
    generate_invoice_pdf, InvoiceData, InvoiceLineItem,
    BusinessProfile, ClientProfile,
)

logger = logging.getLogger("agent.tools.invoice")


def draft_invoice_tool(state: AgentState, db: Client) -> tuple[dict, ToolCall]:
    """
    Create invoice record + line items in Supabase.
    Derives line items from project deliverables and budget.
    """
    extraction = state["extraction"]
    project = extraction.project
    client_id = state.get("client_id")
    project_id = state.get("project_id")
    user_id = state["user_id"]

    if not project or not project.budget:
        return {}, ToolCall(
            tool="draft_invoice", input={}, output={},
            success=False, error="No project budget to invoice",
        )

    # Generate sequential invoice number
    count_result = (
        db.table("invoices")
        .select("id", count="exact")
        .eq("user_id", user_id)
        .execute()
    )
    seq = (count_result.count or 0) + 1
    invoice_number = f"INV-{date.today().year}-{seq:03d}"

    subtotal = project.budget
    gst_rate = 18.0
    gst_amount = round(subtotal * gst_rate / 100, 2)
    total = round(subtotal + gst_amount, 2)
    due_date = (date.today() + timedelta(days=15)).isoformat()

    try:
        inv_result = db.table("invoices").insert({
            "user_id": user_id,
            "client_id": client_id,
            "project_id": project_id,
            "invoice_number": invoice_number,
            "status": "draft",
            "subtotal": subtotal,
            "gst_rate": gst_rate,
            "gst_amount": gst_amount,
            "total": total,
            "due_date": due_date,
        }).execute()
        invoice_id = inv_result.data[0]["id"]

        # Insert line items — one per deliverable or a single project line
        if project.deliverables:
            per_item = round(subtotal / len(project.deliverables), 2)
            items = [
                {"invoice_id": invoice_id, "description": d.title,
                 "quantity": 1, "unit_price": per_item, "amount": per_item}
                for d in project.deliverables
            ]
        else:
            items = [{"invoice_id": invoice_id, "description": project.title or "Services rendered",
                      "quantity": 1, "unit_price": subtotal, "amount": subtotal}]

        db.table("invoice_items").insert(items).execute()

        logger.info(f"[draft_invoice] invoice_id={invoice_id} number={invoice_number} total=₹{total}")
        return (
            {"invoice_id": invoice_id},
            ToolCall(
                tool="draft_invoice",
                input={"invoice_number": invoice_number, "total": total},
                output={"invoice_id": invoice_id, "invoice_number": invoice_number, "total": total},
                success=True,
            ),
        )

    except Exception as e:
        logger.error(f"[draft_invoice] failed: {e}")
        return {}, ToolCall(tool="draft_invoice", input={}, output={}, success=False, error=str(e))


def generate_invoice_pdf_tool(state: AgentState, db: Client) -> tuple[dict, ToolCall]:
    """
    Generate PDF for an existing invoice record and upload to Supabase Storage.
    Requires draft_invoice to have run first (invoice_id in state).
    """
    invoice_id = state.get("invoice_id")
    user_id = state["user_id"]

    if not invoice_id:
        return {}, ToolCall(
            tool="generate_invoice_pdf", input={}, output={},
            success=False, error="No invoice_id — draft_invoice must run first",
        )

    try:
        # Fetch full invoice data
        inv = db.table("invoices").select("*, invoice_items(*)").eq("id", invoice_id).single().execute().data
        client = db.table("clients").select("*").eq("id", inv["client_id"]).single().execute().data if inv.get("client_id") else {}
        user = db.table("users").select("*").eq("id", user_id).single().execute().data

        business = BusinessProfile(
            name=user.get("business_name") or user.get("email", "Freelancer"),
            address=user.get("address", ""),
            city=user.get("city", ""),
            state=user.get("state", ""),
            pincode=user.get("pincode", ""),
            gstin=user.get("gstin"),
            email=user.get("email"),
            phone=user.get("phone"),
        )

        client_profile = ClientProfile(
            name=client.get("name", "Client"),
            company=client.get("company"),
            gstin=client.get("gstin"),
        )

        line_items = [
            InvoiceLineItem(
                description=item["description"],
                quantity=float(item["quantity"]),
                unit_price=float(item["unit_price"]),
            )
            for item in (inv.get("invoice_items") or [])
        ]

        invoice_data = InvoiceData(
            invoice_number=inv["invoice_number"],
            invoice_date=date.today(),
            due_date=date.fromisoformat(inv["due_date"]) if inv.get("due_date") else None,
            business=business,
            client=client_profile,
            line_items=line_items,
        )

        pdf_bytes = generate_invoice_pdf(invoice_data)

        # Upload to Supabase Storage
        filename = f"{user_id}/{invoice_id}.pdf"
        db.storage.from_("invoices").upload(
            path=filename,
            file=pdf_bytes,
            file_options={"content-type": "application/pdf"},
        )

        # Get public URL
        pdf_url = db.storage.from_("invoices").get_public_url(filename)

        # Update invoice record with PDF URL
        db.table("invoices").update({"pdf_url": pdf_url}).eq("id", invoice_id).execute()

        logger.info(f"[generate_invoice_pdf] uploaded to {pdf_url}")
        return (
            {},
            ToolCall(
                tool="generate_invoice_pdf",
                input={"invoice_id": invoice_id},
                output={"pdf_url": pdf_url},
                success=True,
            ),
        )

    except Exception as e:
        logger.error(f"[generate_invoice_pdf] failed: {e}")
        return {}, ToolCall(tool="generate_invoice_pdf", input={}, output={}, success=False, error=str(e))
