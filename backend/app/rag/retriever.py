"""
Retriever — MVP version using Supabase full-text search.
No Qdrant, no embeddings.
"""
from __future__ import annotations
import logging
from app.database import get_db

logger = logging.getLogger("rag.retriever")

def retrieve_context(query: str, user_id: str, doc_type: str | None = None, limit: int = 5) -> str:
    try:
        db = get_db()
        q = (
            db.table("documents")
            .select("raw_text, doc_type, filename, created_at")
            .eq("user_id", user_id)
            .eq("status", "indexed")
        )
        if doc_type:
            q = q.eq("doc_type", doc_type)
        result = q.order("created_at", desc=True).limit(limit).execute()
        docs = result.data or []
        if not docs:
            return "No documents found in your knowledge base yet."
        parts = []
        for d in docs:
            if d.get("raw_text"):
                parts.append(f"[{d['doc_type']} · {d['filename']}]\n{d['raw_text'][:800]}")
        return "\n\n---\n\n".join(parts)
    except Exception as e:
        logger.error(f"[retriever] error: {e}")
        return "Context retrieval failed."
