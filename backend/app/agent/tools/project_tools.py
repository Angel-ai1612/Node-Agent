"""
Project tools.

create_project: Creates a project record linked to the client.
create_deliverables: Bulk-inserts deliverable rows for the project.
"""

from __future__ import annotations

import logging
from datetime import date

from supabase import Client

from app.agent.state import AgentState, ExtractedProject, ToolCall

logger = logging.getLogger("agent.tools.project")


def create_project_tool(state: AgentState, db: Client) -> tuple[dict, ToolCall]:
    project_data: ExtractedProject = state["extraction"].project
    user_id = state["user_id"]
    client_id = state.get("client_id")

    payload = {
        "user_id": user_id,
        "client_id": client_id,
        "title": project_data.title,
        "status": "active",
        "budget": project_data.budget,
        "currency": project_data.currency or "INR",
        "start_date": _safe_date(project_data.start_date),
        "end_date": _safe_date(project_data.end_date or project_data.deadline),
    }

    try:
        result = db.table("projects").insert(payload).execute()
        project_id = result.data[0]["id"]
        logger.info(f"[create_project] project_id={project_id}")

        tool_call = ToolCall(
            tool="create_project",
            input={"title": project_data.title, "budget": project_data.budget},
            output={"project_id": project_id},
            success=True,
        )
        return {"project_id": project_id}, tool_call

    except Exception as e:
        logger.error(f"[create_project] failed: {e}")
        tool_call = ToolCall(
            tool="create_project",
            input={"title": project_data.title},
            output={},
            success=False,
            error=str(e),
        )
        return {}, tool_call


def create_deliverables_tool(state: AgentState, db: Client) -> tuple[dict, ToolCall]:
    project_data: ExtractedProject = state["extraction"].project
    project_id = state.get("project_id")
    doc_id = state["doc_id"]

    if not project_id:
        tool_call = ToolCall(
            tool="create_deliverables",
            input={},
            output={},
            success=False,
            error="No project_id in state — create_project must run first",
        )
        return {}, tool_call

    rows = [
        {
            "project_id": project_id,
            "title": d.title,
            "description": d.description,
            "due_date": _safe_date(d.due_date),
            "status": "pending",
            "extracted_from": doc_id,
        }
        for d in project_data.deliverables
    ]

    try:
        result = db.table("deliverables").insert(rows).execute()
        count = len(result.data)
        logger.info(f"[create_deliverables] inserted {count} deliverables")

        tool_call = ToolCall(
            tool="create_deliverables",
            input={"count": count},
            output={"inserted": count},
            success=True,
        )
        return {}, tool_call

    except Exception as e:
        logger.error(f"[create_deliverables] failed: {e}")
        tool_call = ToolCall(
            tool="create_deliverables",
            input={},
            output={},
            success=False,
            error=str(e),
        )
        return {}, tool_call


def _safe_date(value: str | None) -> str | None:
    """Return value if it looks like YYYY-MM-DD, else None."""
    if not value:
        return None
    try:
        date.fromisoformat(value)
        return value
    except ValueError:
        return None
