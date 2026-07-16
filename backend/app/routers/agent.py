"""Agent router — MVP (synchronous, Groq-based)."""
from __future__ import annotations
import asyncio, logging, uuid
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from app.agent.graph import run_agent
from app.agent.schemas import AgentRunResponse
from app.database import get_db
from app.routers.auth import CurrentUser, get_current_user, verify_supabase_token
from app.services.llm_client import is_llm_configured
from app.services.usage import record_usage

logger = logging.getLogger("routers.agent")
router = APIRouter()
RUN_SELECT = (
    "id,document_id,status,intent,summary,extraction,confidence,"
    "needs_human_review,actions_taken,error,created_at,documents(filename)"
)

@router.post("/run/{doc_id}", response_model=AgentRunResponse)
async def trigger_run(doc_id: str, user: Annotated[CurrentUser, Depends(get_current_user)]):
    if not is_llm_configured():
        raise HTTPException(
            status_code=503,
            detail="Agent requires a backend LLM API key. Add ANTHROPIC_API_KEY or GROQ_API_KEY to backend/.env.",
        )
    db = get_db()
    doc_r = db.table("documents").select("id,doc_type,raw_text,status").eq("id",doc_id).eq("user_id",user.id).single().execute()
    doc = doc_r.data
    if not doc: raise HTTPException(404,"Document not found")
    if doc["status"] != "indexed": raise HTTPException(400,f"Document not indexed (status={doc['status']})")
    if not doc.get("raw_text"): raise HTTPException(400,"No text")

    usage_metadata = {"document_id": doc_id, "doc_type": doc["doc_type"]}
    record_usage(user.id, "analyze", usage_metadata, db=db)
    record_usage(user.id, "agent_run", usage_metadata, db=db)

    run_id = str(uuid.uuid4())
    db.table("agent_runs").insert({"id":run_id,"user_id":user.id,"document_id":doc_id,"status":"running"}).execute()

    try:
        final = await asyncio.to_thread(run_agent, user.id, doc_id, doc["doc_type"], doc["raw_text"], db)
        extraction = final.get("extraction")
        actions = final.get("tool_calls", [])

        run_payload = {
            "status":"completed",
            "summary":final.get("summary"),
            "actions_taken":[t.model_dump() for t in actions],
            "intent": final.get("doc_intent"),
            "extraction": extraction.model_dump() if extraction else None,
            "confidence": extraction.confidence if extraction else 0.0,
            "needs_human_review": extraction.needs_human_review if extraction else True,
        }
        db.table("agent_runs").update(run_payload).eq("id",run_id).eq("user_id", user.id).execute()

        return AgentRunResponse(
            run_id=run_id,
            status="completed",
            intent=final.get("doc_intent"),
            summary=final.get("summary"),
            extraction=extraction,
            confidence=extraction.confidence if extraction else 0.0,
            needs_human_review=extraction.needs_human_review if extraction else True,
            actions=actions,
            client_id=final.get("client_id"),
            project_id=final.get("project_id"),
        )
    except Exception as e:
        logger.error(f"Agent run failed: {e}", exc_info=True)
        db.table("agent_runs").update({"status":"failed", "error": str(e)[:500]}).eq("id",run_id).eq("user_id", user.id).execute()
        raise HTTPException(500,f"Agent failed: {e}")

@router.get("/runs")
async def list_runs(user: Annotated[CurrentUser, Depends(get_current_user)]):
    db = get_db()
    r = db.table("agent_runs").select(RUN_SELECT).eq("user_id",user.id).order("created_at",desc=True).limit(50).execute()
    return [_serialise_run(row) for row in (r.data or [])]

@router.get("/runs/{run_id}")
async def get_run(run_id: str, user: Annotated[CurrentUser, Depends(get_current_user)]):
    db = get_db()
    r = db.table("agent_runs").select(RUN_SELECT).eq("id",run_id).eq("user_id",user.id).single().execute()
    if not r.data: raise HTTPException(404,"Not found")
    return _serialise_run(r.data)


def _serialise_run(row: dict) -> dict:
    result = dict(row)
    document = result.pop("documents", None) or {}
    if isinstance(document, list):
        document = document[0] if document else {}
    result["document_filename"] = document.get("filename") if isinstance(document, dict) else None
    result["actions"] = result.get("actions_taken") or []
    return result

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
