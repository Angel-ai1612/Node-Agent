"""Compatibility wrappers around the shared backend-only LLM provider."""

from __future__ import annotations

from app.services.llm_client import complete, complete_json


def call(prompt: str, max_tokens: int = 1500, temperature: float = 0.1) -> str:
    return complete(prompt, max_tokens=max_tokens, temperature=temperature)


def call_json(prompt: str, max_tokens: int = 1500) -> dict:
    return complete_json(prompt, max_tokens=max_tokens)
