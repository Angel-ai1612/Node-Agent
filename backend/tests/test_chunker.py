from app.ingestion.chunker import chunk_text


def test_chunk_text_returns_non_empty_ordered_chunks():
    text = "Rohan asked for a website invoice of 15000 rupees. " * 80

    chunks = chunk_text(text, chunk_size=120, chunk_overlap=20)

    assert len(chunks) > 1
    assert [chunk.index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.text.strip() for chunk in chunks)
    assert all(len(chunk.text) <= 140 for chunk in chunks)


def test_chunk_text_ignores_empty_text():
    assert chunk_text(" \n\n ") == []
