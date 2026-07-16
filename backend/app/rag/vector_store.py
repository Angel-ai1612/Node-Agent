"""Qdrant vector storage via REST."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

from fastapi import HTTPException
import httpx

from app.config import get_settings, is_configured
from app.ingestion.chunker import TextChunk


_SAFE_CHARS = re.compile(r"[^a-zA-Z0-9_-]+")
_PAYLOAD_INDEX_READY: set[str] = set()


@dataclass(frozen=True)
class VectorPoint:
    id: str
    vector: list[float]
    payload: dict


def collection_name_for_user(user_id: str) -> str:
    settings = get_settings()
    safe_user = _SAFE_CHARS.sub("_", user_id).strip("_").lower()
    if not safe_user:
        safe_user = uuid.uuid5(uuid.NAMESPACE_URL, user_id).hex
    return f"{settings.qdrant_collection_prefix}_{safe_user}"[:255]


async def upsert_document_chunks(
    *,
    user_id: str,
    document_id: str,
    filename: str | None,
    doc_type: str,
    chunks: list[TextChunk],
    embeddings: list[list[float]],
) -> int:
    if len(chunks) != len(embeddings):
        raise HTTPException(status_code=500, detail="Chunk and embedding counts do not match.")

    settings = get_settings()
    if not is_configured(settings.qdrant_url):
        raise HTTPException(
            status_code=503,
            detail="Qdrant is not configured. Set QDRANT_URL to Qdrant Cloud or a local Qdrant URL.",
        )

    collection = collection_name_for_user(user_id)
    base_url = settings.qdrant_url.rstrip("/")
    headers = {"Content-Type": "application/json"}
    if is_configured(settings.qdrant_api_key):
        headers["api-key"] = settings.qdrant_api_key

    points = [
        VectorPoint(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{user_id}:{document_id}:{chunk.index}")),
            vector=embedding,
            payload={
                "user_id": user_id,
                "document_id": document_id,
                "filename": filename,
                "doc_type": doc_type,
                "chunk_index": chunk.index,
                "text": chunk.text,
            },
        )
        for chunk, embedding in zip(chunks, embeddings)
    ]

    timeout = httpx.Timeout(settings.request_timeout)
    try:
        async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
            await _ensure_collection(client, base_url, collection, settings.qdrant_vector_size)
            await _ensure_payload_indexes(client, base_url, collection)
            response = await client.put(
                f"{base_url}/collections/{collection}/points",
                params={"wait": "true"},
                json={"points": [point.__dict__ for point in points]},
            )
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Qdrant returned {exc.response.status_code}: {exc.response.text[:300]}",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"Qdrant request failed: {exc}") from exc

    return len(points)


async def search_document_chunks(
    *,
    user_id: str,
    query_vector: list[float],
    limit: int = 5,
    doc_type: str | None = None,
    exclude_document_id: str | None = None,
) -> list[dict]:
    settings = get_settings()
    if not is_configured(settings.qdrant_url):
        raise HTTPException(
            status_code=503,
            detail="Qdrant is not configured. Set QDRANT_URL to Qdrant Cloud or a local Qdrant URL.",
        )
    if len(query_vector) != settings.qdrant_vector_size:
        raise HTTPException(
            status_code=400,
            detail=f"Query vector dimension {len(query_vector)} does not match configured dimension {settings.qdrant_vector_size}.",
        )

    collection = collection_name_for_user(user_id)
    base_url = settings.qdrant_url.rstrip("/")
    headers = {"Content-Type": "application/json"}
    if is_configured(settings.qdrant_api_key):
        headers["api-key"] = settings.qdrant_api_key

    must_filters = [{"key": "user_id", "match": {"value": user_id}}]
    if doc_type:
        must_filters.append({"key": "doc_type", "match": {"value": doc_type}})

    query_filter: dict[str, list[dict]] = {"must": must_filters}
    if exclude_document_id:
        query_filter["must_not"] = [{"key": "document_id", "match": {"value": exclude_document_id}}]

    payload = {
        "vector": query_vector,
        "limit": limit,
        "with_payload": True,
        "filter": query_filter,
    }

    timeout = httpx.Timeout(settings.request_timeout)
    try:
        async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
            await _ensure_payload_indexes(client, base_url, collection)
            response = await client.post(f"{base_url}/collections/{collection}/points/search", json=payload)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Qdrant returned {exc.response.status_code}: {exc.response.text[:300]}",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"Qdrant request failed: {exc}") from exc

    data = response.json()
    result = data.get("result", [])
    return result if isinstance(result, list) else []


async def _ensure_collection(client: httpx.AsyncClient, base_url: str, collection: str, vector_size: int) -> None:
    response = await client.get(f"{base_url}/collections/{collection}")
    if response.status_code == 200:
        return
    if response.status_code != 404:
        response.raise_for_status()

    create_response = await client.put(
        f"{base_url}/collections/{collection}",
        json={"vectors": {"size": vector_size, "distance": "Cosine"}},
    )
    create_response.raise_for_status()


async def _ensure_payload_indexes(client: httpx.AsyncClient, base_url: str, collection: str) -> None:
    """Create indexes required by Qdrant payload filters (idempotent)."""
    if collection in _PAYLOAD_INDEX_READY:
        return
    for field_name in ("user_id", "document_id", "doc_type"):
        response = await client.put(
            f"{base_url}/collections/{collection}/index",
            params={"wait": "true"},
            json={"field_name": field_name, "field_schema": "keyword"},
        )
        response.raise_for_status()
    _PAYLOAD_INDEX_READY.add(collection)
