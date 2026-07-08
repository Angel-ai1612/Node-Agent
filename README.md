<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&height=240&color=0:0a0a0a,40:1a1a2e,70:16213e,100:e8d5b0&text=Node-Agent&fontColor=f8f1e3&fontSize=52&fontAlignY=36&desc=AI-powered%20operations%20desk%20for%20freelancers&descAlignY=56&descSize=18&animation=fadeIn" alt="Node-Agent Banner" />

<br />

<a href="https://github.com/Angel-ai1612/Node-Agent">
  <img src="https://readme-typing-svg.demolab.com?font=Inter&weight=600&size=21&duration=2800&pause=800&color=E8D5B0&center=true&vCenter=true&width=940&lines=Upload+client+chats+and+project+documents;Extract+clients%2C+projects%2C+invoices%2C+and+deliverables;Ask+business+questions+over+your+indexed+memory;Run+a+freelance+business+from+one+AI+workspace" alt="Tagline Rotator" />
</a>

<br />

<!-- Badge Matrix -->
<a href="https://github.com/Angel-ai1612/Node-Agent/actions"><img src="https://img.shields.io/github/actions/workflow/status/Angel-ai1612/Node-Agent/ci.yml?style=for-the-badge&logo=githubactions&logoColor=white&label=CI&color=1a1a2e" alt="CI" /></a>
<a href="frontend/package.json"><img src="https://img.shields.io/badge/Next.js_14-000000?style=for-the-badge&logo=nextdotjs&logoColor=white" alt="Next.js 14" /></a>
<a href="backend/app/main.py"><img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI" /></a>
<a href="db/schema.sql"><img src="https://img.shields.io/badge/Supabase-3FCF8E?style=for-the-badge&logo=supabase&logoColor=111111" alt="Supabase" /></a>
<a href="backend/app/rag/vector_store.py"><img src="https://img.shields.io/badge/Qdrant-DC244C?style=for-the-badge&logo=qdrant&logoColor=white" alt="Qdrant" /></a>
<a href="backend/app/agent/llm.py"><img src="https://img.shields.io/badge/Groq-F55036?style=for-the-badge&logo=groq&logoColor=white" alt="Groq" /></a>

<a href="https://github.com/Angel-ai1612/Node-Agent/stargazers"><img src="https://img.shields.io/github/stars/Angel-ai1612/Node-Agent?style=for-the-badge&logo=github&logoColor=white&color=e8d5b0&label=Stars" alt="Stars" /></a>
<a href="https://github.com/Angel-ai1612/Node-Agent/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-0a0a0a?style=for-the-badge&logo=opensourceinitiative&logoColor=white" alt="License" /></a>
<a href="frontend/package.json"><img src="https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white" alt="TypeScript" /></a>
<a href="backend/requirements.txt"><img src="https://img.shields.io/badge/Python_3.11-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11" /></a>
<a href="https://langchain-ai.github.io/langgraph/"><img src="https://img.shields.io/badge/LangGraph-1C3C3C?style=for-the-badge&logo=langchain&logoColor=white" alt="LangGraph" /></a>
<a href="embeddings/main.py"><img src="https://img.shields.io/badge/Sentence_Transformers-FF6F00?style=for-the-badge&logo=huggingface&logoColor=white" alt="Sentence Transformers" /></a>

<br />
<br />

**Node-Agent** turns messy freelance communication into a structured business command center.

</div>

<br />

---

## 🧭 Table of Contents

<div align="center">

