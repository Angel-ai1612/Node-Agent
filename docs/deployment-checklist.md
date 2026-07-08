# Deployment Checklist

Do not deploy until local setup in `docs/local-setup.md` passes.

## Backend/Railway

- Start command: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Health endpoint: `/health`
- Required env vars: `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_ANON_KEY`, `SUPABASE_JWT_SECRET`, `SECRET_KEY`, `FRONTEND_URL`
- Phase 1 env vars: `EMBEDDINGS_SERVICE_URL`, `QDRANT_URL`, `QDRANT_VECTOR_SIZE=384`, `QDRANT_COLLECTION_PREFIX`
- Qdrant Cloud env var: `QDRANT_API_KEY`
- Agent/chat env vars: `GROQ_API_KEY` today; `ANTHROPIC_API_KEY` when Claude is wired in Phase 2
- Optional env vars: `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`
- CORS: set `FRONTEND_URL` to the exact Vercel URL
- Request timeout: keep `REQUEST_TIMEOUT` high enough for PDF parsing and embedding calls
- Never expose `SUPABASE_SERVICE_KEY`, `SUPABASE_JWT_SECRET`, Qdrant keys, LLM keys, Google secrets, or Razorpay secrets to the frontend

## Frontend/Vercel

- Required env vars: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_BACKEND_URL`, `NEXT_PUBLIC_WS_URL`
- Build command: `npm run build`
- `NEXT_PUBLIC_BACKEND_URL` should be the deployed backend HTTPS URL
- `NEXT_PUBLIC_WS_URL` should use `wss://` in production
- Frontend must only use `NEXT_PUBLIC_` variables

## Embeddings Service

- Start command: `uvicorn main:app --host 0.0.0.0 --port 8001`
- Health endpoint: `/health`
- Embed endpoint: `POST /embed`
- Model dependency: `sentence-transformers/all-MiniLM-L6-v2`
- Expected dimension: 384
- Memory warning: use a deployment target with enough RAM for PyTorch and sentence-transformers
- Prefer an internal/private URL for backend-to-embeddings traffic

## Qdrant

- Use Qdrant Cloud until local Docker is intentionally added
- `QDRANT_API_KEY` is required for Qdrant Cloud and optional for local Qdrant
- Keep vector size at 384 for `all-MiniLM-L6-v2`
- Collections are isolated per user with the configured prefix

## Database

- Run `db/schema.sql` in Supabase SQL editor
- Review and enable RLS policies before handling real client data
- Create the `invoices` storage bucket if invoice PDF generation is used
- Add a storage bucket for uploaded PDFs if raw file storage is added later
