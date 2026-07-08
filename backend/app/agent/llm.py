"""
Groq LLM client — shared across all agent nodes.
Single source of truth for model calls.
"""
from __future__ import annotations
import json
import logging
from fastapi import HTTPException
from groq import Groq
from app.config import get_settings

logger = logging.getLogger("agent.llm")
_client: Groq | None = None

def get_client() -> Groq:
    global _client
    if not _client:
        settings = get_settings()
        api_key = settings.groq_api_key
        if not api_key:
            raise HTTPException(
                status_code=503,
                detail="Groq is not configured. Set GROQ_API_KEY before using chat or agent routes.",
            )
        _client = Groq(api_key=api_key, timeout=settings.request_timeout)
    return _client

def call(prompt: str, max_tokens: int = 1500, temperature: float = 0.1) -> str:
    """Single-turn call. Returns raw text."""
    settings = get_settings()
    response = get_client().chat.completions.create(
        model=settings.groq_model,
        max_tokens=max_tokens,
        temperature=temperature,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content

def call_json(prompt: str, max_tokens: int = 1500) -> dict:
    """Call and parse JSON response. Strips markdown fences."""
    raw = call(prompt, max_tokens=max_tokens)
    cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return json.loads(cleaned)
