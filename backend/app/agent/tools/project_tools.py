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

    if not project_data or not project_data.title:
        return {}, ToolCall(
            tool="create_project",
            input={},
            output={},
            success=False,
            error="No project title was extracted",
        )

    deadline = _safe_date(project_data.end_date or project_data.deadline)

    payload = {
        "user_id": user_id,
        "client_id": client_id,
        "title": project_data.title,
        "status": "active",
        "budget": project_data.budget,
        "currency": project_data.currency or "INR",
        "start_date": _safe_date(project_data.start_date),
        "end_date": deadline,
    }

    try:
        existing_query = (
            db.table("projects")
            .select("id")
            .eq("user_id", user_id)
            .ilike("title", project_data.title.strip())
        )
        existing_query = (
            existing_query.eq("client_id", client_id)
            if client_id
            else existing_query.is_("client_id", "null")
        )
        existing_query = (
            existing_query.eq("end_date", deadline)
            if deadline
            else existing_query.is_("end_date", "null")
        )
        existing = existing_query.limit(1).execute()

        if existing.data:
            project_id = existing.data[0]["id"]
            update_payload = {
                key: value
                for key, value in payload.items()
                if value is not None and key not in {"user_id", "client_id"}
            }
            (
                db.table("projects")
                .update(update_payload)
                .eq("id", project_id)
                .eq("user_id", user_id)
                .execute()
            )
            action = "updated"
        else:
            result = db.table("projects").insert(payload).execute()
            project_id = result.data[0]["id"]
            action = "created"

        logger.info(f"[create_project] {action} project_id={project_id}")

        tool_call = ToolCall(
            tool="create_project",
            input={"title": project_data.title, "budget": project_data.budget},
            output={"project_id": project_id, "action": action},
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
    user_id = state["user_id"]

    if not project_id:
        tool_call = ToolCall(
            tool="create_deliverables",
            input={},
            output={},
            success=False,
            error="No project_id in state — create_project must run first",
        )
        return {}, tool_call

    try:
        owned_project = (
            db.table("projects")
            .select("id")
            .eq("id", project_id)
            .eq("user_id", user_id)
            .limit(1)
            .execute()
        )
        if not owned_project.data:
            raise ValueError("Project not found for authenticated user")

        existing = (
            db.table("deliverables")
            .select("id,title,due_date")
            .eq("project_id", project_id)
            .execute()
        )
        existing_keys = {
            (_normalise_title(row.get("title")), row.get("due_date"))
            for row in (existing.data or [])
        }
        rows = []
        seen_keys = set(existing_keys)
        for deliverable in project_data.deliverables:
            due_date = _safe_date(deliverable.due_date)
            key = (_normalise_title(deliverable.title), due_date)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            rows.append(
                {
                    "project_id": project_id,
                    "title": deliverable.title,
                    "description": deliverable.description,
                    "due_date": due_date,
                    "status": "pending",
                    "extracted_from": doc_id,
                }
            )

        result = db.table("deliverables").insert(rows).execute() if rows else None
        inserted = len(result.data or []) if result else 0
        skipped = len(project_data.deliverables) - len(rows)
        logger.info(
            "[create_deliverables] inserted=%s skipped=%s project_id=%s",
            inserted,
            skipped,
            project_id,
        )

        tool_call = ToolCall(
            tool="create_deliverables",
            input={"count": len(project_data.deliverables)},
            output={"inserted": inserted, "skipped": skipped},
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


def _normalise_title(value: str | None) -> str:
    return " ".join((value or "").casefold().split())