[📸 Showcase](#-cinematic-showcase) · [🎴 Features](#-features) · [🧬 Architecture](#-architecture) · [⚡ Tech Stack](#-powered-by) · [🚀 Quickstart](#-one-click-local-orchestration) · [🗺️ Roadmap](#-roadmap) · [🤝 Contributing](#-contributing) · [📄 License](#-license)

</div>

---

<a id="cinematic-showcase"></a>

## 📸 Cinematic Showcase

<div align="center">
  <table>
    <tr>
      <td width="50%" align="center">
        <br />
        <img src="https://capsule-render.vercel.app/api?type=rect&height=180&color=0:1a1a2e,100:0a0a0a&text=Dashboard&fontColor=e8d5b0&fontSize=28&animation=twinkling" alt="Dashboard Preview" width="90%" />
        <br />
        <sub><strong>Upload, index, and manage documents at a glance</strong></sub>
        <br />
        <a href="frontend/app/dashboard/page.tsx"><code>frontend/app/dashboard/page.tsx</code></a>
      </td>
      <td width="50%" align="center">
        <br />
        <img src="https://capsule-render.vercel.app/api?type=rect&height=180&color=0:16213e,100:0a0a0a&text=AI+Chat&fontColor=e8d5b0&fontSize=28&animation=twinkling" alt="Chat Preview" width="90%" />
        <br />
        <sub><strong>Stream answers over indexed business memory</strong></sub>
        <br />
        <a href="frontend/app/chat/page.tsx"><code>frontend/app/chat/page.tsx</code></a>
      </td>
    </tr>
    <tr>
      <td width="50%" align="center">
        <br />
        <img src="https://capsule-render.vercel.app/api?type=rect&height=160&color=0:0a0a0a,100:1a1a2e&text=Clients+%26+Projects&fontColor=e8d5b0&fontSize=24&animation=twinkling" alt="Clients Preview" width="90%" />
        <br />
        <sub><strong>Browse extracted profiles, budgets, and timelines</strong></sub>
        <br />
        <a href="frontend/app/clients/page.tsx"><code>frontend/app/clients/page.tsx</code></a> · <a href="frontend/app/projects/page.tsx"><code>projects</code></a>
      </td>
      <td width="50%" align="center">
        <br />
        <img src="https://capsule-render.vercel.app/api?type=rect&height=160&color=0:0a0a0a,100:16213e&text=Invoices+%26+Analytics&fontColor=e8d5b0&fontSize=24&animation=twinkling" alt="Invoices Preview" width="90%" />
        <br />
        <sub><strong>Revenue, collections, and client rankings</strong></sub>
        <br />
        <a href="frontend/app/invoices/page.tsx"><code>frontend/app/invoices/page.tsx</code></a> · <a href="frontend/app/analytics/page.tsx"><code>analytics</code></a>
      </td>
    </tr>
  </table>
</div>

<br />

---

<a id="features"></a>

## 🎴 Features

> **Designed for** freelancers, small agencies, and operators who want AI extraction backed by a real database dashboard.

<div align="center">
  <table>
    <tr>
      <td align="center" width="33%">
        <h3>📄 Document Ingestion</h3>
        <p>Upload WhatsApp <code>.txt</code> exports and PDFs — parse, chunk, embed, and index them.</p>
      </td>
      <td align="center" width="33%">
        <h3>🔍 Business Extraction</h3>
        <p>Extract clients, projects, deliverables, notes, invoice candidates, and memory.</p>
      </td>
      <td align="center" width="33%">
        <h3>💬 RAG Chat</h3>
        <p>Natural language Q&A over your indexed documents with streaming responses.</p>
      </td>
    </tr>
    <tr>
      <td align="center" width="33%">
        <h3>📊 Operations Dashboard</h3>
        <p>Browse clients, active projects, overdue invoices, collections & revenue summaries.</p>
      </td>
      <td align="center" width="33%">
        <h3>🧠 Agent Workflow</h3>
        <p>LangGraph coordinates classification, extraction, planning, and persistence.</p>
      </td>
      <td align="center" width="33%">
        <h3>🏭 Production Stack</h3>
        <p>Next.js · FastAPI · Supabase · Qdrant · Groq · Dedicated embeddings service.</p>
      </td>
    </tr>
  </table>
</div>

<br />

---

<a id="architecture"></a>

## 🧬 Architectural Blueprint

```mermaid
flowchart TB
    subgraph Client["🖥️ Frontend (Next.js)"]
        A["Upload WhatsApp/PDF"]
        B["Dashboard UI"]
        C["RAG Chat UI"]
    end

    subgraph API["⚙️ Backend (FastAPI)"]
        D["Ingestion Pipeline"]
        E["LangGraph Agent"]
        F["Analytics & Billing"]
    end

    subgraph Vector["🧠 Embeddings Service"]
        G["Sentence Transformers"]
    end

    subgraph Storage["🗄️ Data Layer"]
        H[("Supabase\n(Postgres + Auth)")]
        I[("Qdrant\n(Vector Store)")]
    end

    subgraph LLM["🌐 LLM Provider"]
        J["Groq API"]
    end

    A -->|Upload| D
    D -->|Chunk text| G
    G -->|Embeddings| I
    D -->|Document record| H
    D -->|Trigger| E
    E -->|Query| J
    E -->|Read/Write| H
    E -->|Semantic search| I
    H -->|Data| B
    H -->|Data| F
    I -->|Context| C
    J -->|Stream| C
```

<br />

---

<a id="powered-by"></a>

## ⚡ Powered By

<div align="center">

| Layer | Technology | Badge |
| :--- | :--- | :--- |
| **Frontend** | [Next.js 14](https://nextjs.org/) · [React 18](https://react.dev/) · [Supabase SSR](https://supabase.com/docs/guides/auth/server-side/nextjs) · [lucide-react](https://lucide.dev/) · [Tailwind CSS](https://tailwindcss.com/) | <a href="frontend/package.json"><img src="https://img.shields.io/badge/Next.js_14-000000?style=flat-square&logo=nextdotjs&logoColor=white" /></a> |
| **Backend API** | [FastAPI](https://fastapi.tiangolo.com/) · [Pydantic Settings](https://docs.pydantic.dev/latest/concepts/pydantic_settings/) · [Supabase Python](https://supabase.com/docs/reference/python/introduction) · [ReportLab](https://www.reportlab.com/dev/docs/) | <a href="backend/app/main.py"><img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" /></a> |
| **AI Agent** | [LangGraph](https://langchain-ai.github.io/langgraph/) · [Groq](https://console.groq.com/docs/overview) | <a href="backend/app/agent/llm.py"><img src="https://img.shields.io/badge/LangGraph-1C3C3C?style=flat-square&logo=langchain&logoColor=white" /></a> |
| **Vector Store** | [Qdrant](https://qdrant.tech/documentation/) · [sentence-transformers](https://www.sbert.net/) · [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | <a href="embeddings/main.py"><img src="https://img.shields.io/badge/Qdrant-DC244C?style=flat-square&logo=qdrant&logoColor=white" /></a> |
| **Document Processing** | [pdfplumber](https://github.com/jsvine/pdfplumber) · [pytesseract](https://github.com/madmaze/pytesseract) · [Pillow](https://python-pillow.org/) | <a href="backend/requirements.txt"><img src="https://img.shields.io/badge/Python_3.11-3776AB?style=flat-square&logo=python&logoColor=white" /></a> |
| **Database & Auth** | [Supabase](https://supabase.com/) · PostgreSQL · Row-Level Security | <a href="db/schema.sql"><img src="https://img.shields.io/badge/Supabase-3FCF8E?style=flat-square&logo=supabase&logoColor=111111" /></a> |

</div>

<br />

---

<a id="one-click-local-orchestration"></a>

## 🚀 One-Click Local Orchestration

### 1. Clone the Repository

```powershell
git clone https://github.com/Angel-ai1612/Node-Agent.git
cd Node-Agent
```

### 2. Create Supabase Tables

Run [`db/schema.sql`](db/schema.sql) inside the Supabase SQL editor.

### 3. Configure Environment

Copy the example environment file for the backend:

```powershell
Copy-Item .env.example backend/.env
```

Minimum required variables:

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

Configure the frontend:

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

### 4. Install Python Dependencies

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

### 5. Launch the Full Stack 🚀

From the repository root, start **all three services** with a single command:

```powershell
.\start-local.ps1
```

If PowerShell blocks execution:

```powershell
powershell -ExecutionPolicy Bypass -File .\start-local.ps1
```

<div align="center">

| Service | URL |
| :--- | :--- |
| 🌐 **Frontend** | `http://localhost:3000` |
| ⚙️ **Backend API** | `http://127.0.0.1:8000` |
| 🧠 **Embeddings** | `http://127.0.0.1:8001` |

</div>

### 6. Graceful Shutdown 🛑

Stop all tracked local services cleanly:

```powershell
.\stop-local.ps1
```

### Manual Startup (Alternative)

```powershell
# Terminal 1 — Embeddings
cd embeddings
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8001

# Terminal 2 — Backend
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# Terminal 3 — Frontend
cd frontend
npm run dev
```

<br />

---

## 🔐 Environment Variables Reference

| Variable | Scope | Purpose |
| :--- | :--- | :--- |
| `SUPABASE_URL` | Backend | Supabase project URL |
| `SUPABASE_SERVICE_KEY` | Backend | Server-side database writes |
| `SUPABASE_ANON_KEY` | Backend + Frontend | Auth client |
| `SUPABASE_JWT_SECRET` | Backend | Token verification |
| `EMBEDDINGS_SERVICE_URL` | Backend | Embedding request endpoint |
| `QDRANT_URL` | Backend | Vector storage cluster URL |
| `QDRANT_API_KEY` | Backend | Qdrant Cloud authentication |
| `GROQ_API_KEY` | Backend | LLM agent & chat routes |
| `GROQ_MODEL` | Backend | Model selection identifier |
| `NEXT_PUBLIC_BACKEND_URL` | Frontend | REST API base URL |
| `NEXT_PUBLIC_WS_URL` | Frontend | WebSocket stream endpoint |

<br />

---

## ✅ Validation

```powershell
# Backend
cd backend
.\.venv\Scripts\python.exe -m compileall app tests
.\.venv\Scripts\python.exe -m pytest

# Frontend
cd frontend
npm run build

# Embeddings
cd embeddings
.\.venv\Scripts\python.exe -c "from fastapi.testclient import TestClient; import main; c=TestClient(main.app); print(c.get('/health').json())"
```

---

## 🌐 Deployment

| Service | Target | Notes |
| :--- | :--- | :--- |
| Frontend | [Vercel](https://vercel.com/) | Use `https://` backend URL & `wss://` WebSocket |
| Backend | [Railway](https://railway.app/) | `uvicorn app.main:app --host 0.0.0.0 --port 8000` |
| Embeddings | Python host with ≥4GB RAM | Requires PyTorch + `all-MiniLM-L6-v2` |
| Database | [Supabase](https://supabase.com/) | Run schema & review RLS |
| Vector DB | [Qdrant Cloud](https://qdrant.tech/cloud/) | Keep vector size at `384` |

> **Production rules:** `NEXT_PUBLIC_BACKEND_URL` → `https://` · `NEXT_PUBLIC_WS_URL` → `wss://` · Backend `FRONTEND_URL` must match origin · Never expose backend secrets via frontend env vars.

<br />

---

<a id="roadmap"></a>

## 🗺️ Roadmap

- [x] **Document Ingestion** — Upload, parse, chunk & index WhatsApp + PDFs
- [x] **Business Extraction** — Clients, projects, deliverables, invoices
- [x] **RAG Chat** — Streaming Q&A over indexed memory
- [x] **Operations Dashboard** — Clients, projects, invoices, analytics
- [x] **LangGraph Agent** — Classification, extraction, planning, persistence
- [/] **Google Integration** — Calendar & Gmail sync *(in progress)*
- [/] **Billing / Payments** — Razorpay integration *(in progress)*
- [ ] **Multi-user Workspaces** — Team collaboration & role-based access
- [ ] **Email Ingest** — Forward client emails for auto-indexing
- [ ] **Mobile Companion** — Lightweight React Native app
- [ ] **Public API** — RESTful endpoints for third-party integration

<br />

---

<a id="contributing"></a>

## 🤝 Contributing

Contributions are what make the open-source community such an amazing place. Whether it's a bug fix, a feature request, or a design improvement — we welcome it all.

1. 🍴 Fork the repository
2. 🌿 Create your feature branch (`git checkout -b feat/amazing-feature`)
3. 💾 Commit your changes (`git commit -m 'feat: add amazing feature'`)
4. 📤 Push to the branch (`git push origin feat/amazing-feature`)
5. 🎯 Open a Pull Request

Check out the [local setup guide](docs/local-setup.md) and [deployment checklist](docs/deployment-checklist.md) to get started.

<br />

---

<a id="license"></a>

## 📄 License

Distributed under the MIT License. See `LICENSE` for more information.

<br />

---

<div align="center">
  <sub>
    Built with ❤️ by the Node-Agent community ·
    <a href="https://github.com/Angel-ai1612/Node-Agent">GitHub</a> ·
    <a href="docs/deployment.md">Deployment Notes</a> ·
    <a href="db/schema.sql">Schema</a>
  </sub>
  <br /><br />
  <img src="https://capsule-render.vercel.app/api?type=waving&height=120&section=footer&color=0:e8d5b0,50:16213e,100:0a0a0a" alt="Footer Wave" />
</div>
