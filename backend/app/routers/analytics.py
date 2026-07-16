"""User-scoped analytics computed from existing Supabase tables only."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.database import get_db
from app.routers.auth import CurrentUser, get_current_user
from app.services.usage import empty_usage_summary, get_usage_summary

logger = logging.getLogger("routers.analytics")
router = APIRouter()


def _unavailable(exc: Exception) -> HTTPException:
    logger.error("Analytics query failed: %s", exc)
    return HTTPException(status_code=503, detail="Analytics unavailable: Supabase query failed. Confirm db/schema.sql has been applied and try again.")


@router.get("/summary")
async def summary(user: Annotated[CurrentUser, Depends(get_current_user)]):
    """Return real zero-safe counts and totals; never depends on a custom RPC."""
    try:
        db = get_db()
        uid = user.id
        first_of_month = date.today().replace(day=1).isoformat()
        projects = db.table("projects").select("id, status", count="exact").eq("user_id", uid).execute()
        project_ids = [row["id"] for row in (projects.data or [])]
        deliverable_rows: list[dict] = []
        if project_ids:
            deliverable_rows = (
                db.table("deliverables")
                .select("id,status", count="exact")
                .in_("project_id", project_ids)
                .execute()
                .data
                or []
            )
        pending_deliverables = sum(
            1 for row in deliverable_rows if row.get("status") == "pending"
        )

        documents = db.table("documents").select("status").eq("user_id", uid).execute().data or []
        clients = db.table("clients").select("id", count="exact").eq("user_id", uid).execute()
        invoices = db.table("invoices").select("id,status,total,created_at", count="exact").eq("user_id", uid).execute()
        invoice_rows = invoices.data or []
        rows_by_status = {
            status: [row for row in invoice_rows if row.get("status") == status]
            for status in ("draft", "sent", "paid", "overdue", "cancelled")
        }
        paid_rows = rows_by_status["paid"]
        outstanding = sum(
            float(row.get("total") or 0)
            for row in invoice_rows
            if row.get("status") in {"sent", "overdue"}
        )
        pending_total = sum(
            float(row.get("total") or 0)
            for row in invoice_rows
            if row.get("status") in {"draft", "sent", "overdue"}
        )
        collected = sum(
            float(row.get("total") or 0)
            for row in paid_rows
            if str(row.get("created_at") or "") >= first_of_month
        )
        revenue_total = sum(float(row.get("total") or 0) for row in paid_rows)
        try:
            usage = get_usage_summary(uid, db=db)["today"]
        except HTTPException as exc:
            logger.warning("Analytics usage counters unavailable: %s", exc.detail)
            usage = empty_usage_summary()["today"]

        usage_rows = (
            db.table("usage_events")
            .select("id,event_type,metadata,created_at")
            .eq("user_id", uid)
            .order("created_at", desc=True)
            .limit(10)
            .execute()
            .data
            or []
        )
        run_rows = (
            db.table("agent_runs")
            .select("id,status,summary,created_at")
            .eq("user_id", uid)
            .order("created_at", desc=True)
            .limit(10)
            .execute()
            .data
            or []
        )
        recent_activity = [
            {
                "id": row.get("id"),
                "type": row.get("event_type"),
                "status": "recorded",
                "summary": None,
                "created_at": row.get("created_at"),
                "metadata": row.get("metadata") or {},
            }
            for row in usage_rows
        ] + [
            {
                "id": row.get("id"),
                "type": "agent_run",
                "status": row.get("status"),
                "summary": row.get("summary"),
                "created_at": row.get("created_at"),
                "metadata": {},
            }
            for row in run_rows
        ]
        recent_activity.sort(key=lambda row: str(row.get("created_at") or ""), reverse=True)

        return {
            "outstanding_inr": outstanding,
            "collected_this_month_inr": collected,
            "active_projects": sum(1 for row in (projects.data or []) if row.get("status", "active") == "active"),
            "total_clients": clients.count or 0,
            "overdue_invoices": sum(1 for row in invoice_rows if row.get("status") == "overdue"),
            "pending_deliverables": pending_deliverables,
            "total_documents": len(documents),
            "indexed_documents": sum(1 for row in documents if row.get("status") == "indexed"),
            "failed_documents": sum(1 for row in documents if row.get("status") == "failed"),
            "total_projects": projects.count or 0,
            "total_deliverables": len(deliverable_rows),
            "total_invoices": invoices.count or 0,
            "draft_invoices": len(rows_by_status["draft"]),
            "sent_invoices": len(rows_by_status["sent"]),
            "paid_invoices": len(paid_rows),
            "revenue_total": revenue_total,
            "pending_total": pending_total,
            "ask_queries_today": usage["asks"],
            "uploads_today": usage["uploads"],
            "agent_runs_today": usage["agent_runs"],
            "recent_activity": recent_activity[:10],
        }
    except Exception as exc:
        raise _unavailable(exc) from exc


@router.get("/revenue")
async def revenue(user: Annotated[CurrentUser, Depends(get_current_user)]):
    try:
        cutoff = (date.today() - timedelta(days=365)).isoformat()
        rows = get_db().table("invoices").select("total, created_at").eq("user_id", user.id).eq("status", "paid").gte("created_at", cutoff).order("created_at").execute().data or []
        monthly: dict[str, float] = {}
        for row in rows:
            created_at = row.get("created_at") or ""
            if len(created_at) >= 7:
                monthly[created_at[:7]] = monthly.get(created_at[:7], 0.0) + float(row.get("total") or 0)
        return _month_series(monthly)
    except Exception as exc:
        raise _unavailable(exc) from exc


@router.get("/invoices")
async def invoice_breakdown(user: Annotated[CurrentUser, Depends(get_current_user)]):
    try:
        rows = get_db().table("invoices").select("status, total").eq("user_id", user.id).execute().data or []
        result: dict[str, dict] = {}
        for row in rows:
            status = row.get("status") or "draft"
            entry = result.setdefault(status, {"status": status, "count": 0, "total_inr": 0.0})
            entry["count"] += 1
            entry["total_inr"] += float(row.get("total") or 0)
        return list(result.values())
    except Exception as exc:
        raise _unavailable(exc) from exc


@router.get("/clients")
async def client_leaderboard(user: Annotated[CurrentUser, Depends(get_current_user)]):
    try:
        rows = get_db().table("invoices").select("total, clients(id, name, company)").eq("user_id", user.id).eq("status", "paid").execute().data or []
        grouped: dict[str, dict] = {}
        for row in rows:
            client = row.get("clients") or {}
            client_id = client.get("id")
            if not client_id:
                continue
            entry = grouped.setdefault(client_id, {"client_id": client_id, "name": client.get("name", "Unknown"), "company": client.get("company"), "total_revenue_inr": 0.0, "invoice_count": 0})
            entry["total_revenue_inr"] += float(row.get("total") or 0)
            entry["invoice_count"] += 1
        return sorted(grouped.values(), key=lambda item: item["total_revenue_inr"], reverse=True)[:10]
    except Exception as exc:
        raise _unavailable(exc) from exc


def _month_series(monthly: dict[str, float]) -> list[dict]:
    today = date.today()
    result = []
    for offset in range(11, -1, -1):
        month_number = today.month - offset
        year = today.year + (month_number - 1) // 12
        month = date(year, (month_number - 1) % 12 + 1, 1)
        key = month.strftime("%Y-%m")
        result.append({"month": key, "label": month.strftime("%b %Y"), "revenue_inr": round(monthly.get(key, 0), 2)})
    return result
