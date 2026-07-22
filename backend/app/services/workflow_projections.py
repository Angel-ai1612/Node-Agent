"""Async projections from workflow_events into read models.

Each function is idempotent — safe to call multiple times for the same
execution_id.  Callers (the agent router or graph) invoke these after
the execution completes.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta

from app.database import get_db

logger = logging.getLogger("services.workflow_projections")

_EVENT_SELECT = "execution_id,event_type,event_name,duration_ms,created_at"


def project_execution_summary(execution_id: str, user_id: str, *, db=None) -> dict | None:
    """Read events for a single execution and upsert the summary read model.

    Returns the summary dict or None on failure.
    """
    try:
        client = db or get_db()
        rows = (
            client.table("workflow_events")
            .select(_EVENT_SELECT)
            .eq("execution_id", execution_id)
            .order("created_at")
            .execute()
            .data
            or []
        )
    except Exception as exc:
        logger.warning("project_execution_summary: query failed: %s", exc)
        return None

    started_at = None
    completed_at = None
    status = "unknown"
    node_count = 0
    tool_count = 0
    error_message = None

    for row in rows:
        et = row.get("event_type", "")
        if et == "started":
            started_at = row.get("created_at")
        elif et == "completed":
            completed_at = row.get("created_at")
            status = "completed"
        elif et == "failed":
            status = "failed"
            error_message = (row.get("payload") or {}).get("error") or ""
        elif et == "node_completed":
            node_count += 1
        elif et == "tool_executed":
            tool_count += 1

    if started_at and completed_at:
        try:
            start = datetime.fromisoformat(started_at)
            end = datetime.fromisoformat(completed_at)
            duration_ms = int((end - start).total_seconds() * 1000)
        except (ValueError, TypeError):
            duration_ms = None
    else:
        duration_ms = None

    try:
        client.table("workflow_execution_summary").upsert({
            "execution_id": execution_id,
            "workflow_type": "agent_execution",
            "user_id": user_id,
            "status": status,
            "started_at": started_at,
            "completed_at": completed_at,
            "duration_ms": duration_ms,
            "node_count": node_count,
            "tool_count": tool_count,
            "error_message": error_message,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }).execute()
    except Exception as exc:
        logger.warning("project_execution_summary: upsert failed: %s", exc)
        return None

    return {
        "execution_id": execution_id,
        "status": status,
        "duration_ms": duration_ms,
        "node_count": node_count,
        "tool_count": tool_count,
        "error_message": error_message,
    }


def update_hourly_metrics(user_id: str, execution_id: str | None = None, *, db=None) -> bool:
    """Recompute the hourly metric bucket for the current hour (or the hour of
    the given execution_id).  Idempotent — safe to call on every completion.

    When execution_id is omitted it refreshes the current hour for all
    workflows belonging to the user.
    """
    try:
        client = db or get_db()
        now = datetime.now(timezone.utc)
        bucket = now.replace(minute=0, second=0, microsecond=0).isoformat()

        rows = (
            client.table("workflow_execution_summary")
            .select("status,duration_ms,node_count")
            .eq("user_id", user_id)
            .gte("updated_at", bucket)
            .execute()
            .data
            or []
        )

        total = len(rows)
        successes = sum(1 for r in rows if r.get("status") == "completed")
        failures = sum(1 for r in rows if r.get("status") == "failed")
        durations = [r.get("duration_ms") or 0 for r in rows if r.get("duration_ms")]
        avg_dur = sum(durations) // len(durations) if durations else 0

        node_names: dict[str, dict] = {}
        events = (
            client.table("workflow_events")
            .select("event_name,duration_ms")
            .eq("user_id", user_id)
            .eq("event_type", "node_completed")
            .gte("created_at", bucket)
            .execute()
            .data
            or []
        )
        for ev in events:
            name = ev.get("event_name") or "unknown"
            dur = ev.get("duration_ms") or 0
            entry = node_names.setdefault(name, {"count": 0, "total_duration_ms": 0})
            entry["count"] += 1
            entry["total_duration_ms"] += dur

        client.table("workflow_hourly_metrics").upsert({
            "user_id": user_id,
            "hour_bucket": bucket,
            "executions": total,
            "success_count": successes,
            "failure_count": failures,
            "avg_duration_ms": avg_dur,
            "node_breakdown": node_names,
            "updated_at": now.isoformat(),
        }).execute()
        return True
    except Exception as exc:
        logger.warning("update_hourly_metrics failed: %s", exc)
        return False


def get_workflow_timeline(execution_id: str, *, db=None) -> list[dict]:
    """Return ordered list of events for a single execution."""
    try:
        client = db or get_db()
        rows = (
            client.table("workflow_events")
            .select("*")
            .eq("execution_id", execution_id)
            .order("created_at")
            .execute()
            .data
            or []
        )
        return [
            {
                "id": r.get("id"),
                "event_type": r.get("event_type"),
                "event_name": r.get("event_name"),
                "duration_ms": r.get("duration_ms"),
                "payload": r.get("payload"),
                "created_at": r.get("created_at"),
            }
            for r in rows
        ]
    except Exception as exc:
        logger.warning("get_workflow_timeline failed: %s", exc)
        return []
