"""
Razorpay service.

Creates payment links for invoices.
The link is attached to the invoice record and included in WhatsApp messages.

Razorpay payment links require:
  - Key ID + Key Secret (basic auth)
  - Amount in paise (1 INR = 100 paise)
  - Customer name/email/phone
  - Description

Returns the short_url which can be shared directly via WhatsApp.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Optional

import httpx

from app.config import get_settings

logger = logging.getLogger("services.razorpay")
settings = get_settings()

RAZORPAY_API = "https://api.razorpay.com/v1"


@dataclass
class PaymentLinkRequest:
    invoice_number: str
    amount: float           # in INR (we convert to paise)
    client_name: str
    client_email: Optional[str] = None
    client_phone: Optional[str] = None
    due_date: Optional[date] = None
    description: Optional[str] = None


async def create_payment_link(req: PaymentLinkRequest) -> dict:
    """
    Create a Razorpay payment link.

    Returns:
        {
            "id": "plink_...",
            "short_url": "https://rzp.io/l/...",
            "status": "created"
        }
    """
    amount_paise = int(req.amount * 100)

    payload: dict = {
        "amount": amount_paise,
        "currency": "INR",
        "accept_partial": False,
        "description": req.description or f"Payment for {req.invoice_number}",
        "reference_id": req.invoice_number,
        "notify": {
            "sms": bool(req.client_phone),
            "email": bool(req.client_email),
        },
        "reminder_enable": True,
        "notes": {
            "invoice_number": req.invoice_number,
        },
    }

    # Attach customer info if available
    customer: dict = {"name": req.client_name}
    if req.client_email:
        customer["email"] = req.client_email
    if req.client_phone:
        customer["contact"] = req.client_phone
    payload["customer"] = customer

    # Expiry — set to due date if provided, else 30 days
    if req.due_date:
        import time, datetime
        expire_ts = int(datetime.datetime.combine(req.due_date, datetime.time.max).timestamp())
        payload["expire_by"] = expire_ts

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{RAZORPAY_API}/payment_links",
            auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
            json=payload,
        )
        response.raise_for_status()
        data = response.json()
        logger.info(f"[razorpay] created payment link id={data['id']} url={data['short_url']}")
        return {
            "id": data["id"],
            "short_url": data["short_url"],
            "status": data["status"],
        }


async def get_payment_link_status(link_id: str) -> str:
    """Poll a payment link's status — 'created' | 'paid' | 'cancelled' | 'expired'."""
    async with httpx.AsyncClient() as client:
        response = await client.get(
            f"{RAZORPAY_API}/payment_links/{link_id}",
            auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
        )
        response.raise_for_status()
        return response.json()["status"]
