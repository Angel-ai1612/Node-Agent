"""
Calendar tool.

Creates Google Calendar events for project deadlines.
Skips gracefully if the user hasn't connected Google Calendar yet.
"""

from __future__ import annotations

import logging
from datetime import date

from supabase import Client

from app.agent.state import AgentState, ToolCall
from app.services.calendar_service import CalendarEvent, create_calendar_event

logger = logging.getLogger("agent.tools.calendar")


async def create_calendar_events_tool(state: AgentState, db: Client) -> tuple[dict, ToolCall]:
    """
    Create Google Calendar events for all deliverables that have a due_date.
    Requires the user to have a google_refresh_token stored in their profile.
    """
    extraction = state["extraction"]
    user_id = state["user_id"]
    project = extraction.project

    if not project or not project.deliverables:
        return {}, ToolCall(
            tool="create_calendar_events", input={}, output={},
            success=False, error="No deliverables with dates to add",
        )

    # Check if user has connected Google Calendar
    user = db.table("users").select("google_refresh_token").eq("id", user_id).single().execute().data
    refresh_token = user.get("google_refresh_token") if user else None

    if not refresh_token:
        logger.info("[create_calendar_events] user has no Google refresh token — skipping")
        return {}, ToolCall(
            tool="create_calendar_events",
            input={},
            output={"skipped": True, "reason": "Google Calendar not connected"},
            success=True,  # not a failure — just skipped
        )

    deliverables_with_dates = [
        d for d in project.deliverables if d.due_date
    ]

    if not deliverables_with_dates:
        return {}, ToolCall(
            tool="create_calendar_events",
            input={},
            output={"skipped": True, "reason": "No deliverables have due dates"},
            success=True,
        )

    created_events = []
    client_name = extraction.client.name if extraction.client else "Client"

    for deliverable in deliverables_with_dates:
        try:
            event_id = await create_calendar_event(
                refresh_token=refresh_token,
                event=CalendarEvent(
                    title=f"🗓 {deliverable.title} — {client_name}",
                    description=(
                        f"Project: {project.title}\n"
                        f"Client: {client_name}\n"
                        f"Deliverable: {deliverable.description or deliverable.title}"
                    ),
                    date=date.fromisoformat(deliverable.due_date),
                ),
            )
            created_events.append({"title": deliverable.title, "event_id": event_id})
        except Exception as e:
            logger.warning(f"[create_calendar_events] failed for '{deliverable.title}': {e}")

    logger.info(f"[create_calendar_events] created {len(created_events)} events")
    return (
        {},
        ToolCall(
            tool="create_calendar_events",
            input={"count": len(deliverables_with_dates)},
            output={"created": created_events},
            success=True,
        ),
    )
