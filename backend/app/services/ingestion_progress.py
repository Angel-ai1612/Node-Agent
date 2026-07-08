"""Best-effort in-memory progress for local upload WebSockets."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ProgressState:
    status: str
    message: str = ""


_progress: dict[str, ProgressState] = {}


def set_progress(doc_id: str, status: str, message: str = "") -> None:
    _progress[doc_id] = ProgressState(status=status, message=message)


def get_progress(doc_id: str) -> ProgressState | None:
    return _progress.get(doc_id)
