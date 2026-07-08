# Node-Agent

> An AI operations desk for freelancers: upload client conversations and project documents, then let the agent organize clients, projects, invoices, deliverables, and searchable business memory.

Node-Agent is a full-stack MVP for turning scattered freelance work artifacts into a structured operating system. It combines a Next.js workspace, a FastAPI backend, Supabase, Qdrant vector search, a local embeddings sidecar, and Groq-powered agent workflows.

[![Frontend](https://img.shields.io/badge/Frontend-Next.js_14-111111?style=flat-square)](frontend/package.json)
[![Backend](https://img.shields.io/badge/Backend-FastAPI-111111?style=flat-square)](backend/app/main.py)
[![Database](https://img.shields.io/badge/Database-Supabase-111111?style=flat-square)](db/schema.sql)
[![Vector Search](https://img.shields.io/badge/Vector-Qdrant-111111?style=flat-square)](backend/app/rag/vector_store.py)
[![LLM](https://img.shields.io/badge/LLM-Groq-111111?style=flat-square)](backend/app/agent/llm.py)

## What It Does

Node-Agent helps an Indian freelancer or small agency move from unstructured client communication to an organized workspace.

- Upload WhatsApp `.txt` exports and client PDFs.
- Parse, chunk, embed, and index documents for semantic retrieval.
- Extract clients, projects, deliverables, invoices, and useful notes.
- Ask questions across indexed documents with RAG chat.
- Track active projects, overdue invoices, outstanding revenue, and client revenue.
- Generate and manage invoice records with GST-aware fields.
- Connect optional Google and Razorpay integrations when credentials are configured.

## Product Surface

| Area | Purpose |
| --- | --- |
| Dashboard | Upload documents, monitor indexing, and trigger agent runs. |
| Ask | Chat over uploaded documents through WebSocket streaming. |
| Clients | Browse extracted client records and project history. |
| Projects | Inspect budgets, statuses, due dates, and deliverables. |
| Invoices | Track draft, sent, paid, and overdue invoices. |
| Analytics | View outstanding revenue, collections, client rankings, and activity. |
| Settings | Manage plan state and optional integrations. |

## Architecture

```text
frontend/                  Next.js 14 app, Supabase auth, dashboard UI
backend/                   FastAPI API, agent routes, ingestion, billing, RAG
embeddings/                FastAPI sidecar for sentence-transformer embeddings
db/schema.sql              Supabase schema for users, docs, clients, projects
docs/                      Local setup and deployment handoff notes
start-local.ps1            Windows local launcher for all dev services
stop-local.ps1             Stops only services launched by start-local.ps1
```

```text
User upload
  -> FastAPI document router
  -> PDF / WhatsApp parser
  -> text chunker
  -> embeddings sidecar
  -> Qdrant vector index
  -> Supabase document record
  -> LangGraph agent
  -> clients / projects / invoices / memories
  -> Next.js dashboard and chat
```

## Tech Stack

| Layer | Tools |
| --- | --- |
| Frontend | Next.js 14, React 18, Supabase SSR, lucide-react |
| Backend | FastAPI, Pydantic Settings, Supabase Python client |
| Agent | LangGraph, Groq chat completions |
| Retrieval | Qdrant, sentence-transformers/all-MiniLM-L6-v2 |
| Documents | pdfplumber, pytesseract, Pillow |
| Invoices | ReportLab |
| Auth and data | Supabase Auth, Postgres, Storage-ready schema |
| Payments | Razorpay-ready backend routes |

## Local Setup

### Prerequisites

- Python 3.11 or 3.12
- Node.js 20 LTS and npm
- Supabase cloud project
- Qdrant Cloud project, or another reachable Qdrant instance
- Groq API key for chat and agent routes

### 1. Clone

```powershell
git clone https://github.com/Angel-ai1612/Node-Agent.git
cd Node-Agent
```

### 2. Configure Supabase

Run the SQL in [db/schema.sql](db/schema.sql) inside the Supabase SQL editor.

Then copy the backend env template:

```powershell
Copy-Item .env.example backend/.env
```

Fill in at least:

```text
SUPABASE_URL=
SUPABASE_SERVICE_KEY=
SUPABASE_ANON_KEY=
SUPABASE_JWT_SECRET=
SECRET_KEY=
EMBEDDINGS_SERVICE_URL=http://localhost:8001
QDRANT_URL=
QDRANT_API_KEY=
QDRANT_VECTOR_SIZE=384
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-120b
```

Never place `SUPABASE_SERVICE_KEY`, `SUPABASE_JWT_SECRET`, Qdrant keys, LLM keys, Google secrets, or Razorpay secrets in frontend environment files.

### 3. Configure Frontend

```powershell
cd frontend
npm install
Copy-Item .env.local.example .env.local
```

Set:

```text
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_ANON_KEY=
NEXT_PUBLIC_BACKEND_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000
```

### 4. Install Python Services

From the repo root:

```powershell
cd embeddings
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

```powershell
cd ..\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 5. Start Everything

From the repo root:

```powershell
.\start-local.ps1
```

If PowerShell blocks local scripts:

```powershell
powershell -ExecutionPolicy Bypass -File .\start-local.ps1
```

The launcher starts:

| Service | URL |
| --- | --- |
| Frontend | `http://localhost:3000` |
| Backend | `http://127.0.0.1:8000` |
| Embeddings | `http://127.0.0.1:8001` |

Stop local services with:

```powershell
.\stop-local.ps1
```

## Manual Development

Run each service manually when debugging individual layers.

### Embeddings

```powershell
cd embeddings
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8001
```

### Backend

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

### Frontend

```powershell
cd frontend
npm run dev
```

## Validation

Backend:

```powershell
cd backend
.\.venv\Scripts\python.exe -m compileall app tests
.\.venv\Scripts\python.exe -m pytest
```

Frontend:

```powershell
cd frontend
npm run build
```

Embeddings:

```powershell
cd embeddings
.\.venv\Scripts\python.exe -c "from fastapi.testclient import TestClient; import main; c=TestClient(main.app); print(c.get('/health').json())"
```

## Deployment

Recommended split:

- Frontend: Vercel
- Backend: Railway or another Python web service
- Embeddings: separate Python service with enough memory for PyTorch
- Database/Auth: Supabase
- Vector DB: Qdrant Cloud

Production URL rules:

- `NEXT_PUBLIC_BACKEND_URL` must use `https://`.
- `NEXT_PUBLIC_WS_URL` must use `wss://`.
- Backend `FRONTEND_URL` must match the deployed frontend origin exactly.
- Backend secrets must stay backend-only.

See [docs/deployment-checklist.md](docs/deployment-checklist.md) for the deploy checklist.

## Environment Reference

| Variable | Scope | Required For |
| --- | --- | --- |
| `SUPABASE_URL` | Backend | Database access |
| `SUPABASE_SERVICE_KEY` | Backend | Server-side Supabase writes |
| `SUPABASE_ANON_KEY` | Backend + Frontend public variant | Auth client |
| `SUPABASE_JWT_SECRET` | Backend | Token verification |
| `EMBEDDINGS_SERVICE_URL` | Backend | Document indexing |
| `QDRANT_URL` | Backend | Vector search |
| `QDRANT_API_KEY` | Backend | Qdrant Cloud |
| `GROQ_API_KEY` | Backend | Agent and chat |
| `GROQ_MODEL` | Backend | Groq model selection |
| `NEXT_PUBLIC_BACKEND_URL` | Frontend | API calls |
| `NEXT_PUBLIC_WS_URL` | Frontend | Streaming chat and agent status |

## Project Status

This is an MVP. The core local workflow is implemented: upload, parse, index, extract, chat, dashboard, and analytics. Production readiness depends on completing deployment configuration, reviewing Supabase RLS before handling real client data, and setting service-specific secrets in the correct hosting environments.

## License

No license has been declared yet. Add one before distributing or accepting external contributions.
