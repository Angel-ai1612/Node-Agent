"""
Client tools.

create_client: Upserts a client record.
  - If a client with the same name already exists for this user, updates it.
  - Otherwise creates a new record.
  Returns the client_id.
"""

from __future__ import annotations

import logging

from supabase import Client

from app.agent.state import AgentState, ExtractedClient, ToolCall

logger = logging.getLogger("agent.tools.client")


def create_client_tool(
    state: AgentState,
    db: Client,
) -> tuple[dict, ToolCall]:
    """
    Create or update client record in Supabase.
    Returns partial state update + a ToolCall record.
    """
    extraction = state["extraction"]
    client_data: ExtractedClient = extraction.client
    user_id = state["user_id"]

    if not client_data or not client_data.name:
        return {}, ToolCall(
            tool="create_client",
            input={},
            output={},
            success=False,
            error="No client name was extracted",
        )

    payload = {
        "user_id": user_id,
        "name": client_data.name,
        "company": client_data.company,
        "phone": client_data.phone,
        "email": client_data.email,
        "notes": " | ".join(
            part
            for part in (
                f"Address: {client_data.address}" if client_data.address else None,
                f"GSTIN: {client_data.gst_details}" if client_data.gst_details else None,
            )
            if part
        ) or None,
    }

    try:
        existing = None
        for field, value in (
            ("email", client_data.email),
            ("company", client_data.company),
            ("name", client_data.name),
        ):
            if not value or not value.strip():
                continue
            candidate = (
                db.table("clients")
                .select("id")
                .eq("user_id", user_id)
                .ilike(field, value.strip())
                .limit(1)
                .execute()
            )
            if candidate.data:
                existing = candidate
                break

        if existing and existing.data:
            client_id = existing.data[0]["id"]
            # Update with any new info (don't overwrite non-null with null)
            update_payload = {k: v for k, v in payload.items() if v is not None and k != "user_id"}
            (
                db.table("clients")
                .update(update_payload)
                .eq("id", client_id)
                .eq("user_id", user_id)
                .execute()
            )
            action = "updated"
        else:
            result = db.table("clients").insert(payload).execute()
            client_id = result.data[0]["id"]
            action = "created"

        logger.info(f"[create_client] {action} client_id={client_id}")
        tool_call = ToolCall(
            tool="create_client",
            input={"name": client_data.name},
            output={"client_id": client_id, "action": action},
            success=True,
        )
        return {"client_id": client_id}, tool_call

    except Exception as e:
        logger.error(f"[create_client] failed: {e}")
        tool_call = ToolCall(
            tool="create_client",
            input={"name": client_data.name},
            output={},
            success=False,
            error=str(e),
        )
        return {}, tool_call
