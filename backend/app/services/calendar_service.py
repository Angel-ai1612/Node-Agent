"""
Google Calendar service.

Handles OAuth2 token exchange and creates calendar events from project deadlines.

Flow:
1. User connects Google account via OAuth2 (one-time)
2. Refresh token stored in Supabase (users table or a separate oauth_tokens table)
3. On each calendar action, we get a fresh access token using the refresh token
4. Create event via Google Calendar API
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

import httpx

from app.config import get_settings

logger = logging.getLogger("services.calendar")
settings = get_settings()

GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_CALENDAR_API = "https://www.googleapis.com/calendar/v3"


@dataclass
class CalendarEvent:
    title: str
    description: str
    date: date                    # The deadline date
    reminder_days_before: int = 1 # Default: remind 1 day before


async def get_auth_url(user_id: str) -> str:
    """
    Generate the Google OAuth2 authorisation URL.
    Redirect user here to connect their Google account.
    """
    from urllib.parse import urlencode
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "https://www.googleapis.com/auth/calendar.events",
        "access_type": "offline",
        "prompt": "consent",
        "state": user_id,  # passed back in callback so we know who to save for
    }
    return f"https://accounts.google.com/o/oauth2/auth?{urlencode(params)}"


async def exchange_code_for_tokens(code: str) -> dict:
    """Exchange OAuth2 code for access + refresh tokens."""
    async with httpx.AsyncClient() as client:
        response = await client.post(GOOGLE_TOKEN_URL, data={
            "code": code,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": settings.google_redirect_uri,
            "grant_type": "authorization_code",
        })
        response.raise_for_status()
        return response.json()


async def refresh_access_token(refresh_token: str) -> str:
    """Use a stored refresh token to get a fresh access token."""
    async with httpx.AsyncClient() as client:
        response = await client.post(GOOGLE_TOKEN_URL, data={
            "refresh_token": refresh_token,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "grant_type": "refresh_token",
        })
        response.raise_for_status()
        return response.json()["access_token"]


async def create_calendar_event(
    refresh_token: str,
    event: CalendarEvent,
) -> str:
    """
    Create a Google Calendar event and return its event ID.

    Args:
        refresh_token: Stored refresh token for the user.
        event: CalendarEvent dataclass with title, date, description.

    Returns:
        Google Calendar event ID (for future reference/deletion).
    """
    access_token = await refresh_access_token(refresh_token)

    # All-day event on the deadline date, with a reminder the day before
    event_body = {
        "summary": event.title,
        "description": event.description,
        "start": {"date": event.date.isoformat()},
        "end":   {"date": (event.date + timedelta(days=1)).isoformat()},
        "reminders": {
            "useDefault": False,
            "overrides": [
                {"method": "popup",  "minutes": event.reminder_days_before * 24 * 60},
                {"method": "email",  "minutes": event.reminder_days_before * 24 * 60},
            ],
        },
        "colorId": "5",  # banana yellow — stands out for deadlines
    }

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{GOOGLE_CALENDAR_API}/calendars/primary/events",
            headers={"Authorization": f"Bearer {access_token}"},
            json=event_body,
        )
        response.raise_for_status()
        event_id = response.json()["id"]
        logger.info(f"[calendar] created event id={event_id} title='{event.title}'")
        return event_id


async def delete_calendar_event(refresh_token: str, event_id: str) -> None:
    """Delete a calendar event (e.g. when a deliverable is cancelled)."""
    access_token = await refresh_access_token(refresh_token)
    async with httpx.AsyncClient() as client:
        response = await client.delete(
            f"{GOOGLE_CALENDAR_API}/calendars/primary/events/{event_id}",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        if response.status_code not in (200, 204, 404):
            response.raise_for_status()
        logger.info(f"[calendar] deleted event id={event_id}")
