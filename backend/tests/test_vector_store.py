import asyncio
import httpx

from app.rag import vector_store
from app.config import get_settings
from app.ingestion.chunker import TextChunk
from app.rag.vector_store import collection_name_for_user, search_document_chunks, upsert_document_chunks


class FakeAsyncClient:
    instances = []

    def __init__(self, *args, **kwargs):
        self.headers = kwargs.get("headers", {})
        self.requests = []
        FakeAsyncClient.instances.append(self)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get(self, url):
        self.requests.append(("GET", url, None))
        return httpx.Response(404, request=httpx.Request("GET", url))

    async def put(self, url, params=None, json=None):
        self.requests.append(("PUT", url, {"params": params, "json": json}))
        return httpx.Response(200, json={"result": True}, request=httpx.Request("PUT", url))

    async def post(self, url, json=None):
        self.requests.append(("POST", url, {"json": json}))
        return httpx.Response(
            200,
            json={"result": [{"score": 0.9, "payload": {"text": "hello"}}]},
            request=httpx.Request("POST", url),
        )


def test_collection_name_for_user_sanitizes_user_id(monkeypatch):
    monkeypatch.setenv("QDRANT_COLLECTION_PREFIX", "node_agent")
    get_settings.cache_clear()
    vector_store._PAYLOAD_INDEX_READY.clear()

    assert collection_name_for_user("User 123@example.com") == "node_agent_user_123_example_com"


def test_upsert_document_chunks_creates_collection_and_points(monkeypatch):
    monkeypatch.setenv("QDRANT_URL", "http://qdrant.local")
    monkeypatch.setenv("QDRANT_API_KEY", "secret")
    get_settings.cache_clear()
    vector_store._PAYLOAD_INDEX_READY.clear()
    FakeAsyncClient.instances = []
    monkeypatch.setattr("app.rag.vector_store.httpx.AsyncClient", FakeAsyncClient)

    count = asyncio.run(
        upsert_document_chunks(
            user_id="user-1",
            document_id="doc-1",
            filename="chat.txt",
            doc_type="whatsapp_export",
            chunks=[TextChunk(index=0, text="hello")],
            embeddings=[[0.0] * 384],
        )
    )

    assert count == 1
    client = FakeAsyncClient.instances[0]
    assert client.headers["api-key"] == "secret"
    methods = [request[0] for request in client.requests]
    assert methods == ["GET", "PUT", "PUT", "PUT", "PUT", "PUT"]
    index_requests = client.requests[2:5]
    assert [request[2]["json"]["field_name"] for request in index_requests] == ["user_id", "document_id", "doc_type"]
    upsert_payload = client.requests[-1][2]["json"]
    assert upsert_payload["points"][0]["payload"]["user_id"] == "user-1"
    assert len(upsert_payload["points"][0]["vector"]) == 384


def test_search_document_chunks_uses_user_scoped_filter(monkeypatch):
    monkeypatch.setenv("QDRANT_URL", "http://qdrant.local")
    get_settings.cache_clear()
    vector_store._PAYLOAD_INDEX_READY.clear()
    FakeAsyncClient.instances = []
    monkeypatch.setattr("app.rag.vector_store.httpx.AsyncClient", FakeAsyncClient)

    results = asyncio.run(
        search_document_chunks(
            user_id="user-1",
            query_vector=[0.0] * 384,
            limit=3,
            doc_type="whatsapp_export",
        )
    )

    assert results[0]["payload"]["text"] == "hello"
    client = FakeAsyncClient.instances[0]
    assert [request[2]["json"]["field_name"] for request in client.requests[:3]] == ["user_id", "document_id", "doc_type"]
    method, url, body = client.requests[3]
    assert method == "POST"
    assert url == "http://qdrant.local/collections/node_agent_user-1/points/search"
    assert body["json"]["limit"] == 3
    assert len(body["json"]["vector"]) == 384
    assert body["json"]["filter"]["must"] == [
        {"key": "user_id", "match": {"value": "user-1"}},
        {"key": "doc_type", "match": {"value": "whatsapp_export"}},
    ]
