"""Authenticated usage reporting routes."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.routers.auth import CurrentUser, get_current_user
from app.services.usage import get_usage_summary

router = APIRouter()


@router.get("/summary")
async def usage_summary(user: Annotated[CurrentUser, Depends(get_current_user)]):
    return get_usage_summary(user.id)
