<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&height=220&color=0:111111,45:2f2a21,100:e8d5b0&text=Node-Agent&fontColor=f8f1e3&fontSize=58&fontAlignY=38&desc=AI%20operations%20desk%20for%20freelancers&descAlignY=58&animation=fadeIn" alt="Node-Agent animated header" />

<a href="https://github.com/Angel-ai1612/Node-Agent">
  <img src="https://readme-typing-svg.demolab.com?font=Inter&weight=600&size=22&duration=2600&pause=750&color=E8D5B0&center=true&vCenter=true&width=900&lines=Upload+client+chats+and+project+documents;Extract+clients%2C+projects%2C+invoices%2C+and+deliverables;Ask+business+questions+over+your+indexed+memory;Run+a+freelance+business+from+one+AI+workspace" alt="Animated product summary" />
</a>

<br />

<a href="frontend/package.json"><img src="https://img.shields.io/badge/Next.js-14-111111?style=for-the-badge&logo=nextdotjs&logoColor=white" alt="Next.js" /></a>
<a href="backend/app/main.py"><img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" /></a>
<a href="db/schema.sql"><img src="https://img.shields.io/badge/Supabase-Database-3FCF8E?style=for-the-badge&logo=supabase&logoColor=111111" alt="Supabase" /></a>
<a href="backend/app/rag/vector_store.py"><img src="https://img.shields.io/badge/Qdrant-Vector_Search-DC244C?style=for-the-badge" alt="Qdrant" /></a>
<a href="backend/app/agent/llm.py"><img src="https://img.shields.io/badge/Groq-LLM-F55036?style=for-the-badge" alt="Groq" /></a>

<br />
<br />

<a href="#product">Product</a>
<span> - </span>
<a href="#experience">Experience</a>
<span> - </span>
<a href="#architecture">Architecture</a>
<span> - </span>
<a href="#quickstart">Quickstart</a>
<span> - </span>
<a href="#validation">Validation</a>
<span> - </span>
<a href="#deployment">Deployment</a>

<br />
<br />

<strong>Node-Agent turns messy freelance communication into a structured business command center.</strong>

</div>

---

<a id="product"></a>

## Product

Node-Agent is a full-stack MVP for freelancers and small agencies. Upload WhatsApp exports or project PDFs, index them into searchable memory, and let an AI agent organize the business entities that usually stay buried in chats: clients, projects, deliverables, invoices, dates, budgets, and follow-ups.

<table>
  <tr>
    <td width="50%">
      <h3>Designed For</h3>
      <ul>
        <li>Freelancers managing client work through WhatsApp and PDFs</li>
        <li>Small agencies that need lightweight client/project operations</li>
        <li>Operators who want AI extraction plus a real database-backed dashboard</li>
      </ul>
    </td>
    <td width="50%">
      <h3>Core Promise</h3>
      <ul>
        <li>One place for documents, client intelligence, invoices, and Q&A</li>
        <li>Backend-owned parsing, indexing, and agent execution</li>
        <li>Readable local setup and deploy-ready service boundaries</li>
      </ul>
    </td>
  </tr>
</table>

## Highlights

<table>
  <tr>
    <td><strong>Document ingestion</strong><br />Upload WhatsApp <code>.txt</code> exports and PDFs, then parse, chunk, embed, and index them.</td>
    <td><strong>Business extraction</strong><br />Extract clients, projects, deliverables, notes, invoice candidates, and useful memory.</td>
  </tr>
  <tr>
    <td><strong>RAG chat</strong><br />Ask questions over indexed business documents through streaming chat.</td>
    <td><strong>Operations dashboard</strong><br />Browse clients, active projects, overdue invoices, collections, and revenue summaries.</td>
  </tr>
  <tr>
    <td><strong>Agent workflow</strong><br />LangGraph coordinates document classification, extraction, planning, and persistence.</td>
    <td><strong>Production-shaped stack</strong><br />Next.js, FastAPI, Supabase, Qdrant, Groq, and a separate embeddings service.</td>
  </tr>
