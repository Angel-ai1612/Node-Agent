"""HTTP client for the local embeddings sidecar."""

from __future__ import annotations

from fastapi import HTTPException
import httpx

from app.config import get_settings


async def embed_texts(texts: list[str]) -> list[list[float]]:
    cleaned = [text.strip() for text in texts if text and text.strip()]
    if not cleaned:
        return []

    settings = get_settings()
    if not settings.embeddings_service_url:
        raise HTTPException(
            status_code=503,
            detail="Embeddings service is not configured. Set EMBEDDINGS_SERVICE_URL, for example http://localhost:8001.",
        )

    url = settings.embeddings_service_url.rstrip("/")
    timeout = httpx.Timeout(settings.request_timeout)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(f"{url}/embed", json={"texts": cleaned})
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Embeddings service returned {exc.response.status_code}: {exc.response.text[:300]}",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"Embeddings service request failed: {exc}") from exc

    data = response.json()
    embeddings = data.get("embeddings")
    if not isinstance(embeddings, list) or len(embeddings) != len(cleaned):
        raise HTTPException(status_code=503, detail="Embeddings service returned an invalid response shape.")

    expected_dim = settings.qdrant_vector_size
    for embedding in embeddings:
        if not isinstance(embedding, list) or len(embedding) != expected_dim:
            actual = len(embedding) if isinstance(embedding, list) else "invalid"
            raise HTTPException(
                status_code=503,
                detail=f"Embeddings service returned dimension {actual}; expected {expected_dim}.",
            )
    return embeddings
