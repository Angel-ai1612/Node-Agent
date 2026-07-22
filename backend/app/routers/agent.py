"""Agent router — MVP (synchronous, Groq-based)."""
from __future__ import annotations
import asyncio, logging, uuid
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from app.agent.graph import build_tool_executor, run_agent
from app.agent.schemas import AgentRunResponse
from app.agent.state import AgentState, ExtractionResult, ToolCall
from app.database import get_db
from app.routers.auth import CurrentUser, authenticate_websocket, get_current_user
from app.services.llm_client import is_llm_configured
from app.services.invoice_service import InvoiceServiceError, draft_invoice_for_run
from app.services.usage import record_usage, reserve_usage
from app.services.workflow_events import make_event_recorder
from app.services.workflow_projections import project_execution_summary, update_hourly_metrics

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
    reserve_usage(user.id, "agent_run", usage_metadata, db=db)

    run_id = str(uuid.uuid4())
    db.table("agent_runs").insert({"id":run_id,"user_id":user.id,"document_id":doc_id,"status":"running"}).execute()

    try:
        final = await asyncio.to_thread(
            run_agent,
            user.id,
            doc_id,
            doc["doc_type"],
            doc["raw_text"],
            db,
            execute_tools=False,
            execution_id=run_id,
        )
    except Exception as e:
        logger.error(f"Agent run failed: {e}", exc_info=True)
        db.table("agent_runs").update({"status":"failed", "error": str(e)[:500]}).eq("id",run_id).eq("user_id", user.id).execute()
        raise HTTPException(500,f"Agent failed: {e}")

    project_execution_summary(run_id, user.id, db=db)
    update_hourly_metrics(user.id, execution_id=run_id, db=db)
    extraction = final.get("extraction")
    actions: list[ToolCall] = []
    summary = "Extraction ready. Review the fields before applying any changes."

    run_payload = {
        "status":"pending_review",
        "summary":summary,
        "actions_taken":[],
        "intent": final.get("doc_intent"),
        "extraction": extraction.model_dump() if extraction else None,
        "confidence": extraction.confidence if extraction else 0.0,
        "needs_human_review": extraction.needs_human_review if extraction else True,
    }
    db.table("agent_runs").update(run_payload).eq("id",run_id).eq("user_id", user.id).execute()

    return AgentRunResponse(
        run_id=run_id,
        status="pending_review",
        intent=final.get("doc_intent"),
        summary=summary,
        extraction=extraction,
        confidence=extraction.confidence if extraction else 0.0,
        needs_human_review=extraction.needs_human_review if extraction else True,
        actions=actions,
    )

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


