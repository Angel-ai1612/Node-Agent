"""Documents router for upload, parsing, embedding, and indexing."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
import httpx

from app.database import get_db
from app.ingestion.chunker import chunk_text
from app.ingestion.pdf_parser import parse_pdf
from app.ingestion.whatsapp_parser import parse_whatsapp_export
from app.rag.vector_store import upsert_document_chunks
from app.routers.auth import CurrentUser, ensure_user_profile, get_current_user, verify_supabase_token
from app.services.embeddings_client import embed_texts
from app.services.ingestion_progress import get_progress, set_progress
from app.services.usage import record_usage

logger = logging.getLogger("documents")
router = APIRouter()

ALLOWED_TYPES = {
    "text/plain": "whatsapp_export",
    "application/pdf": "pdf",
}
MAX_MB = 20
STALE_PROCESSING_AFTER = timedelta(minutes=15)


def _document_type_for_upload(file: UploadFile) -> str | None:
    content_type = (file.content_type or "").lower()
    filename = (file.filename or "").lower()

    if content_type in ALLOWED_TYPES:
        return ALLOWED_TYPES[content_type]
    if filename.endswith(".txt"):
        return "whatsapp_export"
    if filename.endswith(".pdf"):
        return "pdf"
    return None


def _raise_supabase_error(action: str, exc: Exception) -> None:
    if isinstance(exc, httpx.HTTPError):
        detail = f"Supabase is unreachable while trying to {action}. Check network access and SUPABASE_URL."
    else:
        detail = f"Supabase failed while trying to {action}. Confirm db/schema.sql has been run."
    logger.error("%s: %s", detail, exc)
    raise HTTPException(status_code=503, detail=detail) from exc


@router.post("/upload")
async def upload_document(
    file: Annotated[UploadFile, File(...)],
    background_tasks: BackgroundTasks,
    user: Annotated[CurrentUser, Depends(get_current_user)],
):
    doc_type = _document_type_for_upload(file)
    if not doc_type:
        content_type = file.content_type or "unknown"
        raise HTTPException(status_code=415, detail=f"Unsupported file type: {content_type}. Upload a .txt WhatsApp export or a PDF.")

    file_bytes = await file.read()
    if len(file_bytes) / (1024 * 1024) > MAX_MB:
        raise HTTPException(status_code=413, detail=f"File is too large. Max size is {MAX_MB}MB.")

    doc_id = str(uuid.uuid4())
    db = get_db()

    ensure_user_profile(user, db)

    try:
        db.table("documents").insert({
            "id": doc_id,
            "user_id": user.id,
            "filename": file.filename,
            "doc_type": doc_type,
            "status": "processing",
        }).execute()
    except Exception as exc:
        _raise_supabase_error("create the document row", exc)

    record_usage(user.id, "upload", {"document_id": doc_id, "doc_type": doc_type}, db=db)

    set_progress(doc_id, "processing", "Upload accepted")
    background_tasks.add_task(
        _process_document_upload,
        doc_id=doc_id,
        user_id=user.id,
        filename=file.filename,
        doc_type=doc_type,
        file_bytes=file_bytes,
    )

    return {"doc_id": doc_id, "status": "processing", "doc_type": doc_type}


async def _process_document_upload(
    *,
    doc_id: str,
    user_id: str,
    filename: str | None,
    doc_type: str,
    file_bytes: bytes,
) -> None:
    db = get_db()
    try:
        set_progress(doc_id, "parsing", "Parsing document")
        if doc_type == "whatsapp_export":
            raw = file_bytes.decode("utf-8", errors="replace")
            parsed = await asyncio.to_thread(parse_whatsapp_export, raw)
            text = parsed["transcript"]
        else:
            parsed = await asyncio.to_thread(parse_pdf, file_bytes)
            text = parsed.full_text

        if not text.strip():
            raise ValueError("No extractable text found")

        set_progress(doc_id, "chunking", "Chunking document")
        chunks = await asyncio.to_thread(chunk_text, text)
        if not chunks:
            raise ValueError("No non-empty chunks produced from extracted text")

        set_progress(doc_id, "embedding", "Embedding chunks")
        embeddings = await embed_texts([chunk.text for chunk in chunks])

        set_progress(doc_id, "indexing", "Indexing vectors")
        await upsert_document_chunks(
            user_id=user_id,
            document_id=doc_id,
            filename=filename,
            doc_type=doc_type,
            chunks=chunks,
            embeddings=embeddings,
        )

        db.table("documents").update({
            "status": "indexed",
            "raw_text": text[:50000],
        }).eq("id", doc_id).eq("user_id", user_id).execute()
        record_usage(user_id, "document_indexed", {"document_id": doc_id, "doc_type": doc_type}, db=db)
        set_progress(doc_id, "indexed", f"Indexed {len(chunks)} chunks")
    except Exception as exc:
        message = exc.detail if isinstance(exc, HTTPException) else str(exc)
        logger.error("Ingestion failed for document %s: %s", doc_id, message, exc_info=True)
        record_usage(user_id, "document_failed", {"document_id": doc_id, "doc_type": doc_type}, db=db)
        db.table("documents").update({"status": "failed"}).eq("id", doc_id).eq("user_id", user_id).execute()
        set_progress(doc_id, "failed", f"Ingestion failed: {message}")


@router.get("/")
async def list_documents(user: Annotated[CurrentUser, Depends(get_current_user)]):
    db = get_db()
    try:
        response = (
            db.table("documents")
            .select("id,filename,doc_type,status,created_at")
            .eq("user_id", user.id)
            .order("created_at", desc=True)
            .execute()
        )
    except Exception as exc:
        _raise_supabase_error("load documents", exc)
    rows = response.data or []
    _mark_stale_processing_as_failed(rows, user.id, db)
    return rows


def _mark_stale_processing_as_failed(rows: list[dict], user_id: str, db) -> None:
    cutoff = datetime.now(timezone.utc) - STALE_PROCESSING_AFTER
    for row in rows:
        status = row.get("status")
        if status not in {"pending", "processing"}:
            continue
        created_at = row.get("created_at")
        if not created_at:
            continue
        try:
            created = datetime.fromisoformat(str(created_at).replace("Z", "+00:00"))
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if created >= cutoff:
            continue

        try:
            result = (
                db.table("documents")
                .update({"status": "failed"})
                .eq("id", row["id"])
                .eq("user_id", user_id)
                .eq("status", status)
                .execute()
            )
            if result.data:
                row["status"] = "failed"
                record_usage(
                    user_id,
                    "document_failed",
                    {"document_id": row["id"], "reason": "stale_processing"},
                    db=db,
                )
                logger.warning("Marked stale document %s as failed", row["id"])
        except Exception as exc:
            logger.warning("Could not reconcile stale document %s: %s", row.get("id"), exc)


@router.get("/{doc_id}")
async def get_document(doc_id: str, user: Annotated[CurrentUser, Depends(get_current_user)]):
    db = get_db()
    response = db.table("documents").select("*").eq("id", doc_id).eq("user_id", user.id).single().execute()
    if not response.data:
        raise HTTPException(404, "Not found")
    return response.data


@router.websocket("/stream/{doc_id}")
async def stream_progress(websocket: WebSocket, doc_id: str, token: str = ""):
    await websocket.accept()
    try:
        user = await verify_supabase_token(token)
    except HTTPException as exc:
        await websocket.send_json({"event": "error", "message": exc.detail})
        await websocket.close()
        return

    db = get_db()
    try:
        for _ in range(120):
            response = (
                db.table("documents")
                .select("status,filename")
                .eq("id", doc_id)
                .eq("user_id", user.id)
                .single()
                .execute()
            )
            doc = response.data
            if not doc:
                await websocket.send_json({"event": "error", "message": "Not found"})
                break

            progress = get_progress(doc_id)
            status_value = progress.status if progress else doc["status"]
            message = progress.message if progress else ""
            await websocket.send_json({
                "event": "status",
                "status": status_value,
                "message": message,
                "doc_id": doc_id,
            })
            if status_value in ("indexed", "failed"):
                await websocket.send_json({"event": "done", "status": status_value, "message": message})
                break
            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass
    finally:
        await websocket.close()
