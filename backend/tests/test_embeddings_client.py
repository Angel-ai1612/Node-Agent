import asyncio
import httpx

from app.config import get_settings
from app.services.embeddings_client import embed_texts


class FakeEmbeddingClient:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, url, json):
        assert url == "http://embeddings.local/embed"
        assert json == {"texts": ["hello"]}
        return httpx.Response(
            200,
            json={"embeddings": [[0.1] * 384]},
            request=httpx.Request("POST", url),
        )


def test_embed_texts_validates_response_shape(monkeypatch):
    monkeypatch.setenv("EMBEDDINGS_SERVICE_URL", "http://embeddings.local")
    get_settings.cache_clear()
    monkeypatch.setattr("app.services.embeddings_client.httpx.AsyncClient", FakeEmbeddingClient)

    embeddings = asyncio.run(embed_texts(["hello", "  "]))

    assert len(embeddings) == 1
    assert len(embeddings[0]) == 384
