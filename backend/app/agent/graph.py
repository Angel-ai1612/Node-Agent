"""
LangGraph agent graph — MVP version.
Synchronous nodes, Groq for all LLM operations.
Each node is wrapped with timing and event recording when execution_id is provided.
"""
from __future__ import annotations
import logging
from functools import partial
from time import monotonic
from typing import Callable, TYPE_CHECKING

from langgraph.graph import StateGraph, END
from supabase import Client

from app.agent.state import AgentState, ToolCall
from app.agent.nodes.classifier import classifier_node
from app.agent.nodes.memory_retriever import memory_retriever_node
from app.agent.nodes.extractor import extractor_node
from app.agent.nodes.planner import planner_node
from app.agent.nodes.summariser import summariser_node
from app.agent.tools.client_tools import create_client_tool
from app.agent.tools.project_tools import create_project_tool, create_deliverables_tool
from app.services.workflow_events import _timing_wrapper, make_event_recorder

logger = logging.getLogger("agent.graph")

if TYPE_CHECKING:
    from app.agent.state import ExtractionResult


def build_tool_executor(
    db: Client,
    *,
    allow_reviewed: bool = False,
    record_event: Callable[..., None] | None = None,
) -> Callable[[AgentState], dict]:
    """Create a tool executor with optional event recording.

    Args:
        db: Supabase client for database operations.
        allow_reviewed: Whether to allow execution of tools for reviewed extractions.
        record_event: Optional event recorder function for tool execution events.

    Returns:
        A LangGraph-compatible tool executor function.
    """
    TOOLS = {
        "create_client": partial(create_client_tool, db=db),
        "create_project": partial(create_project_tool, db=db),
        "create_deliverables": partial(create_deliverables_tool, db=db),
    }

    def tool_executor(state: AgentState) -> dict:
        """Execute planned tools based on extraction results."""
        extraction = state.get("extraction")
        if not extraction or (
            not allow_reviewed
            and (extraction.confidence < 0.4 or extraction.needs_human_review)
        ):
            return {"tool_calls": list(state.get("tool_calls", []))}

        planned = state.get("planned_tools", [])
        tool_calls = list(state.get("tool_calls", []))
        updates: dict = {}

        for tool_name in planned:
            if tool_name == "flag_for_review":
                break

            tool_fn = TOOLS.get(tool_name)
            if not tool_fn:
                logger.warning(f"Unknown tool: {tool_name}")
                continue

            merged_state = {**state, **updates}
            tool_updates, tool_call = tool_fn(state=merged_state)
            tool_calls.append(tool_call)
            updates.update(tool_updates)

            if record_event:
                record_event(
                    "tool_executed",
                    event_name=tool_name,
                    payload={"success": tool_call.success, "error": tool_call.error},
                )

        return {**updates, "tool_calls": tool_calls}

    return tool_executor


def build_graph(
    db: Client,
    *,
    execute_tools: bool = True,
    record_event: Callable[..., None] | None = None,
) -> StateGraph:
    """Build the LangGraph agent graph with optional event recording.

    Args:
        db: Supabase client for database operations.
        execute_tools: Whether to include tool execution nodes.
        record_event: Optional event recorder for node execution events.

    Returns:
        Compiled LangGraph StateGraph.
    """
    graph = StateGraph(AgentState)

    nodes: dict[str, Callable] = {
        "classifier": classifier_node,
        "memory_retriever": memory_retriever_node,
        "extractor": extractor_node,
        "planner": planner_node,
        "tool_executor": (
            build_tool_executor(db, record_event=record_event) if execute_tools
            else lambda _: {"tool_calls": []}
        ),
        "summariser": summariser_node,
    }

    for node_name, node_fn in nodes.items():
        if record_event:
            graph.add_node(node_name, _timing_wrapper(node_name, node_fn, record_event))
        else:
            graph.add_node(node_name, node_fn)

    graph.set_entry_point("classifier")
    graph.add_edge("classifier", "memory_retriever")
    graph.add_edge("memory_retriever", "extractor")
    graph.add_edge("extractor", "planner")
    graph.add_edge("planner", "tool_executor")
    graph.add_edge("tool_executor", "summariser")
    graph.add_edge("summariser", END)

    return graph.compile()


def run_agent(
    user_id: str,
    doc_id: str,
    doc_type: str,
    raw_text: str,
    db: Client,
    *,
    execute_tools: bool = True,
    execution_id: str | None = None,
) -> AgentState:
    """Run the agent pipeline with optional event recording.

    Args:
        user_id: The user ID for the agent run.
        doc_id: The document ID being processed.
        doc_type: The document type (e.g., "whatsapp_export", "pdf", "email").
        raw_text: The parsed text content from the document.
        db: Supabase client for database operations.
        execute_tools: Whether to execute tools (e.g., create clients/projects).
        execution_id: Optional execution ID for event tracking. If provided,
            the agent will emit start/completed/failed events for each node.

    Returns:
        The final agent state after pipeline execution.
    """
    logger.info("[run_agent] user=%s doc=%s exec=%s", user_id, doc_id, execution_id)

    event_recorder: Callable[..., None] | None = None
    if execution_id:
        event_recorder = make_event_recorder(execution_id, user_id, db=db)
        event_recorder("started")

    graph = build_graph(db, execute_tools=execute_tools, record_event=event_recorder)
    initial_state: AgentState = {
        "user_id": user_id,
        "doc_id": doc_id,
        "doc_type": doc_type,
        "raw_text": raw_text,
        "doc_intent": None,
        "doc_summary": None,
        "retrieved_context": None,
        "extraction": None,
        "planned_tools": None,
        "tool_calls": [],
        "client_id": None,
        "project_id": None,
        "invoice_id": None,
        "summary": None,
        "error": None,
    }

    try:
        final_state = graph.invoke(initial_state)

        if event_recorder:
            error = final_state.get("error")
            if error:
                event_recorder("failed", payload={"error": str(error)[:500]})
            else:
                event_recorder("completed")

        logger.info("[run_agent] done: %s...", final_state.get("summary", "")[:80])
        return final_state

    except Exception as exc:
        if event_recorder:
            event_recorder("failed", payload={"error": str(exc)[:500]})
        raise
