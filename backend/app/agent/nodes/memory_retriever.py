"""
Memory retriever — MVP version.
Uses Supabase PostgreSQL full-text search instead of Qdrant.
"""
from __future__ import annotations
import logging
from app.agent.state import AgentState
from app.database import get_db

logger = logging.getLogger("agent.memory_retriever")

def memory_retriever_node(state: AgentState) -> dict:
    logger.info(f"[memory_retriever] doc_id={state['doc_id']}")
    try:
        db = get_db()
        result = (
            db.table("documents")
            .select("raw_text, doc_type, filename")
            .eq("user_id", state["user_id"])
            .eq("status", "indexed")
            .neq("id", state["doc_id"])
            .limit(3)
            .execute()
        )
        docs = result.data or []
        if not docs:
            return {"retrieved_context": "No past documents found for this user."}
        parts = []
        for d in docs:
            if d.get("raw_text"):
                parts.append(f"[{d['doc_type']} · {d['filename']}]\n{d['raw_text'][:500]}")
        context = "\n\n---\n\n".join(parts) if parts else "No relevant past context found."
        logger.info(f"[memory_retriever] retrieved {len(docs)} past docs")
        return {"retrieved_context": context}
    except Exception as e:
        logger.warning(f"[memory_retriever] failed (non-fatal): {e}")
        return {"retrieved_context": "Memory retrieval unavailable."}
