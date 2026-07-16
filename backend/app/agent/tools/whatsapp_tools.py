"""
WhatsApp tool.

Generates wa.me deep links for follow-up messages.
No Meta API — just builds the URL. Stored in agent run output
so the frontend can render a tappable button.
"""

from __future__ import annotations

import logging

from supabase import Client

from app.agent.state import AgentState, ToolCall
from app.services.whatsapp_service import (
    build_whatsapp_link,
    build_invoice_followup_message,
    build_project_kickoff_message,
    normalize_indian_phone,
)

logger = logging.getLogger("agent.tools.whatsapp")


def build_whatsapp_links_tool(state: AgentState, db: Client) -> tuple[dict, ToolCall]:
    """
    Build wa.me links for:
    1. Invoice follow-up (if invoice was drafted)
    2. Project kickoff confirmation (if new project)

    Links are stored in the tool output — the frontend renders them as buttons.
    """
    extraction = state["extraction"]
    client = extraction.client if extraction else None
    project = extraction.project if extraction else None

    if not client or not client.phone:
        return {}, ToolCall(
            tool="build_whatsapp_links",
            input={},
            output={"skipped": True, "reason": "No client phone number available"},
            success=True,
        )

    phone = normalize_indian_phone(client.phone)
    if not phone:
        return {}, ToolCall(
            tool="build_whatsapp_links",
            input={},
            output={"skipped": True, "reason": "Client phone number is not a valid Indian mobile number"},
            success=True,
        )
    links = {}

    # Invoice follow-up link (if we have an invoice)
    invoice_id = state.get("invoice_id")
    if invoice_id:
        try:
            inv = db.table("invoices").select("invoice_number,total,due_date").eq(
                "id", invoice_id
            ).eq("user_id", state["user_id"]).single().execute().data
            message = build_invoice_followup_message(
                client_name=client.name,
                invoice_number=inv["invoice_number"],
                amount=float(inv["total"]),
                project_title=project.title if project else None,
                due_date=inv.get("due_date"),
            )
            links["invoice_followup"] = build_whatsapp_link(phone, message)
        except Exception as e:
            logger.warning(f"[whatsapp_tool] invoice link failed: {e}")

    # Project kickoff link (always if project exists)
    if project:
        deliverable_titles = [d.title for d in project.deliverables]
        message = build_project_kickoff_message(
            client_name=client.name,
            project_title=project.title,
            deliverables=deliverable_titles,
            start_date=project.start_date,
        )
        links["project_kickoff"] = build_whatsapp_link(phone, message)

    logger.info(f"[whatsapp_tool] generated {len(links)} links")
    return (
        {},
        ToolCall(
            tool="build_whatsapp_links",
            input={"phone": phone[-4:].rjust(len(phone), "*")},  # mask phone in logs
            output=links,
            success=True,
        ),
    )
