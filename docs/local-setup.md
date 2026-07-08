# Local Setup Without Docker

This repo can run locally without Docker.

- Backend: FastAPI in `backend/`
- Frontend: Next.js 14 in `frontend/`
- Database/auth/storage: Supabase cloud
- Vector DB: Qdrant Cloud or a separately started local Qdrant
- Embeddings: local FastAPI sidecar in `embeddings/`
- Agent: LangGraph + Groq today; Anthropic env is documented for the Claude Phase 2 migration

## Required Local Tools

- Python 3.11 or 3.12
- Node.js 20 LTS recommended
- npm
- A Supabase cloud project
- Qdrant Cloud account, or local Qdrant later

On this Windows machine, `python` may not be on PATH. Use the venv interpreter directly after creating it.

## One-Command Local Startup

After the embeddings, backend, and frontend dependencies are installed, start all local development services from the repo root:

```powershell
.\start-local.ps1
```

If PowerShell blocks local scripts, run:

```powershell
powershell -ExecutionPolicy Bypass -File .\start-local.ps1
```

This starts:

- embeddings sidecar on `http://127.0.0.1:8001`
- backend FastAPI on `http://127.0.0.1:8000`
- frontend Next.js on `http://localhost:3000`

The script opens titled service windows, waits for the embeddings and backend health checks, checks that the frontend is listening on port `3000`, and refuses to start if ports `8001`, `8000`, or `3000` are already busy. It does not use Docker and does not print secrets.

To stop services started by the script:

```powershell
.\stop-local.ps1
```

The stop script only uses the tracked PIDs written by `start-local.ps1`. It does not blindly kill all Python or Node processes. You can also stop services by closing the three titled service windows manually.

## No-Secrets Verification

You can verify startup, compilation, frontend build, parser tests, mocked upload tests, mocked Qdrant tests, and the embeddings sidecar without real Supabase or Qdrant credentials.

- Backend startup and `/health` do not require `.env`.
- Protected backend routes require `SUPABASE_JWT_SECRET` only when a token must be verified.
- Real document upload requires Supabase, `EMBEDDINGS_SERVICE_URL`, and Qdrant because the upload flow writes a document row, embeds chunks, and upserts vectors.
- Placeholder values such as `your-project.supabase.co` and `your-qdrant-cluster-url` are treated as not configured by backend feature checks.

## Supabase

1. Create a Supabase project.
2. Run `db/schema.sql` in the Supabase SQL editor.
3. Copy these values from Supabase Project Settings > API:
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY`
   - `SUPABASE_SERVICE_KEY`
   - `SUPABASE_JWT_SECRET`
4. Never put `SUPABASE_SERVICE_KEY` or `SUPABASE_JWT_SECRET` in frontend env files.

## Qdrant

For non-Docker local setup, use Qdrant Cloud first:

```text
QDRANT_URL=https://your-qdrant-cluster-url
QDRANT_API_KEY=your-qdrant-api-key
QDRANT_VECTOR_SIZE=384
QDRANT_COLLECTION_PREFIX=node_agent
```

For a future local Qdrant process, use `QDRANT_URL=http://localhost:6333` and leave `QDRANT_API_KEY` empty.

## Embeddings Sidecar

Manual fallback if `.\start-local.ps1` fails:

```powershell
cd embeddings
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --port 8001
```

Health check:

```powershell
Invoke-RestMethod http://localhost:8001/health
```

Embedding check:

```powershell
Invoke-RestMethod http://localhost:8001/embed -Method Post -ContentType "application/json" -Body '{"texts":["Rohan asked for a website invoice of 15000 rupees"]}'
```

The first `/embed` call downloads `sentence-transformers/all-MiniLM-L6-v2`. The expected vector dimension is 384.

## Backend

Manual fallback if `.\start-local.ps1` fails:

From the repo root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item ..\.env.example .env
```

Fill in `.env`, then run:

```powershell
.\.venv\Scripts\python.exe -m compileall app tests
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Health check:

```powershell
Invoke-RestMethod http://localhost:8000/health
```

Phase 1 ingestion needs Supabase, the embeddings sidecar, and Qdrant. It does not need `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, Google, or Razorpay keys. Chat and agent routes currently require `GROQ_API_KEY`. Google and Razorpay routes require their own keys only when used.

## Frontend

Manual fallback if `.\start-local.ps1` fails:

```powershell
cd frontend
npm install
Copy-Item .env.local.example .env.local
```

Fill in:

```text
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_ANON_KEY=
NEXT_PUBLIC_BACKEND_URL=http://localhost:8000
NEXT_PUBLIC_WS_URL=ws://localhost:8000
```

Then run:

```powershell
npm run lint
npx tsc --noEmit
npm run build
npm run dev
```

Only `NEXT_PUBLIC_` variables are used in the frontend.

## OCR Note

Digital PDFs work with Python dependencies. Scanned PDFs require the Tesseract binary installed on the machine because `pytesseract` is only a Python wrapper.