@router.patch("/runs/{run_id}/extraction")
async def update_extraction(
    run_id: str,
    extraction: ExtractionResult,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """Save the user's corrected extraction without writing business records."""
    db = get_db()
    run = _get_owned_run(db, run_id, user.id)
    _require_pending_review(run)
    db.table("agent_runs").update({
        "extraction": extraction.model_dump(),
        "confidence": extraction.confidence,
        "needs_human_review": extraction.needs_human_review,
        "summary": "Edited extraction saved. Review the fields, then approve or reject.",
    }).eq("id", run_id).eq("user_id", user.id).eq("status", "pending_review").execute()
    return _serialise_run(_get_owned_run(db, run_id, user.id))


@router.post("/runs/{run_id}/approve")
async def approve_run(
    run_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """Apply a reviewed extraction through deterministic, user-scoped tools."""
    db = get_db()
    run = _get_owned_run(db, run_id, user.id)
    _require_pending_review(run)
    try:
        extraction = ExtractionResult.model_validate(run.get("extraction") or {})
    except Exception as exc:
        raise HTTPException(422, f"Saved extraction is invalid: {exc}") from exc

    planned_tools = _reviewed_tool_plan(extraction)
    if not planned_tools:
        raise HTTPException(422, "Add a client name or project title before approval")

    document = (
        db.table("documents")
        .select("id,doc_type,raw_text")
        .eq("id", run["document_id"])
        .eq("user_id", user.id)
        .single()
        .execute()
    ).data
    if not document:
        raise HTTPException(404, "Source document not found")

    claimed = db.table("agent_runs").update({"status": "applying", "error": None}).eq(
        "id", run_id
    ).eq("user_id", user.id).eq("status", "pending_review").execute()
    if not claimed.data:
        raise HTTPException(409, "This review is already being applied or has changed status")
    state: AgentState = {
        "user_id": user.id,
        "doc_id": document["id"],
        "doc_type": document.get("doc_type") or "unknown",
        "raw_text": document.get("raw_text") or "",
        "doc_intent": run.get("intent"),
        "doc_summary": None,
        "retrieved_context": None,
        "extraction": extraction,
        "planned_tools": planned_tools,
        "tool_calls": [],
        "client_id": None,
        "project_id": None,
        "invoice_id": None,
        "summary": None,
        "error": None,
    }
    result = build_tool_executor(db, allow_reviewed=True)(state)
    actions = result.get("tool_calls", [])
    failures = [action for action in actions if not action.success]
    if failures:
        error = "; ".join(action.error or f"{action.tool} failed" for action in failures)
        db.table("agent_runs").update({
            "status": "failed",
            "actions_taken": [action.model_dump() for action in actions],
            "error": error[:500],
        }).eq("id", run_id).eq("user_id", user.id).execute()
        raise HTTPException(500, f"Could not apply reviewed extraction: {error}")

    summary = _approval_summary(actions)
    db.table("agent_runs").update({
        "status": "applied",
        "summary": summary,
        "actions_taken": [action.model_dump() for action in actions],
        "error": None,
    }).eq("id", run_id).eq("user_id", user.id).eq("status", "applying").execute()
    record_usage(user.id, "review_approved", {"run_id": run_id}, db=db)
    record = make_event_recorder(run_id, user.id, db=db)
    record("review_approved", payload={"summary": summary})
    response = _serialise_run(_get_owned_run(db, run_id, user.id))
    response["client_id"] = result.get("client_id")
    response["project_id"] = result.get("project_id")
    return response


@router.post("/runs/{run_id}/reject")
async def reject_run(
    run_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """Reject a proposed extraction without creating or updating records."""
    db = get_db()
    run = _get_owned_run(db, run_id, user.id)
    _require_pending_review(run)
    db.table("agent_runs").update({
        "status": "rejected",
        "summary": "Extraction rejected. No changes were applied.",
        "actions_taken": [],
    }).eq("id", run_id).eq("user_id", user.id).eq("status", "pending_review").execute()
    record = make_event_recorder(run_id, user.id, db=db)
    record("review_rejected")
    return _serialise_run(_get_owned_run(db, run_id, user.id))


@router.post("/runs/{run_id}/draft-invoice")
async def draft_invoice(
    run_id: str,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """Create an editable invoice draft only from an applied review."""
    db = get_db()
    run = _get_owned_run(db, run_id, user.id)
    try:
        invoice = draft_invoice_for_run(db, user.id, run)
        if invoice.get("draft_action") == "created":
            record_usage(
                user.id,
                "invoice_drafted",
                {"run_id": run_id, "invoice_id": invoice.get("id")},
                db=db,
            )
        return invoice
    except InvoiceServiceError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    except Exception as exc:
        logger.exception("Invoice draft failed for user-scoped run %s", run_id)
        raise HTTPException(503, "Invoice generation failed. Please review the approved extraction and retry.") from exc


def _serialise_run(row: dict) -> dict:
    result = dict(row)
    document = result.pop("documents", None) or {}
    if isinstance(document, list):
        document = document[0] if document else {}
    result["document_filename"] = document.get("filename") if isinstance(document, dict) else None
    result["actions"] = result.get("actions_taken") or []
    return result


def _get_owned_run(db, run_id: str, user_id: str) -> dict:
    try:
        result = (
            db.table("agent_runs")
            .select(RUN_SELECT)
            .eq("id", run_id)
            .eq("user_id", user_id)
            .single()
            .execute()
        )
    except Exception as exc:
        raise HTTPException(404, "Agent run not found") from exc
    if not result.data:
        raise HTTPException(404, "Agent run not found")
    return result.data


def _require_pending_review(run: dict) -> None:
    if run.get("status") != "pending_review":
        raise HTTPException(409, f"Run is {run.get('status')}; only pending reviews can be changed")


def _reviewed_tool_plan(extraction: ExtractionResult) -> list[str]:
    tools: list[str] = []
    if extraction.client and extraction.client.name:
        tools.append("create_client")
    if extraction.project and extraction.project.title:
        tools.append("create_project")
        if extraction.project.deliverables:
            tools.append("create_deliverables")
    return tools


def _approval_summary(actions: list[ToolCall]) -> str:
    labels: list[str] = []
    for action in actions:
        if action.tool == "create_deliverables":
            labels.append(
                f"{action.output.get('inserted', 0)} deliverables added, "
                f"{action.output.get('skipped', 0)} reused"
            )
        else:
            labels.append(f"{action.tool.replace('_', ' ')} {action.output.get('action', 'completed')}")
    return "Reviewed changes applied: " + "; ".join(labels) + "."

@router.websocket("/stream/{run_id}")
async def stream_run(websocket: WebSocket, run_id: str):
    user = await authenticate_websocket(websocket)
    if user is None:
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
            if run["status"] in ("pending_review", "applied", "rejected", "failed"):
                await websocket.send_json({"event":"done","status":run["status"],"summary":run.get("summary")})
                break
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass
    finally:
        await websocket.close()
