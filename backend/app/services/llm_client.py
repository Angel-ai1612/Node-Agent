"""Backend-only LLM provider selection for chat and agent workflows."""

from __future__ import annotations

import json
import logging

import httpx
from fastapi import HTTPException
from groq import Groq

from app.config import get_settings, is_configured

logger = logging.getLogger("services.llm_client")
MISSING_PROVIDER_DETAIL = "LLM provider is not configured. Add ANTHROPIC_API_KEY or GROQ_API_KEY to backend/.env."


def configured_provider() -> str:
    """Return the backend provider name without exposing a credential."""
    settings = get_settings()
    if is_configured(settings.anthropic_api_key):
        return "anthropic"
    if is_configured(settings.groq_api_key):
        return "groq"
    raise HTTPException(status_code=503, detail=MISSING_PROVIDER_DETAIL)


def is_llm_configured() -> bool:
    try:
        configured_provider()
    except HTTPException:
        return False
    return True


def complete(prompt: str, *, max_tokens: int = 1500, temperature: float = 0.1) -> str:
    """Run one text completion through the configured backend provider."""
    provider = configured_provider()
    settings = get_settings()

    try:
        if provider == "anthropic":
            response = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": settings.anthropic_api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": "claude-3-5-haiku-latest",
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                    "messages": [{"role": "user", "content": prompt}],
                },
                timeout=settings.request_timeout,
            )
            response.raise_for_status()
            content = response.json().get("content", [])
            text = "".join(part.get("text", "") for part in content if part.get("type") == "text")
        else:
            response = Groq(api_key=settings.groq_api_key, timeout=settings.request_timeout).chat.completions.create(
                model=settings.groq_model,
                max_tokens=max_tokens,
                temperature=temperature,
                messages=[{"role": "user", "content": prompt}],
            )
            text = response.choices[0].message.content or ""
    except httpx.HTTPStatusError as exc:
        logger.warning("%s returned HTTP %s", provider, exc.response.status_code)
        raise HTTPException(status_code=503, detail=f"LLM provider request failed ({provider}). Check the backend API key and provider availability.") from exc
    except Exception as exc:
        logger.warning("%s completion failed: %s", provider, exc)
        raise HTTPException(status_code=503, detail=f"LLM provider request failed ({provider}). Check the backend API key and network connection.") from exc

    if not text.strip():
        raise HTTPException(status_code=503, detail=f"LLM provider returned an empty response ({provider}).")
    return text.strip()


def complete_json(prompt: str, *, max_tokens: int = 1500) -> dict:
    raw = complete(prompt, max_tokens=max_tokens)
    cleaned = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail="LLM provider returned invalid structured data. No changes were made.") from exc
    if not isinstance(parsed, dict):
        raise HTTPException(status_code=502, detail="LLM provider returned invalid structured data. No changes were made.")
    return parsed
