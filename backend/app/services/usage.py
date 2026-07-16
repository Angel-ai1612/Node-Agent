"""Best-effort usage event recording and authenticated usage summaries."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException

from app.database import get_db

logger = logging.getLogger("services.usage")

VALID_EVENT_TYPES = {
    "upload",
    "analyze",
    "ask",
    "agent_run",
    "document_indexed",
    "document_failed",
    "review_approved",
    "invoice_drafted",
    "invoice_pdf_generated",
    "whatsapp_link_generated",
}

SUMMARY_KEYS = {
    "upload": "uploads",
    "analyze": "analyzes",
    "ask": "asks",
    "agent_run": "agent_runs",
    "document_indexed": "indexed_documents",
    "document_failed": "failed_documents",
    "review_approved": "review_approvals",
    "invoice_drafted": "invoice_drafts",
    "invoice_pdf_generated": "invoice_pdfs",
    "whatsapp_link_generated": "whatsapp_links",
}


def record_usage(
    user_id: str,
    event_type: str,
    metadata: dict[str, Any] | None = None,
    *,
    db=None,
) -> bool:
    """Record one event without ever failing the user's primary action."""
    if event_type not in VALID_EVENT_TYPES:
        logger.warning("Ignored unknown usage event type: %s", event_type)
        return False

    try:
        client = db or get_db()
        client.table("usage_events").insert({
            "user_id": user_id,
            "event_type": event_type,
            "metadata": metadata or {},
        }).execute()
        return True
    except Exception as exc:
        logger.warning("Usage event could not be recorded (%s): %s", event_type, exc)
        return False


def empty_usage_summary() -> dict[str, Any]:
    empty = {key: 0 for key in SUMMARY_KEYS.values()}
    return {"today": dict(empty), "month": dict(empty), "last_activity": None}


def get_usage_summary(user_id: str, *, db=None) -> dict[str, Any]:
    """Count the current user's events for UTC today and calendar month."""
    now = datetime.now(timezone.utc)
    today_prefix = now.date().isoformat()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0).isoformat()

    try:
        client = db or get_db()
        rows = (
            client.table("usage_events")
            .select("event_type,metadata,created_at")
            .eq("user_id", user_id)
            .gte("created_at", month_start)
            .execute()
            .data
            or []
        )
        last_activity_rows = (
            client.table("usage_events")
            .select("event_type,metadata,created_at")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .limit(1)
            .execute()
            .data
            or []
        )
    except Exception as exc:
        logger.error("Usage summary query failed: %s", exc)
        raise HTTPException(
            status_code=503,
            detail="Usage tracking schema is unavailable. Run the SQL in docs/schema-update.md in Supabase, then retry.",
        ) from exc

    summary = empty_usage_summary()
    for row in rows:
        key = SUMMARY_KEYS.get(str(row.get("event_type", "")))
        if not key:
            continue
        summary["month"][key] += 1
        if str(row.get("created_at", "")).startswith(today_prefix):
            summary["today"][key] += 1
    if last_activity_rows:
        latest = last_activity_rows[0]
        summary["last_activity"] = {
            "event_type": latest.get("event_type"),
            "created_at": latest.get("created_at"),
            "metadata": latest.get("metadata") or {},
        }
    return summary
