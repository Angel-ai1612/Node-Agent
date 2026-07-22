"""Workflow analytics — execution-level metrics, timelines, and aggregations."""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.database import get_db
from app.routers.auth import CurrentUser, get_current_user
from app.services.workflow_projections import get_workflow_timeline, project_execution_summary

logger = logging.getLogger("routers.workflows")
router = APIRouter()


def _unavailable(exc: Exception) -> HTTPException:
    logger.error("Workflow query failed: %s", exc)
    return HTTPException(status_code=503, detail="Workflow analytics unavailable.")


@router.get("/runs")
async def list_runs(user: Annotated[CurrentUser, Depends(get_current_user)]):
    """List agent runs enriched with execution summary data."""
    try:
        db = get_db()
        runs = (
            db.table("agent_runs")
            .select("id,status,intent,summary,confidence,needs_human_review,error,created_at")
            .eq("user_id", user.id)
            .order("created_at", desc=True)
            .limit(50)
            .execute()
            .data
            or []
        )
        run_ids = [r["id"] for r in runs if r.get("id")]
        summaries = {}
        if run_ids:
            rows = (
                db.table("workflow_execution_summary")
                .select("execution_id,status,duration_ms,node_count,tool_count")
                .in_("execution_id", run_ids)
                .execute()
                .data
                or []
            )
            summaries = {r["execution_id"]: r for r in rows}

        result = []
        for run in runs:
            rid = run["id"]
            s = summaries.get(rid, {})
            result.append({
                "id": rid,
                "status": run.get("status"),
                "intent": run.get("intent"),
                "summary": run.get("summary"),
                "confidence": run.get("confidence"),
                "needs_human_review": run.get("needs_human_review"),
                "error": run.get("error"),
                "created_at": run.get("created_at"),
                "analytics": {
                    "duration_ms": s.get("duration_ms"),
                    "node_count": s.get("node_count"),
                    "tool_count": s.get("tool_count"),
                } if s else None,
            })
        return result
    except Exception as exc:
        raise _unavailable(exc) from exc


@router.get("/runs/{run_id}/timeline")
async def get_timeline(
    run_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """Return ordered event timeline for a single agent execution."""
    try:
        db = get_db()
        run = (
            db.table("agent_runs")
            .select("id,user_id")
            .eq("id", run_id)
            .eq("user_id", user.id)
            .single()
            .execute()
            .data
        )
        if not run:
            raise HTTPException(404, "Run not found")
        events = get_workflow_timeline(run_id, db=db)
        return {"execution_id": run_id, "events": events}
    except HTTPException:
        raise
    except Exception as exc:
        raise _unavailable(exc) from exc


@router.get("/metrics")
async def get_metrics(user: Annotated[CurrentUser, Depends(get_current_user)]):
    """Aggregate workflow metrics (success rate, avg duration, hourly trend)."""
    try:
        db = get_db()
        now = date.today()
        week_start = (now - timedelta(days=7)).isoformat()

        summaries = (
            db.table("workflow_execution_summary")
            .select("status,duration_ms")
            .eq("user_id", user.id)
            .gte("created_at", week_start)
            .execute()
            .data
            or []
        )

        total = len(summaries)
        completed = sum(1 for r in summaries if r.get("status") == "completed")
        failed = sum(1 for r in summaries if r.get("status") == "failed")
        durations = [r.get("duration_ms") or 0 for r in summaries if r.get("duration_ms")]
        avg_duration = sum(durations) // len(durations) if durations else 0

        hourly = (
            db.table("workflow_hourly_metrics")
            .select("hour_bucket,executions,success_count,failure_count,avg_duration_ms")
            .eq("user_id", user.id)
            .gte("hour_bucket", week_start)
            .order("hour_bucket")
            .execute()
            .data
            or []
        )

        return {
            "period_days": 7,
            "total_executions": total,
            "completed": completed,
            "failed": failed,
            "success_rate": round(completed / total, 3) if total else 0.0,
            "avg_duration_ms": avg_duration,
            "hourly_series": [
                {
                    "bucket": r.get("hour_bucket"),
                    "executions": r.get("executions"),
                    "success_count": r.get("success_count"),
                    "failure_count": r.get("failure_count"),
                    "avg_duration_ms": r.get("avg_duration_ms"),
                }
                for r in hourly
            ],
        }
    except Exception as exc:
        raise _unavailable(exc) from exc


@router.get("/metrics/nodes")
async def get_node_metrics(user: Annotated[CurrentUser, Depends(get_current_user)]):
    """Per-node performance breakdown (average duration, call count)."""
    try:
        db = get_db()
        week_start = (date.today() - timedelta(days=7)).isoformat()

        events = (
            db.table("workflow_events")
            .select("event_name,duration_ms")
            .eq("user_id", user.id)
            .eq("event_type", "node_completed")
            .gte("created_at", week_start)
            .execute()
            .data
            or []
        )

        nodes: dict[str, dict] = {}
        for ev in events:
            name = ev.get("event_name") or "unknown"
            dur = ev.get("duration_ms") or 0
            entry = nodes.setdefault(name, {"node": name, "calls": 0, "total_duration_ms": 0})
            entry["calls"] += 1
            entry["total_duration_ms"] += dur

        result = []
        for name, entry in nodes.items():
            result.append({
                "node": name,
                "calls": entry["calls"],
                "total_duration_ms": entry["total_duration_ms"],
                "avg_duration_ms": entry["total_duration_ms"] // entry["calls"] if entry["calls"] else 0,
            })
        result.sort(key=lambda x: x["avg_duration_ms"], reverse=True)
        return {"nodes": result}
    except Exception as exc:
        raise _unavailable(exc) from exc