</table>

<a id="experience"></a>

## Experience

| Screen | What It Does | Code |
| --- | --- | --- |
| Dashboard | Upload documents, watch indexing, and start agent runs. | [frontend/app/dashboard/page.tsx](frontend/app/dashboard/page.tsx) |
| Ask | Stream answers over indexed client/project documents. | [frontend/app/chat/page.tsx](frontend/app/chat/page.tsx) |
| Clients | Browse extracted client profiles and project context. | [frontend/app/clients/page.tsx](frontend/app/clients/page.tsx) |
| Projects | Track status, budget, dates, and deliverables. | [frontend/app/projects/page.tsx](frontend/app/projects/page.tsx) |
| Invoices | Manage invoice state, totals, due dates, and PDF links. | [frontend/app/invoices/page.tsx](frontend/app/invoices/page.tsx) |
| Analytics | See outstanding revenue, collections, client rankings, and activity. | [frontend/app/analytics/page.tsx](frontend/app/analytics/page.tsx) |
| Settings | Handle plans and optional integrations. | [frontend/app/settings/page.tsx](frontend/app/settings/page.tsx) |

## Workflow

```mermaid
flowchart LR
    A["Upload WhatsApp export or PDF"] --> B["Parse raw content"]
    B --> C["Chunk document text"]
    C --> D["Create embeddings"]
    D --> E["Index vectors in Qdrant"]
    E --> F["Persist document in Supabase"]
    F --> G["Run LangGraph agent"]
    G --> H["Extract clients, projects, invoices"]
    H --> I["Dashboard + RAG chat"]
```

<a id="architecture"></a>

## Architecture

```text
Node-Agent
|-- frontend/       Next.js 14 app, Supabase auth, dashboard UI
|-- backend/        FastAPI API, ingestion, RAG, agent, billing, analytics
|-- embeddings/     FastAPI sidecar for sentence-transformer embeddings
|-- db/             Supabase schema
|-- docs/           Setup and deployment guides
|-- start-local.ps1 Windows launcher for local services
`-- stop-local.ps1  Stops only tracked local services
```

| Layer | Tools |
| --- | --- |
| Frontend | [Next.js 14](https://nextjs.org/), [React](https://react.dev/), [Supabase SSR](https://supabase.com/docs/guides/auth/server-side/nextjs), [lucide-react](https://lucide.dev/) |
| Backend | [FastAPI](https://fastapi.tiangolo.com/), [Pydantic Settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/), [Supabase Python](https://supabase.com/docs/reference/python/introduction) |
| Agent | [LangGraph](https://langchain-ai.github.io/langgraph/), [Groq](https://console.groq.com/docs/overview) |
| Retrieval | [Qdrant](https://qdrant.tech/documentation/), [sentence-transformers](https://www.sbert.net/) |
| Documents | [pdfplumber](https://github.com/jsvine/pdfplumber), [pytesseract](https://github.com/madmaze/pytesseract), [Pillow](https://python-pillow.org/) |
| Database/Auth | [Supabase Auth](https://supabase.com/auth), Postgres, storage-ready schema |
| Invoices | [ReportLab](https://www.reportlab.com/dev/docs/) |

## Repository Links

| Resource | Link |
| --- | --- |
| Local setup guide | [docs/local-setup.md](docs/local-setup.md) |
| Deployment checklist | [docs/deployment-checklist.md](docs/deployment-checklist.md) |
| Deployment notes | [docs/deployment.md](docs/deployment.md) |
| Database schema | [db/schema.sql](db/schema.sql) |
| Backend entrypoint | [backend/app/main.py](backend/app/main.py) |
| Frontend package | [frontend/package.json](frontend/package.json) |
| Embeddings service | [embeddings/main.py](embeddings/main.py) |

<a id="quickstart"></a>

## Quickstart

### 1. Clone

```powershell
git clone https://github.com/Angel-ai1612/Node-Agent.git
cd Node-Agent
```

### 2. Create Supabase Tables

Run [db/schema.sql](db/schema.sql) inside the Supabase SQL editor.

### 3. Configure Backend

```powershell
Copy-Item .env.example backend/.env
```

Minimum useful backend values:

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

Backend-only secrets must stay out of frontend files.

### 4. Configure Frontend

```powershell
cd frontend
npm install
Copy-Item .env.local.example .env.local
```

```text
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_ANON_KEY=
NEXT_PUBLIC_BACKEND_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000
```

### 5. Install Python Services

```powershell
cd ..\embeddings
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

