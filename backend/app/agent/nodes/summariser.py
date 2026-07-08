from __future__ import annotations
import json
import logging
from app.agent.state import AgentState
from app.agent.prompts import SUMMARISER_PROMPT
from app.agent.llm import call

logger = logging.getLogger("agent.summariser")

def summariser_node(state: AgentState) -> dict:
    tool_calls = state.get("tool_calls", [])
    extraction = state.get("extraction")
    if not tool_calls:
        planned = state.get("planned_tools", [])
        if "flag_for_review" in (planned or []):
            return {"summary": "Document processed but confidence was too low to extract reliable data. Please review manually."}
        return {"summary": "Document processed. No actions were taken."}
    try:
        summary = call(SUMMARISER_PROMPT.format(
            actions_json=json.dumps([t.model_dump() for t in tool_calls], indent=2),
            extraction_json=extraction.model_dump_json(indent=2) if extraction else "{}",
        ), max_tokens=256)
        return {"summary": summary.strip()}
    except Exception as e:
        succeeded = [t.tool for t in tool_calls if t.success]
        return {"summary": f"Completed: {', '.join(succeeded)}." if succeeded else "Agent run complete."}
