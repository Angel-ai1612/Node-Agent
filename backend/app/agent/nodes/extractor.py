from __future__ import annotations
import logging
from pydantic import ValidationError
from app.agent.state import AgentState, ExtractionResult
from app.agent.prompts import EXTRACTOR_PROMPT
from app.agent.llm import call_json

logger = logging.getLogger("agent.extractor")
MAX_TEXT = 30_000

def extractor_node(state: AgentState) -> dict:
    logger.info(f"[extractor] doc_id={state['doc_id']}")
    try:
        data = call_json(
            EXTRACTOR_PROMPT.format(
                doc_type=state["doc_type"],
                intent=state.get("doc_intent","unclear"),
                context=state.get("retrieved_context") or "No past context.",
                text=state["raw_text"][:MAX_TEXT],
            ),
            max_tokens=2000,
        )
        extraction = ExtractionResult(**data)
        logger.info(f"[extractor] confidence={extraction.confidence:.2f}")
        return {"extraction": extraction, "error": None}
    except (ValidationError, Exception) as e:
        logger.error(f"[extractor] failed: {e}")
        return {"extraction": ExtractionResult(confidence=0.0, needs_human_review=True, raw_notes=str(e))}
