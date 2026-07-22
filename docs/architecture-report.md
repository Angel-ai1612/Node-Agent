# Node-Agent Backend Architecture Report

## 1. Request Flow Through the Backend

### Entry Point
`backend/app/main.py` — FastAPI application with 10 routers mounted:

| Prefix | Router File | Purpose |
|--------|-------------|---------|
| `/auth` | `routers/auth.py` | JWT auth, profile, Google OAuth |
| `/documents` | `routers/documents.py` | Upload, parse, index documents |
| `/clients` | `routers/clients.py` | CRUD for client records |
| `/projects` | `routers/projects.py` | CRUD for projects + deliverables |
| `/invoices` | `routers/invoices.py` | Draft, edit, PDF, WhatsApp links |
| `/agent` | `routers/agent.py` | LangGraph agent runs + review |
| `/chat` | `routers/chat.py` | RAG Q&A over indexed docs |
| `/billing` | `routers/billing.py` | Razorpay subscriptions |
| `/analytics` | `routers/analytics.py` | Dashboard aggregates |
| `/usage` | `routers/usage.py` | Usage event counters |

### Middleware Stack (applied in order)
1. **`RequestBodyLimitMiddleware`** (`middleware/body_limit.py`) — route-aware byte limits (1MB default, 21MB upload, 256KB webhook)
2. **`CORSMiddleware`** — allows frontend origin + localhost:3000
3. **Rate limit middleware** (inline in `main.py`) — sliding-window per IP+path, 600 req/min

### Authentication
Every protected route depends on `get_current_user()` (`routers/auth.py:115`). It decodes a Supabase JWT (HS256), extracting `sub` (user_id) and `email`. Falls back to Supabase Auth API validation if local decode fails.

### Document Upload Flow
```
POST /documents/upload
  → validate file type (txt=whatsapp_export, pdf=pdf)
  → reserve_usage() via Supabase RPC (quota check)
  → INSERT into documents table (status=processing)
  → background task _process_document_upload():
      1. Parse: whatsapp_parser.parse_whatsapp_export() OR pdf_parser.parse_pdf()
      2. Chunk: ingestion.chunker.chunk_text() (LangChain RecursiveCharacterTextSplitter, 900 chars)
      3. Embed: services.embeddings_client.embed_texts() → HTTP POST to embeddings sidecar (port 8001)
      4. Index: rag.vector_store.upsert_document_chunks() → PUT to Qdrant REST API
      5. UPDATE documents SET status='indexed', raw_text=...
      6. record_usage("document_indexed")
  → WebSocket /documents/stream/{doc_id} polls progress every 1s
```

### Agent Execution Flow
```
POST /agent/run/{doc_id}
  → reserve_usage("agent_run")
  → INSERT into agent_runs (status=running)
  → run_agent() via asyncio.to_thread():
      LangGraph StateGraph (graph.py:56):
        classifier → memory_retriever → extractor → planner → tool_executor → summariser
  → UPDATE agent_runs (status=pending_review, extraction=..., confidence=...)
  → User reviews extraction on frontend
  → POST /agent/runs/{run_id}/approve:
      → build_tool_executor(allow_reviewed=True)(state)
      → Tools: create_client, create_project, create_deliverables
      → UPDATE agent_runs (status=applied, actions_taken=...)
  → POST /agent/runs/{run_id}/draft-invoice:
      → services.invoice_service.draft_invoice_for_run()
      → INSERT into invoices + invoice_items
```

### Chat/RAG Flow
```
POST /chat/
  → reserve_usage("ask")
  → embed_texts([question]) → embeddings sidecar
  → search_document_chunks() → Qdrant REST API (user-scoped, cosine similarity, top 8)
  → complete(prompt_with_context) → LLM (Groq or Anthropic)
  → Return ChatResponse(answer, sources)
```

---

## 2. Files Controlling Agent Execution

