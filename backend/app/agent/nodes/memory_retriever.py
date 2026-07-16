"""Retrieve relevant prior user-document chunks from Qdrant."""
from __future__ import annotations
import asyncio
import logging
from app.agent.state import AgentState
from app.rag.vector_store import search_document_chunks
from app.services.embeddings_client import embed_texts

logger = logging.getLogger("agent.memory_retriever")

def memory_retriever_node(state: AgentState) -> dict:
    logger.info(f"[memory_retriever] doc_id={state['doc_id']}")
    try:
        query = "\n".join(
            part for part in (state.get("doc_summary"), state["raw_text"][:1200]) if part
        )
        hits = asyncio.run(_retrieve(query, state))
        parts = [
            (
                f"[{hit.get('payload', {}).get('filename') or 'Document'} · "
                f"chunk {hit.get('payload', {}).get('chunk_index', 0)}]\n"
                f"{str(hit.get('payload', {}).get('text', ''))[:1600]}"
            )
            for hit in hits
            if hit.get("payload", {}).get("text")
        ]
        context = "\n\n---\n\n".join(parts) if parts else "No relevant past context found."
        logger.info(f"[memory_retriever] retrieved {len(parts)} Qdrant chunks")
        return {"retrieved_context": context}
    except Exception as e:
        logger.warning(f"[memory_retriever] failed (non-fatal): {e}")
        return {"retrieved_context": "Memory retrieval unavailable."}


async def _retrieve(query: str, state: AgentState) -> list[dict]:
    vectors = await embed_texts([query])
    return await search_document_chunks(
        user_id=state["user_id"],
        query_vector=vectors[0],
        limit=5,
        exclude_document_id=state["doc_id"],
    )
