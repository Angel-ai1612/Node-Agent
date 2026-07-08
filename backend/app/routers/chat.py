"""
Chat router — RAG chat using Groq + Supabase full-text search.
"""
from __future__ import annotations
import logging
from typing import Annotated
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from app.config import get_settings
from app.rag.retriever import retrieve_context
from app.routers.auth import CurrentUser, get_current_user, verify_supabase_token
from app.agent.llm import call as llm_call

logger = logging.getLogger("routers.chat")
router = APIRouter()
settings = get_settings()

SYSTEM = """You are a helpful business assistant for an Indian freelancer.
Answer questions ONLY based on the documents provided in the context.
If the answer is not in the context, say so clearly — do not guess.
Be concise and direct. Use ₹ for Indian Rupees."""

class ChatRequest(BaseModel):
    query: str
    doc_type: str | None = None

@router.post("/")
async def chat(body: ChatRequest, user: Annotated[CurrentUser, Depends(get_current_user)]):
    context = retrieve_context(body.query, user.id, doc_type=body.doc_type)
    prompt = f"Context from your documents:\n\n{context}\n\n---\n\nQuestion: {body.query}\n\nAnswer directly and concisely."
    answer = llm_call(prompt, max_tokens=600)
    return {"query": body.query, "answer": answer}

@router.websocket("/stream")
async def chat_stream(websocket: WebSocket):
    await websocket.accept()
    try:
        data = await websocket.receive_json()
        query = data.get("query","").strip()
        token = data.get("token","")
        doc_type = data.get("doc_type")

        user_id = await _verify_token(token)
        if not user_id:
            await websocket.send_json({"type":"error","text":"Unauthorized"})
            return
        if not query:
            await websocket.send_json({"type":"error","text":"Empty query"})
            return

        context = retrieve_context(query, user_id, doc_type=doc_type)
        prompt = f"Context:\n\n{context}\n\n---\n\nQuestion: {query}\n\nAnswer directly and concisely."

        from app.agent.llm import get_client
        client = get_client()
        stream = client.chat.completions.create(
            model=settings.groq_model,
            max_tokens=600,
            temperature=0.1,
            stream=True,
            messages=[
                {"role":"system","content":SYSTEM},
                {"role":"user","content":prompt},
            ],
        )
        for chunk in stream:
            text = chunk.choices[0].delta.content or ""
            if text:
                await websocket.send_json({"type":"token","text":text})

        await websocket.send_json({"type":"done"})
    except WebSocketDisconnect:
        pass
    except Exception as e:
        try: await websocket.send_json({"type":"error","text":str(e)})
        except: pass
    finally:
        await websocket.close()

async def _verify_token(token: str) -> str | None:
    if not token: return None
    try:
        return (await verify_supabase_token(token)).id
    except: return None