| File | Role |
|------|------|
| `agent/graph.py` | Builds LangGraph `StateGraph`, defines node wiring, `run_agent()` entry point |
| `agent/state.py` | `AgentState` TypedDict — shared state object flowing through all nodes |
| `agent/schemas.py` | `AgentRunResponse` Pydantic model for API output |
| `agent/llm.py` | Thin wrapper over `services/llm_client.py` (`call()`, `call_json()`) |
| `agent/prompts.py` | All 4 prompts: CLASSIFIER, EXTRACTOR, PLANNER, SUMMARISER |
| `agent/nodes/classifier.py` | LLM call → classifies intent (new_project / project_update / payment_discussion / unclear) |
| `agent/nodes/memory_retriever.py` | Embeds query → Qdrant search → injects past context |
| `agent/nodes/extractor.py` | LLM call → structured extraction (client, project, deliverables, confidence) |
| `agent/nodes/planner.py` | LLM call → decides tool sequence based on extraction confidence |
| `agent/nodes/summariser.py` | LLM call → human-readable summary of actions taken |
| `agent/tools/client_tools.py` | `create_client_tool()` — upsert into `clients` table |
| `agent/tools/project_tools.py` | `create_project_tool()` + `create_deliverables_tool()` |
| `agent/tools/invoice_tools.py` | `draft_invoice_tool()` + `generate_invoice_pdf_tool()` (not wired into graph MVP) |
| `agent/tools/calendar_tools.py` | `create_calendar_events_tool()` (not wired into graph MVP) |
| `agent/tools/whatsapp_tools.py` | `build_whatsapp_links_tool()` (not wired into graph MVP) |

### Graph Topology (LangGraph)
```
classifier → memory_retriever → extractor → planner → tool_executor → summariser → END
```
The `tool_executor` node is conditionally a no-op when `execute_tools=False` (used during initial extraction for review).

---

## 3. Database Tables

**Supabase PostgreSQL** — all tables in `db/schema.sql`:

| Table | Purpose | Key Columns |
|-------|---------|-------------|
| `users` | User accounts + subscription | id, email, plan, subscription_id, google_refresh_token, gstin |
| `clients` | CRM client records | id, user_id, name, company, phone, email, notes |
| `projects` | Project records | id, user_id, client_id, title, status, budget, currency |
| `deliverables` | Per-project deliverables | id, project_id, title, due_date, status, extracted_from |
| `invoices` | Invoice headers | id, user_id, client_id, project_id, invoice_number, status, subtotal, gst_*, total, pdf_url |
| `invoice_items` | Line items per invoice | id, invoice_id, description, quantity, unit_price, amount |
| `documents` | Uploaded documents | id, user_id, filename, doc_type, status, raw_text |
| `agent_runs` | Agent execution history | id, user_id, document_id, status, intent, extraction (JSONB), confidence, needs_human_review, actions_taken (JSONB), summary, error |
| `memories` | Agent memory entries | id, user_id, memory_type, content, source_doc_id |
| `chat_messages` | Chat history (future) | id, user_id, role, content, sources (JSONB) |
| `notifications` | Alert system | id, user_id, type, title, body, read, metadata (JSONB) |
| `usage_events` | Usage tracking | id, user_id, event_type, metadata (JSONB), created_at |
| `oauth_transactions` | OAuth state (security migration) | state_hash, user_id, provider, redirect_uri, expires_at |

**Qdrant** — vector storage:
- Collection per user: `node_agent_{user_id}` (384-dim, cosine)
- Payload: user_id, document_id, filename, doc_type, chunk_index, text
- Indexes on: user_id, document_id, doc_type

**Supabase Storage** — `invoices` bucket for PDF files (private, signed URLs)

---

## 4. Existing Analytics Pipeline

### Analytics Router (`routers/analytics.py`)

Four endpoints, all computing from Supabase tables in real-time:

