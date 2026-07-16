"""Build safe WhatsApp deep links; this module never sends messages."""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass


@dataclass
class WhatsAppMessage:
    phone: str
    message: str


def normalize_indian_phone(phone: str | None) -> str | None:
    """Return a conservative Indian E.164 number without ``+``, or None."""
    digits = re.sub(r"\D", "", phone or "")
    if digits.startswith("00"):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10 and digits[0] in "6789":
        return f"91{digits}"
    if len(digits) == 12 and digits.startswith("91") and digits[2] in "6789":
        return digits
    return None


def build_whatsapp_link(phone: str, message: str) -> str:
    encoded = urllib.parse.quote(message, safe="")
    return f"https://wa.me/{phone}?text={encoded}"


def build_invoice_followup_message(
    client_name: str,
    invoice_number: str,
    amount: float,
    project_title: str | None = None,
    due_date: str | None = None,
) -> str:
    first_name = (client_name or "there").split()[0]
    description = f" for {project_title}" if project_title else ""
    lines = [
        f"Hi {first_name},",
        "",
        f"I've prepared invoice {invoice_number}{description}. The amount due is INR {amount:,.2f}.",
    ]
    if due_date:
        lines.append(f"Payment due: {due_date}.")
    lines.extend([
        "",
        "Please review it when convenient. Let me know if you have any questions. Thank you!",
    ])
    return "\n".join(lines)


def build_project_kickoff_message(
    client_name: str,
    project_title: str,
    deliverables: list[str],
    start_date: str | None = None,
) -> str:
    first_name = (client_name or "there").split()[0]
    lines = [f"Hi {first_name},", "", f"Excited to get started on {project_title}!"]
    if deliverables:
        lines.extend(["", "Here's what we'll deliver:"])
        lines.extend(f"- {item}" for item in deliverables[:5])
    if start_date:
        lines.extend(["", f"Kicking off: {start_date}"])
    lines.extend(["", "Will keep you posted. Looking forward to working with you!"])
    return "\n".join(lines)
