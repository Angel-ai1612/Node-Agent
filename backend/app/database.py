"""
Supabase client singleton.
Use get_db() as a FastAPI dependency anywhere you need DB access.
"""

from __future__ import annotations

from functools import lru_cache
from fastapi import HTTPException
from supabase import create_client, Client
from app.config import get_settings, is_configured


@lru_cache
def get_db() -> Client:
    settings = get_settings()
    missing = [
        name for name, value in {
            "SUPABASE_URL": settings.supabase_url,
            "SUPABASE_SERVICE_KEY": settings.supabase_service_key,
        }.items() if not is_configured(value)
    ]
    if missing:
        raise HTTPException(
            status_code=503,
            detail=f"Supabase is not configured. Missing env vars: {', '.join(missing)}",
        )
    return create_client(settings.supabase_url, settings.supabase_service_key)