| Endpoint | What It Computes |
|----------|-----------------|
| `GET /analytics/summary` | Full dashboard: outstanding_inr, collected_this_month, active_projects, total_clients, overdue_invoices, pending_deliverables, document counts, invoice breakdowns, revenue_total, usage counters, recent_activity (merged from usage_events + agent_runs) |
| `GET /analytics/revenue` | 12-month revenue series from paid invoices |
| `GET /analytics/invoices` | Invoice breakdown by status (count + total_inr) |
| `GET /analytics/clients` | Top 10 clients by total paid revenue |

### Usage Tracking (`services/usage.py`)

- **`record_usage()`** — fire-and-forget INSERT into `usage_events` (10 event types)
- **`reserve_usage()`** — atomic quota check via Supabase RPC `reserve_usage_quota` (before costly operations)
- **`get_usage_summary()`** — counts events for today + current month from `usage_events`
- Daily quotas per plan: upload (5/25/100), agent_run (10/50/200), ask (50/200/10000)

### Event Types Tracked
`upload`, `analyze`, `ask`, `agent_run`, `document_indexed`, `document_failed`, `review_approved`, `invoice_drafted`, `invoice_pdf_generated`, `whatsapp_link_generated`

### Where Events Are Recorded
- `documents.py` — upload, document_indexed, document_failed
- `agent.py` — agent_run (via reserve), review_approved, invoice_drafted
- `chat.py` — ask (via reserve)
- `invoices.py` — whatsapp_link_generated, invoice_pdf_generated

---

## 5. Potential Integration Points

### Currently Active
| Integration | File | Status |
|-------------|------|--------|
| Groq LLM (Llama 3.3 70B) | `services/llm_client.py` | Active |
| Anthropic (Claude 3.5 Haiku) | `services/llm_client.py` | Active (fallback) |
| Supabase (Postgres + Auth + Storage) | `database.py` | Active |
| Qdrant (vector search) | `rag/vector_store.py` | Active |
| Embeddings sidecar (all-MiniLM-L6-v2) | `embeddings/main.py` | Active |
| Razorpay (subscriptions + webhooks) | `routers/billing.py`, `services/razorpay_service.py` | Active |
| Google OAuth (Calendar) | `routers/auth.py`, `services/calendar_service.py` | Active |
| WhatsApp deep links | `services/whatsapp_service.py` | Active |
| ReportLab PDF generation | `services/invoice_generator.py` | Active |

### Available but Not Wired into Agent Graph
| Tool | File | Notes |
|------|------|-------|
| `draft_invoice_tool` | `agent/tools/invoice_tools.py` | Exists, called via REST endpoint, not in LangGraph |
| `generate_invoice_pdf_tool` | `agent/tools/invoice_tools.py` | Same as above |
| `create_calendar_events_tool` | `agent/tools/calendar_tools.py` | Requires Google OAuth, not in graph |
| `build_whatsapp_links_tool` | `agent/tools/whatsapp_tools.py` | Not in graph |
| `memories` table | `db/schema.sql:125` | Schema exists, no write path in agent |
| `chat_messages` table | `db/schema.sql:149` | Schema exists, chat endpoint doesn't persist |
| `notifications` table | `db/schema.sql:161` | Schema exists, no producer |
| `retriever.py` (Supabase FTS) | `rag/retriever.py` | MVP fallback, not used (vector_search is used) |

### Natural Extension Points
1. **Email ingestion** — `doc_type` enum already includes `email`; parser would slot into `ingestion/`
2. **Gmail auto-polling** — `gmail_history_id` column on users; `google_refresh_token` stored; needs webhook/cron
3. **Overdue invoice cron** — `notifications` table ready; needs a scheduler to check `invoices.status='sent'` past `due_date`
4. **Multi-turn chat** — `chat_messages` table ready; chat router currently stateless
5. **Memory persistence** — `memories` table ready; `memory_retriever` reads from Qdrant, could also write extracted memories back
6. **Celery/background tasks** — currently uses FastAPI `BackgroundTasks` (single-process); Celery would add reliability + retry + distributed workers
7. **Public API** — roadmap item; would need API key management + rate limiting per key

---

*Report generated from full repository read of `node-agent-mvp/`.*
