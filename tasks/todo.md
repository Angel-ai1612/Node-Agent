# Node-Agent MVP — Build Plan & Review

## Goal
Convert the 5-phase production codebase into a deployable, zero-cost MVP
for Hykr Studio evaluation. Real persistence, real AI, real multi-user auth.

## Plan
- [x] Swap Anthropic -> Groq across all 4 LLM nodes
- [x] Replace Qdrant vector search → Supabase full-text recency search
- [x] Remove embeddings sidecar, Celery, Redis, Gmail polling, overdue cron
- [x] Rewrite agent graph as fully synchronous (thread-pool execution)
- [x] Fix billing.py usage tracking (was Redis-based → now Supabase queries)
- [x] Update Dockerfile, docker-compose, railway.toml for single-service deploy
- [x] Update .env.example with only required vars (Groq + Supabase)
- [x] Rewrite deployment guide for 3-service zero-cost stack
- [x] Verify all imports resolve cleanly
- [x] Verify all 29 API routes register via app.openapi()['paths']
- [x] Verify Pydantic schemas + prompt formatting
- [ ] Live Groq API test — BLOCKED by sandbox network egress (not reachable
      from here). User must verify locally or post-deployment.
- [x] Build Clients page (frontend/app/clients/page.tsx) — was missing,
      empty directory only, likely lost in earlier container reset
- [x] Build Projects page (frontend/app/projects/page.tsx) — same as above,
      includes deliverable status cycling (pending -> in_progress -> done)
- [x] Add tsconfig.json — was completely missing, the `@/` path alias was
      unresolvable, every page importing lib/supabase or lib/api would
      have failed to build
- [x] Fix middleware.ts — implicit `any` TS errors on cookie handler params,
      and protected-route matcher only covered /dashboard (now covers all
      authenticated pages: clients, projects, invoices, chat, analytics,
      settings, onboarding)
- [x] Fix lib/supabase-server.ts — same implicit `any` TS errors
- [x] Fix invoices/page.tsx — invalid CSS value `900px` (not a string),
      would have crashed at runtime
- [x] Fix lib/api.ts — uploadDocument() return type referenced removed
      `chunks_stored` field from old Qdrant pipeline
- [x] Add nav links to dashboard page (previously had none)
- [x] Full production build verified: `npm run build` succeeds, all 11
      routes compile + type-check + prerender

## What's in this MVP

| Layer       | Tech                          | Cost |
|-------------|-------------------------------|------|
| Frontend    | Next.js 14 → Vercel            | ₹0   |
| Backend     | FastAPI → Railway               | ₹0   |
| Database    | Supabase PostgreSQL + Auth + Storage | ₹0 |
| LLM         | Groq (Llama 3 70B)              | ₹0 (free tier) |
| Search      | Supabase full-text (no vector DB) | ₹0 |

## Core flow (end to end)
1. User signs up (Supabase Auth) → real account, real session
2. Uploads WhatsApp export or PDF brief → stored in Supabase `documents` table
3. Clicks "Run Agent" → LangGraph pipeline runs synchronously:
   classifier → memory_retriever → extractor → planner → tool_executor → summariser
4. Tools write real rows: `clients`, `projects`, `deliverables`, `invoices`
5. Invoice PDF generated via ReportLab, uploaded to Supabase Storage
6. WhatsApp follow-up link generated (wa.me deep link)
7. All data persists — refresh, log out, log back in: still there
8. Chat tab: RAG over user's own documents via Supabase full-text + Groq

## Review — what changed vs. production codebase
- 4 services removed (Qdrant, embeddings sidecar, Redis, Celery) — all
  Phase 4+ infra that isn't needed for an MVP demo
- 1 LLM provider swapped (Anthropic → Groq) — zero cost vs. paid API
- Vector search → full-text search — works fine at MVP scale (single-digit
  documents per user), can be upgraded to Qdrant later without touching
  callers (retrieve_context() is the single abstraction point)
- Everything else (auth, CRUD, invoice generation, WhatsApp links, agent
  graph structure) is unchanged from the production design

## Known limitations (be upfront with Hykr about these)
- No Gmail auto-polling (Phase 4 feature, cut for MVP)
- No automatic overdue invoice detection cron (manual status update works)
- No rate limiting (fine for single-user demo, needed before public launch)
- Memory retrieval is recency-based, not semantic — works because MVP users
  have few documents; semantic search (Qdrant) is the natural Phase 2 upgrade
