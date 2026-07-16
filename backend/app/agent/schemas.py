"""API response schemas for the Phase 2 agent core."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.agent.state import ExtractionResult, ToolCall


class AgentRunResponse(BaseModel):
    run_id: str
    status: str
    intent: str | None = None
    summary: str | None = None
    extraction: ExtractionResult | None = None
    confidence: float = 0.0
    needs_human_review: bool = True
    actions: list[ToolCall] = Field(default_factory=list)
    client_id: str | None = None
    project_id: str | None = None
