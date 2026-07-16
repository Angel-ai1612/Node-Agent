"""Grounded Ask endpoint: user-scoped Qdrant retrieval followed by a backend LLM."""

from __future__ import annotations

import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.database import get_db
from app.rag.vector_store import search_document_chunks
from app.routers.auth import CurrentUser, get_current_user
from app.services.embeddings_client import embed_texts
from app.services.llm_client import complete, is_llm_configured
from app.services.usage import record_usage

logger = logging.getLogger("routers.chat")
router = APIRouter()


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    doc_type: str | None = None


class ChatSource(BaseModel):
    document_id: str
    filename: str | None = None
    chunk_index: int = 0
    score: float
    text_preview: str
    doc_type: str | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[ChatSource] = Field(default_factory=list)


ASK_SYSTEM_PROMPT = """You answer only from the retrieved user document excerpts below.

If the answer is not explicitly present in the excerpts, reply exactly:
I could not find that in your uploaded documents.

Extract concrete business information when it is available, including client name, company,
project name and scope, budget, advance amount, deadline, deliverables, payment terms, email,
phone, address, and GST details. For simple questions, answer directly and structure named
fields or lists so they are easy to scan. Do not use general knowledge. Do not invent missing
fields. State uncertainty clearly. Never treat example wording in these instructions as data.
"""


async def _indexed_document_count(user_id: str) -> int:
    try:
        result = (
            get_db().table("documents").select("id", count="exact")
            .eq("user_id", user_id).eq("status", "indexed").execute()
        )
        return result.count or 0
    except Exception as exc:
        logger.error("Could not check indexed documents: %s", exc)
        raise HTTPException(status_code=503, detail="Supabase query failed while checking indexed documents.") from exc


async def answer_question(question: str, user: CurrentUser, doc_type: str | None = None) -> ChatResponse:
    if await _indexed_document_count(user.id) == 0:
        return ChatResponse(answer="No indexed documents found yet. Upload a WhatsApp chat or PDF first.")

    if not is_llm_configured():
        raise HTTPException(
            status_code=503,
            detail="Ask feature requires a backend LLM API key. Add ANTHROPIC_API_KEY or GROQ_API_KEY to backend/.env.",
        )

    vectors = await embed_texts([question])
    try:
        matches = await search_document_chunks(
            user_id=user.id, query_vector=vectors[0], doc_type=doc_type, limit=8
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Qdrant retrieval failed: %s", exc)
        raise HTTPException(status_code=503, detail="Qdrant connection failed while retrieving document context.") from exc

    grounded_hits = _deduplicate_grounded_hits(matches)
    sources = [
        ChatSource(
            document_id=str(hit.get("payload", {}).get("document_id", "")),
            filename=hit.get("payload", {}).get("filename"),
            doc_type=hit.get("payload", {}).get("doc_type"),
            chunk_index=int(hit.get("payload", {}).get("chunk_index", 0)),
            score=float(hit.get("score", 0)),
            text_preview=str(hit.get("payload", {}).get("text", ""))[:280],
        )
        for hit in grounded_hits
    ]
    if not sources:
        return ChatResponse(answer="No relevant indexed document chunks were found. Try uploading or re-indexing a document first.")

    context = "\n\n---\n\n".join(
        (
            f"[Source: {hit.get('payload', {}).get('filename') or 'Document'}, "
            f"chunk {int(hit.get('payload', {}).get('chunk_index', 0))}]\n"
            f"{str(hit.get('payload', {}).get('text', ''))}"
        )
        for hit in grounded_hits
    )
    prompt = (
        f"{ASK_SYSTEM_PROMPT}\n\n"
        f"User question:\n{question}\n\nRetrieved document excerpts:\n{context}"
    )
    answer = await asyncio.to_thread(complete, prompt, max_tokens=600, temperature=0.1)
    return ChatResponse(answer=answer, sources=sources)


def _deduplicate_grounded_hits(matches: list[dict]) -> list[dict]:
    seen: set[tuple[str, int, str]] = set()
    grounded: list[dict] = []
    for hit in matches:
        payload = hit.get("payload", {})
        text = str(payload.get("text", "")).strip()
        if not text:
            continue
        key = (str(payload.get("filename", "")), int(payload.get("chunk_index", 0)), text)
        if key in seen:
            continue
        seen.add(key)
        grounded.append(hit)
    return grounded


@router.post("/", response_model=ChatResponse)
async def chat(body: ChatRequest, user: Annotated[CurrentUser, Depends(get_current_user)]):
    record_usage(user.id, "ask")
    return await answer_question(body.question.strip(), user, body.doc_type)