```powershell
cd ..\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 6. Launch Local Stack

From the repo root:

```powershell
.\start-local.ps1
```

If PowerShell blocks the script:

```powershell
powershell -ExecutionPolicy Bypass -File .\start-local.ps1
```

| Service | Local URL |
| --- | --- |
| Frontend | `http://localhost:3000` |
| Backend | `http://127.0.0.1:8000` |
| Embeddings | `http://127.0.0.1:8001` |

Stop local services:

```powershell
.\stop-local.ps1
```

## Manual Run Commands

```powershell
cd embeddings
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8001
```

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

```powershell
cd frontend
npm run dev
```

<a id="validation"></a>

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

<a id="deployment"></a>

## Deployment

| Service | Suggested Target | Notes |
| --- | --- | --- |
| Frontend | [Vercel](https://vercel.com/) | Use `https://` backend URL and `wss://` WebSocket URL. |
| Backend | [Railway](https://railway.app/) or Python web service | Start with `uvicorn app.main:app --host 0.0.0.0 --port 8000`. |
| Embeddings | Python service with enough memory | Needs PyTorch and `sentence-transformers/all-MiniLM-L6-v2`. |
| Database/Auth | [Supabase](https://supabase.com/) | Run schema and review RLS before real client data. |
| Vector DB | [Qdrant Cloud](https://qdrant.tech/cloud/) | Keep vector size at `384`. |

Production rules:

- `NEXT_PUBLIC_BACKEND_URL` must use `https://`.
- `NEXT_PUBLIC_WS_URL` must use `wss://`.
- Backend `FRONTEND_URL` must match the deployed frontend origin.
- Never expose backend secrets through frontend environment variables.

## Environment Map

| Variable | Scope | Used For |
| --- | --- | --- |
| `SUPABASE_URL` | Backend | Supabase project URL |
| `SUPABASE_SERVICE_KEY` | Backend | Server-side database writes |
| `SUPABASE_ANON_KEY` | Backend + frontend public variant | Auth client |
| `SUPABASE_JWT_SECRET` | Backend | Token verification |
| `EMBEDDINGS_SERVICE_URL` | Backend | Embedding requests |
| `QDRANT_URL` | Backend | Vector storage |
| `QDRANT_API_KEY` | Backend | Qdrant Cloud auth |
| `GROQ_API_KEY` | Backend | Agent and chat routes |
| `GROQ_MODEL` | Backend | Model selection |
| `NEXT_PUBLIC_BACKEND_URL` | Frontend | REST API |
| `NEXT_PUBLIC_WS_URL` | Frontend | WebSocket streams |

## Status

The MVP workflow is implemented: upload, parse, chunk, embed, index, extract, chat, dashboard, clients, projects, invoices, analytics, and deployment documentation. Before using with real client data, review Supabase RLS policies, set production secrets in the correct hosting services, and run the validation commands above.

## License

No license has been declared yet. Add one before distributing or accepting external contributions.

<div align="center">
  <br />
  <img src="https://capsule-render.vercel.app/api?type=waving&height=110&section=footer&color=0:e8d5b0,100:111111" alt="Footer wave" />
</div>
