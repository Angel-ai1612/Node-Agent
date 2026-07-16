"""
AgentState — the single shared object that flows through every LangGraph node.

Every node receives the full state, mutates only its own fields, and returns
the updated fields. LangGraph merges them back before calling the next node.
"""

from __future__ import annotations

from typing import Any, TypedDict, Optional
from pydantic import BaseModel, Field


# ── Extracted entity schemas (Pydantic — Claude writes into these) ─────────────

class ExtractedClient(BaseModel):
    name: Optional[str] = None
    company: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    gst_details: Optional[str] = None

class ExtractedDeliverable(BaseModel):
    title: str
    description: Optional[str] = None
    due_date: Optional[str] = None  # ISO date string or natural language

class ExtractedProject(BaseModel):
    title: Optional[str] = None
    scope_summary: Optional[str] = None
    budget: Optional[float] = None
    currency: str = "INR"
    advance_percent: Optional[float] = None
    advance_amount: Optional[float] = None
    payment_terms: Optional[str] = None
    deadline: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    deliverables: list[ExtractedDeliverable] = Field(default_factory=list)

class ExtractionResult(BaseModel):
    client: Optional[ExtractedClient] = None
    project: Optional[ExtractedProject] = None
    confidence: float = 0.0          # 0.0–1.0 — how confident the extractor is
    needs_human_review: bool = False  # flag if data is too incomplete to act on
    raw_notes: Optional[str] = None  # anything the extractor couldn't structure


# ── Tool call records (what the agent actually did) ────────────────────────────

class ToolCall(BaseModel):
    tool: str
    input: dict[str, Any]
    output: dict[str, Any]
    success: bool
    error: Optional[str] = None


# ── The state object ───────────────────────────────────────────────────────────

class AgentState(TypedDict):
    # Inputs (set at graph entry)
    user_id: str
    doc_id: str
    doc_type: str           # "whatsapp_export" | "pdf" | "email"
    raw_text: str           # Full parsed document text

    # Classifier output
    doc_intent: Optional[str]     # "new_project" | "project_update" | "payment_discussion" | "unclear"
    doc_summary: Optional[str]    # One-line summary for UI

    # Memory retriever output
    retrieved_context: Optional[str]   # Formatted past chunks injected into extractor prompt

    # Extractor output
    extraction: Optional[ExtractionResult]

    # Planner output
    planned_tools: Optional[list[str]]  # ordered list of tool names to call

    # Tool execution output
    tool_calls: list[ToolCall]    # append-only log of every tool called
    client_id: Optional[str]      # DB id once created/found
    project_id: Optional[str]     # DB id once created
    invoice_id: Optional[str]     # DB id once created

    # Summariser output
    summary: Optional[str]        # Human-readable recap shown in dashboard

    # Error handling
    error: Optional[str]          # Non-None if any node hard-fails
