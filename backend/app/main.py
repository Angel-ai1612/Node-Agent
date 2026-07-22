"""Node-Agent MVP — FastAPI entry point."""
from __future__ import annotations
import logging
from contextlib import asynccontextmanager
from collections import defaultdict, deque
from time import monotonic
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.config import get_settings
from app.middleware.body_limit import RequestBodyLimitMiddleware
from app.routers import auth, documents, clients, projects, invoices, agent, chat, billing, analytics, usage, workflows

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("app")
settings = get_settings()
_rate_limit_hits: dict[str, deque[float]] = defaultdict(deque)

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield

app = FastAPI(title="Node-Agent MVP", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    RequestBodyLimitMiddleware,
    default_limit=settings.max_request_body_bytes,
    route_limits={
        ("POST", "/documents/upload"): settings.max_upload_body_bytes,
        ("POST", "/billing/webhook"): settings.max_webhook_body_bytes,
    },
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    limit = settings.rate_limit_per_minute
    if limit <= 0 or request.url.path == "/health":
        return await call_next(request)

    window_seconds = 60
    now = monotonic()
    client_host = request.client.host if request.client else "unknown"
    bucket_key = f"{client_host}:{request.url.path}"
    hits = _rate_limit_hits[bucket_key]
    while hits and now - hits[0] > window_seconds:
        hits.popleft()
    if len(hits) >= limit:
        return JSONResponse(
            status_code=429,
            content={"detail": "Too many requests. Please retry shortly."},
        )
    hits.append(now)
    return await call_next(request)


app.include_router(auth.router,      prefix="/auth",      tags=["auth"])
app.include_router(documents.router, prefix="/documents", tags=["documents"])
app.include_router(clients.router,   prefix="/clients",   tags=["clients"])
app.include_router(projects.router,  prefix="/projects",  tags=["projects"])
app.include_router(invoices.router,  prefix="/invoices",  tags=["invoices"])
app.include_router(agent.router,     prefix="/agent",     tags=["agent"])
app.include_router(chat.router,      prefix="/chat",      tags=["chat"])
app.include_router(billing.router,   prefix="/billing",   tags=["billing"])
app.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
app.include_router(usage.router,     prefix="/usage",     tags=["usage"])
app.include_router(workflows.router, prefix="/workflows", tags=["workflows"])

@app.get("/health")
async def health():
    return {"status":"ok","service":"node-agent-mvp","version":"0.1.0"}
