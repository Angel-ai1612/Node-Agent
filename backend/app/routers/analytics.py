"""
Analytics router.

GET /analytics/summary    — MRR, total outstanding, active projects, top clients
GET /analytics/revenue    — monthly revenue breakdown (last 12 months)
GET /analytics/invoices   — invoice status breakdown
GET /analytics/clients    — client leaderboard by revenue

All queries are per-user and aggregated from the DB.
No external analytics service — pure SQL aggregations via Supabase.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from app.database import get_db
from app.routers.auth import CurrentUser, get_current_user

logger = logging.getLogger("routers.analytics")
router = APIRouter()


@router.get("/summary")
async def summary(user: Annotated[CurrentUser, Depends(get_current_user)]):
    """Top-level KPIs for the dashboard header."""
    db = get_db()
    uid = user.id

    # Total outstanding (sent + overdue invoices)
    outstanding_res = (
        db.table("invoices")
        .select("total")
        .eq("user_id", uid)
        .in_("status", ["sent", "overdue"])
        .execute()
    )
    outstanding = sum(float(r["total"] or 0) for r in (outstanding_res.data or []))

    # Total collected this month
    first_of_month = date.today().replace(day=1).isoformat()
    collected_res = (
        db.table("invoices")
        .select("total")
        .eq("user_id", uid)
        .eq("status", "paid")
        .gte("created_at", first_of_month)
        .execute()
    )
    collected_this_month = sum(float(r["total"] or 0) for r in (collected_res.data or []))

    # Active projects
    active_res = (
        db.table("projects")
        .select("id", count="exact")
        .eq("user_id", uid)
        .eq("status", "active")
        .execute()
    )
    active_projects = active_res.count or 0

    # Total clients
    clients_res = (
        db.table("clients")
        .select("id", count="exact")
        .eq("user_id", uid)
        .execute()
    )
    total_clients = clients_res.count or 0

    # Overdue count
    overdue_res = (
        db.table("invoices")
        .select("id", count="exact")
        .eq("user_id", uid)
        .eq("status", "overdue")
        .execute()
    )
    overdue_count = overdue_res.count or 0

    # Pending deliverables
    pending_del_res = (
        db.rpc("count_pending_deliverables", {"p_user_id": uid})
        .execute()
    )
    pending_deliverables = (pending_del_res.data or [{"count": 0}])[0].get("count", 0)

    return {
        "outstanding_inr": outstanding,
        "collected_this_month_inr": collected_this_month,
        "active_projects": active_projects,
        "total_clients": total_clients,
        "overdue_invoices": overdue_count,
        "pending_deliverables": pending_deliverables,
    }


@router.get("/revenue")
async def revenue(user: Annotated[CurrentUser, Depends(get_current_user)]):
    """Monthly revenue for the last 12 months (paid invoices only)."""
    db = get_db()
    uid = user.id

    twelve_months_ago = (date.today() - timedelta(days=365)).isoformat()
    res = (
        db.table("invoices")
        .select("total, created_at")
        .eq("user_id", uid)
        .eq("status", "paid")
        .gte("created_at", twelve_months_ago)
        .order("created_at")
        .execute()
    )

    # Aggregate by YYYY-MM
    monthly: dict[str, float] = {}
    for inv in (res.data or []):
        month = inv["created_at"][:7]  # "2024-01"
        monthly[month] = monthly.get(month, 0.0) + float(inv["total"] or 0)

    # Fill in zero months for continuity
    result = []
    today = date.today()
    for i in range(11, -1, -1):
        d = (today.replace(day=1) - timedelta(days=i * 30)).replace(day=1)
        key = d.strftime("%Y-%m")
        label = d.strftime("%b %Y")
        result.append({"month": key, "label": label, "revenue_inr": round(monthly.get(key, 0), 2)})

    return result


@router.get("/invoices")
async def invoice_breakdown(user: Annotated[CurrentUser, Depends(get_current_user)]):
    """Invoice count and value by status."""
    db = get_db()
    uid = user.id

    res = db.table("invoices").select("status, total").eq("user_id", uid).execute()
    breakdown: dict[str, dict] = {}

    for inv in (res.data or []):
        s = inv["status"]
        if s not in breakdown:
            breakdown[s] = {"status": s, "count": 0, "total_inr": 0.0}
        breakdown[s]["count"] += 1
        breakdown[s]["total_inr"] += float(inv["total"] or 0)

    return list(breakdown.values())


@router.get("/clients")
async def client_leaderboard(user: Annotated[CurrentUser, Depends(get_current_user)]):
    """Top 10 clients by total revenue (paid invoices)."""
    db = get_db()
    uid = user.id

    # Fetch paid invoices with client names
    res = (
        db.table("invoices")
        .select("total, clients(id, name, company)")
        .eq("user_id", uid)
        .eq("status", "paid")
        .execute()
    )

    client_revenue: dict[str, dict] = {}
    for inv in (res.data or []):
        client = inv.get("clients") or {}
        cid = client.get("id", "unknown")
        if cid not in client_revenue:
            client_revenue[cid] = {
                "client_id": cid,
                "name": client.get("name", "Unknown"),
                "company": client.get("company"),
                "total_revenue_inr": 0.0,
                "invoice_count": 0,
            }
        client_revenue[cid]["total_revenue_inr"] += float(inv["total"] or 0)
        client_revenue[cid]["invoice_count"] += 1

    ranked = sorted(client_revenue.values(), key=lambda x: x["total_revenue_inr"], reverse=True)
    return ranked[:10]
