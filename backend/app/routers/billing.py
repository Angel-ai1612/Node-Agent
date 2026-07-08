"""
Billing router.

GET  /billing/plans              — list available plans + pricing
POST /billing/subscribe          — create Razorpay subscription
POST /billing/webhook            — Razorpay webhook (payment success/failure)
GET  /billing/status             — current user's plan + usage
POST /billing/cancel             — cancel subscription
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel

from app.config import get_settings
from app.database import get_db
from app.routers.auth import CurrentUser, get_current_user

logger = logging.getLogger("routers.billing")
router = APIRouter()
settings = get_settings()

RAZORPAY_API = "https://api.razorpay.com/v1"

# ── Plan definitions ──────────────────────────────────────────────────────────

PLANS = {
    "starter": {
        "name": "Starter",
        "price_inr": 499,
        "billing": "monthly",
        "limits": {
            "uploads_per_day": 5,
            "agent_runs_per_day": 10,
            "chat_per_day": 50,
            "gmail_polling": False,
        },
        "features": [
            "5 document uploads / day",
            "10 agent runs / day",
            "Invoice PDF generation",
            "WhatsApp follow-up links",
            "Basic RAG chat (50 queries/day)",
        ],
        "razorpay_plan_id": settings.razorpay_starter_plan_id,
    },
    "growth": {
        "name": "Growth",
        "price_inr": 1299,
        "billing": "monthly",
        "limits": {
            "uploads_per_day": 25,
            "agent_runs_per_day": 50,
            "chat_per_day": 200,
            "gmail_polling": True,
        },
        "features": [
            "25 document uploads / day",
            "50 agent runs / day",
            "Gmail auto-polling",
            "Google Calendar sync",
            "Razorpay payment links",
            "Advanced RAG chat (200 queries/day)",
        ],
        "razorpay_plan_id": settings.razorpay_growth_plan_id,
    },
    "agency": {
        "name": "Agency",
        "price_inr": 2999,
        "billing": "monthly",
        "limits": {
            "uploads_per_day": 100,
            "agent_runs_per_day": 200,
            "chat_per_day": 10000,
            "gmail_polling": True,
        },
        "features": [
            "100 document uploads / day",
            "200 agent runs / day",
            "Everything in Growth",
            "Priority support",
            "Custom invoice templates (coming soon)",
            "Team members (coming soon)",
        ],
        "razorpay_plan_id": settings.razorpay_agency_plan_id,
    },
}


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/plans")
async def list_plans():
    """Return all plan definitions with pricing — public endpoint."""
    return {
        key: {k: v for k, v in plan.items() if k != "razorpay_plan_id"}
        for key, plan in PLANS.items()
    }


@router.get("/status")
async def billing_status(user: Annotated[CurrentUser, Depends(get_current_user)]):
    """Return current plan, subscription status, and daily usage."""
    db = get_db()
    user_row = db.table("users").select("plan, subscription_id, subscription_status").eq("id", user.id).single().execute().data or {}

    plan_key = user_row.get("plan", "starter")
    plan = PLANS.get(plan_key, PLANS["starter"])

    # Get today's usage from Supabase
    usage = await _get_usage(user.id)

    return {
        "plan": plan_key,
        "plan_name": plan["name"],
        "price_inr": plan["price_inr"],
        "subscription_id": user_row.get("subscription_id"),
        "subscription_status": user_row.get("subscription_status", "inactive"),
        "limits": plan["limits"],
        "usage_today": usage,
    }


class SubscribeRequest(BaseModel):
    plan: str   # "starter" | "growth" | "agency"


@router.post("/subscribe")
async def subscribe(
    body: SubscribeRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """
    Create a Razorpay subscription and return the checkout payload.
    Frontend uses this to open Razorpay checkout JS.
    """
    if body.plan not in PLANS:
        raise HTTPException(status_code=400, detail=f"Unknown plan: {body.plan}")

    plan_data = PLANS[body.plan]
    razorpay_plan_id = plan_data.get("razorpay_plan_id", "")

    if body.plan == "starter":
        db = get_db()
        db.table("users").update({
            "plan": "starter",
            "subscription_id": None,
            "subscription_status": "inactive",
        }).eq("id", user.id).execute()
        return {
            "subscription_id": "",
            "razorpay_key": settings.razorpay_key_id,
            "plan": body.plan,
            "amount": 0,
        }

    if not razorpay_plan_id:
        raise HTTPException(status_code=503, detail=f"Billing is not configured for the {plan_data['name']} plan. Set the matching Razorpay plan ID.")

    auth = (settings.razorpay_key_id, settings.razorpay_key_secret)

    async with httpx.AsyncClient(timeout=httpx.Timeout(settings.request_timeout)) as client:
        resp = await client.post(
            f"{RAZORPAY_API}/subscriptions",
            auth=auth,
            json={
                "plan_id": razorpay_plan_id,
                "customer_notify": 1,
                "quantity": 1,
                "total_count": 12,   # 12-month cycle, renewable
                "notes": {"user_id": user.id, "plan": body.plan},
            },
        )
        resp.raise_for_status()
        sub = resp.json()

    # Save subscription ID for webhook matching
    db = get_db()
    db.table("users").update({
        "subscription_id": sub["id"],
        "subscription_status": "pending",
    }).eq("id", user.id).execute()

    return {
        "subscription_id": sub["id"],
        "razorpay_key": settings.razorpay_key_id,
        "plan": body.plan,
        "amount": plan_data["price_inr"] * 100,  # paise for Razorpay JS
    }


@router.post("/webhook")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(None),
):
    """
    Razorpay webhook — handles subscription lifecycle events.
    Signature verified using HMAC-SHA256.
    """
    body = await request.body()

    # Verify webhook signature
    if not _verify_webhook_signature(body, x_razorpay_signature):
        raise HTTPException(status_code=400, detail="Invalid webhook signature")

    import json
    event = json.loads(body)
    event_type = event.get("event", "")
    logger.info(f"[billing_webhook] event={event_type}")

    db = get_db()

    if event_type == "subscription.activated":
        sub = event["payload"]["subscription"]["entity"]
        _update_subscription(db, sub["id"], "active", sub.get("notes", {}).get("plan", "starter"))

    elif event_type == "subscription.charged":
        sub = event["payload"]["subscription"]["entity"]
        _update_subscription(db, sub["id"], "active", None)

    elif event_type in ("subscription.cancelled", "subscription.expired"):
        sub = event["payload"]["subscription"]["entity"]
        _downgrade_to_starter(db, sub["id"])

    elif event_type == "subscription.pending":
        sub = event["payload"]["subscription"]["entity"]
        _update_subscription(db, sub["id"], "pending", None)

    return {"received": True}


@router.post("/cancel")
async def cancel_subscription(user: Annotated[CurrentUser, Depends(get_current_user)]):
    """Cancel at end of current billing cycle."""
    db = get_db()
    user_row = db.table("users").select("subscription_id").eq("id", user.id).single().execute().data or {}
    sub_id = user_row.get("subscription_id")

    if not sub_id:
        raise HTTPException(status_code=400, detail="No active subscription")

    async with httpx.AsyncClient(timeout=httpx.Timeout(settings.request_timeout)) as client:
        resp = await client.post(
            f"{RAZORPAY_API}/subscriptions/{sub_id}/cancel",
            auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
            json={"cancel_at_cycle_end": 1},
        )
        resp.raise_for_status()

    db.table("users").update({"subscription_status": "cancelling"}).eq("id", user.id).execute()
    return {"status": "cancelling", "message": "Subscription will end at the current billing cycle."}


# ── Helpers ───────────────────────────────────────────────────────────────────

def _verify_webhook_signature(body: bytes, signature: str | None) -> bool:
    if not signature or not settings.razorpay_key_secret:
        return False
    expected = hmac.new(
        settings.razorpay_key_secret.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def _update_subscription(db, sub_id: str, status: str, plan: str | None):
    update = {"subscription_status": status}
    if plan:
        update["plan"] = plan
    db.table("users").update(update).eq("subscription_id", sub_id).execute()
    # Invalidate plan cache (no-op in MVP)
    _invalidate_plan_cache(sub_id)


def _downgrade_to_starter(db, sub_id: str):
    db.table("users").update({
        "plan": "starter",
        "subscription_status": "inactive",
    }).eq("subscription_id", sub_id).execute()


def _invalidate_plan_cache(sub_id: str):
    # No-op in MVP — plan is read fresh from Supabase on each request.
    pass


async def _get_usage(user_id: str) -> dict:
    """
    Today's usage counts — MVP version.
    Counts agent_runs and documents created today directly from Supabase.
    """
    try:
        from datetime import date
        db = get_db()
        today = date.today().isoformat()

        uploads = db.table("documents").select("id", count="exact") \
            .eq("user_id", user_id).gte("created_at", today).execute()
        runs = db.table("agent_runs").select("id", count="exact") \
            .eq("user_id", user_id).gte("created_at", today).execute()

        return {
            "upload": uploads.count or 0,
            "agent_run": runs.count or 0,
            "chat": 0,
        }
    except Exception:
        return {"upload": 0, "agent_run": 0, "chat": 0}
