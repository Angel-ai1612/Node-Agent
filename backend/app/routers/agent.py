"""Agent router — MVP (synchronous, Groq-based)."""
from __future__ import annotations
import asyncio, logging, uuid
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from app.agent.graph import run_agent
from app.database import get_db
from app.routers.auth import CurrentUser, get_current_user, verify_supabase_token

logger = logging.getLogger("routers.agent")
router = APIRouter()

@router.post("/run/{doc_id}")
async def trigger_run(doc_id: str, user: Annotated[CurrentUser, Depends(get_current_user)]):
    db = get_db()
    doc_r = db.table("documents").select("id,doc_type,raw_text,status").eq("id",doc_id).eq("user_id",user.id).single().execute()
    doc = doc_r.data
    if not doc: raise HTTPException(404,"Document not found")
    if doc["status"] != "indexed": raise HTTPException(400,f"Document not indexed (status={doc['status']})")
    if not doc.get("raw_text"): raise HTTPException(400,"No text")

    run_id = str(uuid.uuid4())
    db.table("agent_runs").insert({"id":run_id,"user_id":user.id,"document_id":doc_id,"status":"running"}).execute()

    try:
        loop = asyncio.get_event_loop()
        final = await loop.run_in_executor(None, run_agent, user.id, doc_id, doc["doc_type"], doc["raw_text"], db)

        db.table("agent_runs").update({
            "status":"completed",
            "summary":final.get("summary"),
            "actions_taken":[t.model_dump() for t in final.get("tool_calls",[])],
        }).eq("id",run_id).execute()

        return {
            "run_id":run_id,"status":"completed",
            "intent":final.get("doc_intent"),
            "summary":final.get("summary"),
            "client_id":final.get("client_id"),
            "project_id":final.get("project_id"),
            "tools_run":[t.tool for t in final.get("tool_calls",[])],
        }
    except Exception as e:
        logger.error(f"Agent run failed: {e}", exc_info=True)
        db.table("agent_runs").update({"status":"failed"}).eq("id",run_id).execute()
        raise HTTPException(500,f"Agent failed: {e}")

@router.get("/runs")
async def list_runs(user: Annotated[CurrentUser, Depends(get_current_user)]):
    db = get_db()
    r = db.table("agent_runs").select("id,document_id,status,summary,created_at").eq("user_id",user.id).order("created_at",desc=True).limit(50).execute()
    return r.data

@router.get("/runs/{run_id}")
async def get_run(run_id: str, user: Annotated[CurrentUser, Depends(get_current_user)]):
    db = get_db()
    r = db.table("agent_runs").select("*").eq("id",run_id).eq("user_id",user.id).single().execute()
    if not r.data: raise HTTPException(404,"Not found")
    return r.data

@router.websocket("/stream/{run_id}")
async def stream_run(websocket: WebSocket, run_id: str, token: str = ""):
    await websocket.accept()
    try:
        user = await verify_supabase_token(token)
    except HTTPException as e:
        await websocket.send_json({"event": "error", "message": e.detail})
        await websocket.close()
        return

    db = get_db()
    try:
        for _ in range(120):
            r = db.table("agent_runs").select("status,summary,actions_taken").eq("id",run_id).eq("user_id",user.id).single().execute()
            run = r.data
            if not run:
                await websocket.send_json({"event":"error","message":"Run not found"})
                break
            await websocket.send_json({"event":"status","status":run["status"]})
            if run["status"] in ("completed","failed"):
                await websocket.send_json({"event":"done","status":run["status"],"summary":run.get("summary")})
                break
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass
    finally:
        await websocket.close()
