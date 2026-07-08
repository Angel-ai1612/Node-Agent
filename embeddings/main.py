"""Local embeddings sidecar for all-MiniLM-L6-v2."""

from __future__ import annotations

import asyncio
import logging
from functools import lru_cache

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sentence_transformers import SentenceTransformer

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIMENSION = 384
logger = logging.getLogger("embeddings")

app = FastAPI(title="Node-Agent Embeddings", version="0.1.0")


class EmbedRequest(BaseModel):
    texts: list[str] = Field(default_factory=list)


@lru_cache(maxsize=None)
def get_model() -> SentenceTransformer:
    return SentenceTransformer(MODEL_NAME)


@app.on_event("startup")
async def warmup_model() -> None:
    try:
        await asyncio.to_thread(get_model)
        logger.info("Embedding model warmed up: %s", MODEL_NAME)
    except Exception as exc:
        logger.warning("Embedding model warmup failed: %s", exc)


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "node-agent-embeddings",
        "model": MODEL_NAME,
        "dimension": EMBEDDING_DIMENSION,
    }


@app.post("/embed")
def embed(request: EmbedRequest) -> dict:
    texts = [text.strip() for text in request.texts if text and text.strip()]
    if not texts:
        raise HTTPException(status_code=400, detail="texts must contain at least one non-empty string")

    try:
        vectors = get_model().encode(texts, normalize_embeddings=True)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Embedding model is not available yet. Check internet access for the first model download or pre-populate the Hugging Face cache. Root cause: {exc}",
        ) from exc

    embeddings = vectors.tolist()
    for vector in embeddings:
        if len(vector) != EMBEDDING_DIMENSION:
            raise HTTPException(
                status_code=500,
                detail=f"Model returned dimension {len(vector)}; expected {EMBEDDING_DIMENSION}",
            )
    return {"model": MODEL_NAME, "dimension": EMBEDDING_DIMENSION, "embeddings": embeddings}
