"""
WhatsApp service.

Builds wa.me deep links — zero API cost, no Meta approval required.
The agent generates a message; the frontend renders a tappable link
that opens WhatsApp with the message pre-filled.
"""

from __future__ import annotations

import urllib.parse
from dataclasses import dataclass


@dataclass
class WhatsAppMessage:
    phone: str           # E.164 without + (e.g. 919876543210)
    message: str         # Pre-filled message text


def build_whatsapp_link(phone: str, message: str) -> str:
    """
    Build a wa.me deep link.

    Args:
        phone: Phone number in E.164 format without + (e.g. 919876543210)
        message: Message text to pre-fill in WhatsApp compose box.

    Returns:
        Full wa.me URL ready to render as a button/link.

    Example:
        >>> build_whatsapp_link("919876543210", "Hi Rohan, please find invoice...")
        "https://wa.me/919876543210?text=Hi%20Rohan%2C%20please%20find%20invoice..."
    """
    # Strip any + or spaces just in case
    phone = phone.replace("+", "").replace(" ", "").replace("-", "")
    encoded = urllib.parse.quote(message, safe="")
    return f"https://wa.me/{phone}?text={encoded}"


def build_invoice_followup_message(
    client_name: str,
    invoice_number: str,
    amount: float,
    due_date: str | None = None,
    razorpay_link: str | None = None,
) -> str:
    """
    Generate a professional follow-up message for invoice delivery.
    Keeps it short — WhatsApp messages should be conversational.
    """
    lines = [
        f"Hi {client_name.split()[0]},",  # first name only
        "",
        f"Please find the invoice {invoice_number} for ₹{amount:,.0f} attached.",
    ]
    if due_date:
        lines.append(f"Payment due: {due_date}.")
    if razorpay_link:
        lines.append(f"Pay online: {razorpay_link}")
    lines.extend(["", "Let me know if you have any questions. Thank you!"])
    return "\n".join(lines)


def build_project_kickoff_message(
    client_name: str,
    project_title: str,
    deliverables: list[str],
    start_date: str | None = None,
) -> str:
    """
    Generate a project kickoff confirmation message.
    """
    lines = [
        f"Hi {client_name.split()[0]},",
        "",
        f"Excited to get started on {project_title}!",
    ]
    if deliverables:
        lines.append("")
        lines.append("Here's what we'll deliver:")
        for d in deliverables[:5]:  # cap at 5 to keep message readable
            lines.append(f"• {d}")
    if start_date:
        lines.append("")
        lines.append(f"Kicking off: {start_date}")
    lines.extend(["", "Will keep you posted. Looking forward to working with you!"])
    return "\n".join(lines)
