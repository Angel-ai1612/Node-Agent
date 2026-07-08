# Lessons — Node-Agent MVP build

## Sandbox network restrictions
The build sandbox only allows egress to package registries (PyPI, npm, GitHub).
`api.groq.com`, `api.anthropic.com` (outbound), and other LLM provider APIs are
NOT reachable from inside the sandbox. Live LLM calls cannot be verified here —
only code structure, imports, and schema validation. Real verification happens
after deployment or on the user's local machine.

## API key hygiene
User pasted Groq API key directly in chat twice. Both times flagged immediately
and instructed to rotate. Never store user-provided keys in any output file —
only use as ephemeral env vars for the current sandbox session, and always
recommend rotation afterward since chat history may persist.

## MVP scope cuts from full production codebase
To reach a zero-cost deployable MVP from the 5-phase production build:
- Removed: Qdrant (vector DB), embeddings sidecar, Celery, Redis, Gmail polling,
  overdue cron, rate-limit middleware.
- Replaced: Anthropic -> Groq for all 4 LLM-calling nodes. Keep `GROQ_MODEL`
  on a currently supported Groq production model; `llama3-70b-8192` is
  decommissioned and returns `model_decommissioned`.
  (classifier, extractor, planner, summariser).
- Replaced: Qdrant vector search → Supabase full-text query (last N indexed
  documents by user, simple recency-based retrieval — no embeddings needed).
- Kept: FastAPI, Supabase (auth+db+storage), Next.js frontend, LangGraph graph
  structure, invoice PDF generation, WhatsApp wa.me links, all CRUD routers.
- Async sidecar HTTP calls → removed; agent runs synchronously in a thread pool
  via run_in_executor to avoid blocking the event loop.

## Verification checklist for future LLM-provider swaps
1. grep -rIl for old provider name across backend/app/ (catches comments too)
2. Check routers/billing.py and any usage-tracking code for Redis dependencies
   if Celery/Redis is also being removed
3. Verify app.openapi()['paths'] (not app.routes directly — _IncludedRouter
   objects don't expose .path until OpenAPI schema is built)
4. pip install with --ignore-installed PyJWT (debian-installed package conflicts
   with python-jose's PyJWT pin)
