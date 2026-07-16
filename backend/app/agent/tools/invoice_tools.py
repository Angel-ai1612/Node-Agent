"""Agent adapters for deterministic invoice services."""

from __future__ import annotations

from supabase import Client

from app.agent.state import AgentState, ToolCall
from app.services.invoice_service import (
    InvoiceServiceError,
    draft_invoice_for_run,
    generate_and_store_pdf,
)


def draft_invoice_tool(state: AgentState, db: Client) -> tuple[dict, ToolCall]:
    actions = []
    if state.get("client_id"):
        actions.append({
            "tool": "create_client", "success": True,
            "output": {"client_id": state["client_id"]},
        })
    if state.get("project_id"):
        actions.append({
            "tool": "create_project", "success": True,
            "output": {"project_id": state["project_id"]},
        })
    try:
        invoice = draft_invoice_for_run(db, state["user_id"], {
            "status": "applied",
            "extraction": state["extraction"].model_dump(),
            "actions_taken": actions,
        })
        return {"invoice_id": invoice["id"]}, ToolCall(
            tool="draft_invoice",
            input={"project_id": state.get("project_id")},
            output={
                "invoice_id": invoice["id"],
                "invoice_number": invoice["invoice_number"],
                "total": invoice["total"],
                "action": invoice.get("draft_action", "created"),
            },
            success=True,
        )
    except InvoiceServiceError as exc:
        return {}, ToolCall(
            tool="draft_invoice", input={}, output={}, success=False, error=str(exc)
        )


def generate_invoice_pdf_tool(state: AgentState, db: Client) -> tuple[dict, ToolCall]:
    invoice_id = state.get("invoice_id")
    if not invoice_id:
        return {}, ToolCall(
            tool="generate_invoice_pdf", input={}, output={}, success=False,
            error="No invoice_id - draft_invoice must run first",
        )
    try:
        result = generate_and_store_pdf(db, state["user_id"], invoice_id)
        return {}, ToolCall(
            tool="generate_invoice_pdf",
            input={"invoice_id": invoice_id},
            output={"pdf_url": result["pdf_url"]},
            success=True,
        )
    except InvoiceServiceError as exc:
        return {}, ToolCall(
            tool="generate_invoice_pdf", input={"invoice_id": invoice_id},
            output={}, success=False, error=str(exc),
        )
