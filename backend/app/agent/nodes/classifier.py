from __future__ import annotations
import logging
from app.agent.state import AgentState
from app.agent.prompts import CLASSIFIER_PROMPT
from app.agent.llm import call_json

logger = logging.getLogger("agent.classifier")

def classifier_node(state: AgentState) -> dict:
    logger.info(f"[classifier] doc_id={state['doc_id']}")
    try:
        result = call_json(CLASSIFIER_PROMPT.format(text=state["raw_text"][:4000]))
        return {"doc_intent": result.get("intent","unclear"), "doc_summary": result.get("summary",""), "error": None}
    except Exception as e:
        logger.error(f"[classifier] failed: {e}")
        return {"doc_intent": "unclear", "doc_summary": "Classification failed.", "error": str(e)}
