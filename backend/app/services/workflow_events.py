"""Append-only event store for workflow (agent) execution steps.

Follows the same best-effort pattern as usage.py:
never fail the primary operation because event recording fails.
"""

from __future__ import annotations

import logging
from time import monotonic
from typing import TYPE_CHECKING, Any, Callable

from app.database import get_db

logger = logging.getLogger("services.workflow_events")

VALID_EVENT_TYPES = frozenset({
    "started",
    "node_started",
    "node_completed",
    "node_failed",
    "completed",
    "failed",
    "tool_executed",
    "review_approved",
    "review_rejected",
})

if TYPE_CHECKING:
    from supabase import Client


def record_workflow_event(
    execution_id: str,
    user_id: str,
    event_type: str,
    *,
    event_name: str | None = None,
    payload: dict[str, Any] | None = None,
    duration_ms: int | None = None,
    db: Client | None = None,
) -> bool:
    """Append one event to the workflow event store.

    Returns False when the event cannot be recorded so callers can decide
    whether to log a warning without aborting the primary operation.
    """
    if event_type not in VALID_EVENT_TYPES:
        logger.warning("Ignored unknown workflow event type: %s", event_type)
        return False

    try:
        client = db or get_db()
        client.table("workflow_events").insert({
            "workflow_type": "agent_execution",
            "execution_id": execution_id,
            "user_id": user_id,
            "event_type": event_type,
            "event_name": event_name,
            "payload": payload or {},
            "duration_ms": duration_ms,
        }).execute()
        return True
    except Exception as exc:
        logger.warning("Workflow event could not be recorded (%s): %s", event_type, exc)
        return False


def make_event_recorder(
    execution_id: str,
    user_id: str,
    *,
    db: Client | None = None,
) -> Callable[..., None]:
    """Return a best-effort closure that captures the three common fields.

    Returns a function that records events with the given execution_id and user_id.
    The returned function is best-effort and never raises exceptions.

    Usage inside a LangGraph node or tool:
        record = make_event_recorder(execution_id, user_id, db=db)
        record("node_started", event_name="classifier")
        ...
        record("node_completed", event_name="classifier", duration_ms=150)
    """
    def _record(
        event_type: str,
        *,
        event_name: str | None = None,
        payload: dict[str, Any] | None = None,
        duration_ms: int | None = None,
    ) -> None:
        record_workflow_event(
            execution_id,
            user_id,
            event_type,
            event_name=event_name,
            payload=payload,
            duration_ms=duration_ms,
            db=db,
        )
    return _record


def _timing_wrapper(node_name: str, fn: Callable, record: Callable) -> Callable:
    """Wrap a LangGraph node function with start/completed/failed events.

    This decorator injects timing and event recording around a node execution:
    - Records "node_started" before execution
    - Records "node_completed" with duration on success
    - Records "node_failed" with error payload on exception
    - Returns the original result or re-raises the exception

    Args:
        node_name: The name of the node (used in event_name)
        fn: The LangGraph node function to wrap
        record: The event recorder function from make_event_recorder

    Returns:
        A wrapped function that maintains the original function's signature
    """
    def wrapped(state: dict) -> dict:
        record("node_started", event_name=node_name)
        start = monotonic()
        try:
            result = fn(state)
            duration_ms = int((monotonic() - start) * 1000)
            record("node_completed", event_name=node_name, duration_ms=duration_ms)
            return result
        except Exception as exc:
            duration_ms = int((monotonic() - start) * 1000)
            record("node_failed", event_name=node_name, duration_ms=duration_ms, payload={"error": str(exc)})
            raise
    wrapped.__name__ = node_name
    return wrapped
