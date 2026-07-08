"""
Auth router + JWT dependency.

All protected routes depend on get_current_user().
Supabase issues JWTs signed with the project's JWT secret.
We verify the token and extract the user_id (sub claim).
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import httpx
from jose import JWTError, jwt
from pydantic import BaseModel

from app.config import get_settings, is_configured
from app.database import get_db

logger = logging.getLogger("auth")
router = APIRouter()
bearer = HTTPBearer()


class CurrentUser(BaseModel):
    id: str
    email: str


class ProfileUpdate(BaseModel):
    business_name: str
    gstin: str = ""
    phone: str = ""
    city: str = ""
    state: str = ""


def decode_supabase_token(token: str) -> CurrentUser:
    settings = get_settings()
    if not is_configured(settings.supabase_jwt_secret):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase JWT verification is not configured. Set SUPABASE_JWT_SECRET from Supabase Project Settings > API > JWT secret.",
        )

    try:
        payload = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            options={"verify_aud": False},
        )
        user_id: str = payload.get("sub")
        email: str = payload.get("email", "")
        if not user_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
        return CurrentUser(id=user_id, email=email)
    except JWTError as e:
        logger.warning("JWT verification failed: %s", e)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )


async def verify_supabase_token(token: str) -> CurrentUser:
    """Validate a Supabase access token locally, then via Supabase Auth if needed."""
    try:
        return decode_supabase_token(token)
    except HTTPException as local_exc:
        settings = get_settings()
        if not is_configured(settings.supabase_url) or not is_configured(settings.supabase_anon_key):
            raise local_exc

        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(settings.request_timeout)) as client:
                response = await client.get(
                    f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "apikey": settings.supabase_anon_key,
                    },
                )
        except httpx.HTTPError as exc:
            logger.error("Supabase token validation request failed: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase Auth is unreachable while validating the session. Check network access and SUPABASE_URL.",
            ) from exc

        if response.status_code == 401:
            raise local_exc
        if response.status_code >= 400:
            logger.warning("Supabase token validation returned %s", response.status_code)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase Auth could not validate the session. Check Supabase project configuration.",
            )

        data = response.json()
        user_id = data.get("id")
        email = data.get("email", "")
        if not user_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
        return CurrentUser(id=user_id, email=email)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> CurrentUser:
    """
    FastAPI dependency. Verifies the Supabase JWT and returns the user.
    Usage: user: CurrentUser = Depends(get_current_user)
    """
    return await verify_supabase_token(credentials.credentials)


def ensure_user_profile(user: CurrentUser, db=None) -> None:
    """Create the app profile row for a valid Supabase user if it is missing."""
    if db is None:
        db = get_db()
    try:
        db.table("users").upsert({
            "id": user.id,
            "email": user.email or f"{user.id}@unknown.local",
        }).execute()
    except httpx.HTTPError as exc:
        logger.error("Supabase profile upsert failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase is unreachable while creating the user profile. Check network access and SUPABASE_URL.",
        ) from exc
    except Exception as exc:
        logger.error("Supabase profile upsert failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not create or update the user profile in Supabase. Confirm db/schema.sql has been run.",
        ) from exc


@router.get("/me")
async def me(user: Annotated[CurrentUser, Depends(get_current_user)]):
    """Return the current authenticated user."""
    ensure_user_profile(user)
    return {"id": user.id, "email": user.email}


@router.put("/profile")
async def update_profile(
    body: ProfileUpdate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """Update the app profile row with the service-key backend client."""
    db = get_db()
    try:
        db.table("users").upsert({
            "id": user.id,
            "email": user.email or f"{user.id}@unknown.local",
            "business_name": body.business_name,
            "gstin": body.gstin,
            "phone": body.phone,
            "city": body.city,
            "state": body.state,
        }).execute()
    except httpx.HTTPError as exc:
        logger.error("Supabase profile update failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase is unreachable while updating your profile.",
        ) from exc
    except Exception as exc:
        logger.error("Supabase profile update failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not update your profile. Confirm db/schema.sql has been run.",
        ) from exc
    return {"id": user.id, "email": user.email, **body.model_dump()}


# ── Google OAuth ──────────────────────────────────────────────────────────────

@router.get("/google/connect")
async def google_connect(user: Annotated[CurrentUser, Depends(get_current_user)]):
    """Return the Google OAuth URL for the user to visit."""
    from app.services.calendar_service import get_auth_url
    url = await get_auth_url(user.id)
    return {"auth_url": url}


@router.get("/google/callback")
async def google_callback(code: str, state: str):
    """
    Google OAuth callback.
    `state` contains the user_id passed when generating the auth URL.
    Stores refresh token in the users table.
    """
    from app.services.calendar_service import exchange_code_for_tokens
    from app.config import get_settings

    settings = get_settings()
    tokens = await exchange_code_for_tokens(code)
    refresh_token = tokens.get("refresh_token")

    if not refresh_token:
        raise HTTPException(status_code=400, detail="No refresh token returned — ensure prompt=consent was set")

    db = get_db()
    db.table("users").update({
        "google_refresh_token": refresh_token,
    }).eq("id", state).execute()

    # Redirect back to settings page
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=f"{settings.frontend_url}/settings?google=connected")
