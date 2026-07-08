"""
Projects router.

GET   /projects/              — list all projects
GET   /projects/{id}          — get project + deliverables
PATCH /projects/{id}          — update project status/budget
PATCH /projects/{id}/deliverables/{did} — update deliverable status
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.database import get_db
from app.routers.auth import CurrentUser, get_current_user

router = APIRouter()


class ProjectUpdate(BaseModel):
    status: Literal["active", "completed", "paused", "cancelled"] | None = None
    budget: float | None = None
    end_date: str | None = None


class DeliverableUpdate(BaseModel):
    status: Literal["pending", "in_progress", "done"] | None = None
    due_date: str | None = None


@router.get("/")
async def list_projects(user: Annotated[CurrentUser, Depends(get_current_user)]):
    db = get_db()
    result = (
        db.table("projects")
        .select("id, title, status, budget, currency, end_date, created_at, clients(name)")
        .eq("user_id", user.id)
        .order("created_at", desc=True)
        .execute()
    )
    return result.data


@router.get("/{project_id}")
async def get_project(
    project_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    db = get_db()
    result = (
        db.table("projects")
        .select("*, deliverables(*), clients(name, phone, email)")
        .eq("id", project_id)
        .eq("user_id", user.id)
        .single()
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=404, detail="Project not found")
    return result.data


@router.patch("/{project_id}")
async def update_project(
    project_id: str,
    body: ProjectUpdate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    db = get_db()
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    result = (
        db.table("projects")
        .update(updates)
        .eq("id", project_id)
        .eq("user_id", user.id)
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=404, detail="Project not found")
    return result.data[0]


@router.patch("/{project_id}/deliverables/{deliverable_id}")
async def update_deliverable(
    project_id: str,
    deliverable_id: str,
    body: DeliverableUpdate,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    db = get_db()
    # Verify project belongs to user
    proj = db.table("projects").select("id").eq("id", project_id).eq("user_id", user.id).single().execute()
    if not proj.data:
        raise HTTPException(status_code=404, detail="Project not found")
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    result = db.table("deliverables").update(updates).eq("id", deliverable_id).eq("project_id", project_id).execute()
    if not result.data:
        raise HTTPException(status_code=404, detail="Deliverable not found")
    return result.data[0]
