from __future__ import annotations
import logging
from app.agent.state import AgentState
from app.agent.prompts import PLANNER_PROMPT
from app.agent.llm import call_json

logger = logging.getLogger("agent.planner")
SAFE_TOOLS = {"create_client", "create_project", "create_deliverables"}

def planner_node(state: AgentState) -> dict:
    extraction = state.get("extraction")
    if not extraction or extraction.confidence < 0.4 or extraction.needs_human_review:
        return {"planned_tools": ["flag_for_review"]}
    try:
        result = call_json(PLANNER_PROMPT.format(
            extraction_json=extraction.model_dump_json(indent=2),
            confidence=extraction.confidence,
            needs_review=extraction.needs_human_review,
            intent=state.get("doc_intent","unclear"),
        ))
        tools = [tool for tool in result.get("tools", []) if tool in SAFE_TOOLS]
        if not extraction.client or not extraction.client.name:
            tools = [tool for tool in tools if tool != "create_client"]
        if not extraction.project or not extraction.project.title:
            tools = [tool for tool in tools if tool not in {"create_project", "create_deliverables"}]
        elif not extraction.project.deliverables:
            tools = [tool for tool in tools if tool != "create_deliverables"]
        if not tools:
            tools = ["flag_for_review"]
        logger.info(f"[planner] tools={tools}")
        return {"planned_tools": tools}
    except Exception as e:
        logger.error(f"[planner] failed: {e}")
        return {"planned_tools": _fallback(extraction)}

def _fallback(extraction) -> list:
    tools = []
    if extraction.client and extraction.client.name: tools.append("create_client")
    if extraction.project and extraction.project.title:
        tools.append("create_project")
        if extraction.project.deliverables: tools.append("create_deliverables")
    return [tool for tool in tools if tool in SAFE_TOOLS] or ["flag_for_review"]
