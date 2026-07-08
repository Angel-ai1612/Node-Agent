"""
Clients router.

GET  /clients/        — list all clients
GET  /clients/{id}    — get client + projects + invoice history
PATCH /clients/{id}   — update client info
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.database import get_db
from app.routers.auth import CurrentUser, get_current_user

router = APIRouter()


class ClientUpdate(BaseModel):
    name: str | None = None
    company: str | None = None
    phone: str | None = None
    email: str | None = None
    notes: str | None = None


@router.get("/")
async def list_clients(user: Annotated[CurrentUser, Depends(get_current_user)]):
    db = get_db()
    result = (
        db.table("clients")
        .select("id, name, company, phone, email, created_at")
        .eq("user_id", user.id)
        .order("created_at", desc=True)
        .execute()
    )
    return result.data


@router.get("/{client_id}")
async def get_client(
    client_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    db = get_db()
    result = (
        db.table("clients")
        .select("*, projects(id, title, status, budget, created_at)")
        .eq("id", client_id)
        .eq("user_id", user.id)
        .single()
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=404, detail="Client not found")
    return result.data


@router.patch("/{client_id}")
async def update_client(
    client_id: str,
    body: ClientUpdate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    db = get_db()
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    result = (
        db.table("clients")
        .update(updates)
        .eq("id", client_id)
        .eq("user_id", user.id)
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=404, detail="Client not found")
    return result.data[0]
