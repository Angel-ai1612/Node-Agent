"""Text chunking for document ingestion."""

from __future__ import annotations

from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter


@dataclass(frozen=True)
class TextChunk:
    index: int
    text: str


def chunk_text(text: str, chunk_size: int = 900, chunk_overlap: int = 120) -> list[TextChunk]:
    """Split extracted text into non-empty chunks for embeddings."""
    cleaned = text.strip()
    if not cleaned:
        return []

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = [part.strip() for part in splitter.split_text(cleaned) if part.strip()]
    return [TextChunk(index=i, text=chunk) for i, chunk in enumerate(chunks)]
