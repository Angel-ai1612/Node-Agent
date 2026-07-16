"""
LangGraph agent graph — MVP version.
Synchronous nodes, Groq for all LLM operations.
"""
from __future__ import annotations
import logging
from functools import partial
from typing import Callable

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

logger = logging.getLogger("agent.graph")

def build_tool_executor(db: Client, *, allow_reviewed: bool = False) -> Callable:
    TOOLS = {
        "create_client":        partial(create_client_tool, db=db),
        "create_project":       partial(create_project_tool, db=db),
        "create_deliverables":  partial(create_deliverables_tool, db=db),
    }

    def tool_executor(state: AgentState) -> dict:
        extraction = state.get("extraction")
        if not extraction or (
            not allow_reviewed
            and (extraction.confidence < 0.4 or extraction.needs_human_review)
        ):
            return {"tool_calls": list(state.get("tool_calls", []))}
        planned = state.get("planned_tools", [])
        tool_calls = list(state.get("tool_calls", []))
        updates = {}
        for name in planned:
            if name == "flag_for_review":
                break
            fn = TOOLS.get(name)
            if not fn:
                logger.warning(f"Unknown tool: {name}")
                continue
            merged = {**state, **updates}
            u, call = fn(state=merged)
            tool_calls.append(call)
            updates.update(u)
        return {**updates, "tool_calls": tool_calls}

    return tool_executor

def build_graph(db: Client, *, execute_tools: bool = True) -> StateGraph:
    graph = StateGraph(AgentState)
    graph.add_node("classifier",       classifier_node)
    graph.add_node("memory_retriever", memory_retriever_node)
    graph.add_node("extractor",        extractor_node)
    graph.add_node("planner",          planner_node)
    graph.add_node(
        "tool_executor",
        build_tool_executor(db) if execute_tools else lambda _state: {"tool_calls": []},
    )
    graph.add_node("summariser",       summariser_node)

    graph.set_entry_point("classifier")
    graph.add_edge("classifier",       "memory_retriever")
    graph.add_edge("memory_retriever", "extractor")
    graph.add_edge("extractor",        "planner")
    graph.add_edge("planner",          "tool_executor")
    graph.add_edge("tool_executor",    "summariser")
    graph.add_edge("summariser",       END)
    return graph.compile()

def run_agent(
    user_id: str,
    doc_id: str,
    doc_type: str,
    raw_text: str,
    db: Client,
    *,
    execute_tools: bool = True,
) -> AgentState:
    compiled = build_graph(db, execute_tools=execute_tools)
    initial: AgentState = {
        "user_id": user_id, "doc_id": doc_id, "doc_type": doc_type, "raw_text": raw_text,
        "doc_intent": None, "doc_summary": None, "retrieved_context": None,
        "extraction": None, "planned_tools": None, "tool_calls": [],
        "client_id": None, "project_id": None, "invoice_id": None,
        "summary": None, "error": None,
    }
    logger.info(f"[run_agent] user={user_id} doc={doc_id}")
    final = compiled.invoke(initial)
    logger.info(f"[run_agent] done: {final.get('summary','')[:80]}")
    return final
