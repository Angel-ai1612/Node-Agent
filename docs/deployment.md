# Deployment Notes

Use `docs/deployment-checklist.md` as the source of truth. This file is a short handoff for future deployment work; it does not deploy anything.

## Backend

- Target: Railway or another Python web service
- Start command: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Health endpoint: `/health`
- Required secrets: `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_ANON_KEY`, `SUPABASE_JWT_SECRET`, `SECRET_KEY`
- Required Phase 1 services: `EMBEDDINGS_SERVICE_URL`, `QDRANT_URL`, `QDRANT_VECTOR_SIZE=384`
- Optional Qdrant Cloud secret: `QDRANT_API_KEY`
- Optional Phase 2/paid integrations: `GROQ_API_KEY`, `ANTHROPIC_API_KEY`, Google OAuth vars, Razorpay vars

## Frontend

- Target: Vercel
- Build command: `npm run build`
- Required public env vars: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `NEXT_PUBLIC_BACKEND_URL`, `NEXT_PUBLIC_WS_URL`
- Use `https://` for `NEXT_PUBLIC_BACKEND_URL` and `wss://` for `NEXT_PUBLIC_WS_URL` in production.

## Embeddings

- Target: a separate Python service with enough memory for PyTorch and sentence-transformers
- Start command: `uvicorn main:app --host 0.0.0.0 --port 8001`
- Health endpoint: `/health`
- Embed endpoint: `POST /embed`
- Model: `sentence-transformers/all-MiniLM-L6-v2`
- Expected dimension: 384

## Database

1. Create a Supabase project.
2. Run `db/schema.sql` in the SQL editor.
3. Keep the service role key backend-only.
4. Review RLS policies before storing real client data.

## Manual Validation Before Deploy

```powershell
cd backend
.\.venv\Scripts\python.exe -m compileall app tests
.\.venv\Scripts\python.exe -m pytest
```

```powershell
cd frontend
npm run lint
npx tsc --noEmit
npm run build
```

```powershell
cd embeddings
.\.venv\Scripts\python.exe -m compileall .
.\.venv\Scripts\python.exe -c "from fastapi.testclient import TestClient; import main; c=TestClient(main.app); print(c.get('/health').json())"
```
