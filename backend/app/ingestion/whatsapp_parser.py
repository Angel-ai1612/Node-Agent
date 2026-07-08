"""
WhatsApp .txt export parser.

Handles the two main export formats WhatsApp produces:
  - Android: "DD/MM/YYYY, HH:MM - Sender: Message"
  - iOS:     "DD/MM/YYYY, HH:MM:SS: Sender: Message"

Returns a list of structured message dicts and a plain-text transcript
suitable for chunking.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from datetime import datetime


# Matches both Android and iOS timestamp formats
_TIMESTAMP_PATTERNS = [
    # Android: 25/12/2023, 14:30 - Sender: message
    re.compile(r"^(\d{1,2}/\d{1,2}/\d{2,4}),\s(\d{1,2}:\d{2})\s-\s(.+?):\s(.+)$"),
    # iOS: 25/12/2023, 14:30:00: Sender: message
    re.compile(r"^(\d{1,2}/\d{1,2}/\d{2,4}),\s(\d{1,2}:\d{2}:\d{2}):\s(.+?):\s(.+)$"),
    # 24h without seconds: [25/12/2023, 14:30] Sender: message (some exports)
    re.compile(r"^\[(\d{1,2}/\d{1,2}/\d{2,4}),\s(\d{1,2}:\d{2}:\d{2})\]\s(.+?):\s(.+)$"),
]

_TIMESTAMP_PREFIX = re.compile(r"^\[?\d{1,2}/\d{1,2}/\d{2,4},\s\d{1,2}:\d{2}")

_SYSTEM_MESSAGE_PATTERNS = [
    "Messages and calls are end-to-end encrypted",
    "added you",
    "removed you",
    "changed the group",
    "left",
    "joined using this group's invite link",
    "<Media omitted>",
    "This message was deleted",
    "missed voice call",
    "missed video call",
]


@dataclass
class WhatsAppMessage:
    timestamp: str       # ISO format
    sender: str
    text: str
    is_system: bool = False


def parse_whatsapp_export(raw: str) -> dict:
    """
    Parse a raw WhatsApp export string.

    Returns:
        {
            "messages": [{"timestamp": ..., "sender": ..., "text": ..., "is_system": ...}],
            "participants": [...],
            "transcript": "plain text suitable for chunking",
            "message_count": int,
            "date_range": {"start": ..., "end": ...},
        }
    """
    lines = raw.splitlines()
    messages: list[WhatsAppMessage] = []
    current: WhatsAppMessage | None = None

    for line in lines:
        matched = False
        for pattern in _TIMESTAMP_PATTERNS:
            m = pattern.match(line)
            if m:
                # Save previous message
                if current:
                    messages.append(current)
                date_str, time_str, sender, text = m.group(1), m.group(2), m.group(3), m.group(4)
                try:
                    ts = _parse_timestamp(date_str, time_str)
                except ValueError:
                    ts = f"{date_str} {time_str}"
                is_system = any(p in text for p in _SYSTEM_MESSAGE_PATTERNS)
                current = WhatsAppMessage(timestamp=ts, sender=sender.strip(), text=text.strip(), is_system=is_system)
                matched = True
                break

        if not matched and _TIMESTAMP_PREFIX.match(line):
            if current:
                messages.append(current)
                current = None
            continue

        if not matched and current:
            # Continuation of previous message (line wrap)
            current.text += "\n" + line

    if current:
        messages.append(current)

    # Filter out system messages for the transcript
    real_messages = [m for m in messages if not m.is_system]
    participants = sorted(set(m.sender for m in real_messages))

    transcript_lines = [
        f"[{m.timestamp}] {m.sender}: {m.text}"
        for m in real_messages
    ]
    transcript = "\n".join(transcript_lines)

    date_range = {}
    if real_messages:
        date_range = {
            "start": real_messages[0].timestamp,
            "end": real_messages[-1].timestamp,
        }

    return {
        "messages": [asdict(m) for m in messages],
        "participants": participants,
        "transcript": transcript,
        "message_count": len(real_messages),
        "date_range": date_range,
    }


def _parse_timestamp(date_str: str, time_str: str) -> str:
    """Convert DD/MM/YYYY + HH:MM[:SS] to ISO datetime string."""
    # Normalise 2-digit years
    parts = date_str.split("/")
    if len(parts[2]) == 2:
        parts[2] = "20" + parts[2]
    date_str = "/".join(parts)

    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            dt = datetime.strptime(f"{date_str} {time_str}", fmt)
            return dt.isoformat()
        except ValueError:
            continue
    raise ValueError(f"Cannot parse: {date_str} {time_str}")
