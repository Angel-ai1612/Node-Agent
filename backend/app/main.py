"""Node-Agent MVP — FastAPI entry point."""
from __future__ import annotations
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.routers import auth, documents, clients, projects, invoices, agent, chat, billing, analytics

logging.basicConfig(level=logging.INFO)
settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI):
    yield

app = FastAPI(title="Node-Agent MVP", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url, "http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)

app.include_router(auth.router,      prefix="/auth",      tags=["auth"])
app.include_router(documents.router, prefix="/documents", tags=["documents"])
app.include_router(clients.router,   prefix="/clients",   tags=["clients"])
app.include_router(projects.router,  prefix="/projects",  tags=["projects"])
app.include_router(invoices.router,  prefix="/invoices",  tags=["invoices"])
app.include_router(agent.router,     prefix="/agent",     tags=["agent"])
app.include_router(chat.router,      prefix="/chat",      tags=["chat"])
app.include_router(billing.router,   prefix="/billing",   tags=["billing"])
app.include_router(analytics.router, prefix="/analytics", tags=["analytics"])

@app.get("/health")
async def health():
    return {"status":"ok","service":"node-agent-mvp","version":"0.1.0"}
