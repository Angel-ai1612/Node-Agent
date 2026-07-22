-- Node-Agent Database Schema
-- Run this in Supabase SQL editor or via docker-compose local postgres init

-- Extensions
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ── Users ─────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email       TEXT UNIQUE NOT NULL,
  name        TEXT,
  business_name TEXT,
  gstin       TEXT,
  plan        TEXT DEFAULT 'starter',  -- starter | growth | agency
  created_at  TIMESTAMPTZ DEFAULT now()
);

-- ── Clients ───────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS clients (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID REFERENCES users(id) ON DELETE CASCADE,
  name        TEXT NOT NULL,
  email       TEXT,
  phone       TEXT,
  company     TEXT,
  notes       TEXT,  -- agent-generated summary
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS clients_user_id_idx ON clients(user_id);

-- ── Projects ──────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS projects (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID REFERENCES users(id) ON DELETE CASCADE,
  client_id   UUID REFERENCES clients(id),
  title       TEXT NOT NULL,
  status      TEXT DEFAULT 'active',  -- active | completed | paused | cancelled
  budget      DECIMAL(10,2),
  currency    TEXT DEFAULT 'INR',
  start_date  DATE,
  end_date    DATE,
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS projects_user_id_idx ON projects(user_id);
CREATE INDEX IF NOT EXISTS projects_client_id_idx ON projects(client_id);

-- ── Deliverables ──────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS deliverables (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  project_id      UUID REFERENCES projects(id) ON DELETE CASCADE,
  title           TEXT NOT NULL,
  description     TEXT,
  due_date        DATE,
  status          TEXT DEFAULT 'pending',  -- pending | in_progress | done
  extracted_from  TEXT,  -- source document id
  created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS deliverables_project_id_idx ON deliverables(project_id);

-- ── Invoices ──────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS invoices (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id         UUID REFERENCES users(id) ON DELETE CASCADE,
  client_id       UUID REFERENCES clients(id),
  project_id      UUID REFERENCES projects(id),
  invoice_number  TEXT UNIQUE NOT NULL,
  status          TEXT DEFAULT 'draft',  -- draft | sent | paid | cancelled | overdue
  subtotal        DECIMAL(10,2),
  gst_rate        DECIMAL(5,2) DEFAULT 18.00,
  gst_amount      DECIMAL(10,2),
  total           DECIMAL(10,2),
  due_date        DATE,
  pdf_url         TEXT,  -- private Storage object path; legacy rows may contain a URL
  razorpay_link   TEXT,
  created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS invoices_user_id_idx ON invoices(user_id);
CREATE INDEX IF NOT EXISTS invoices_client_id_idx ON invoices(client_id);
CREATE INDEX IF NOT EXISTS invoices_status_idx ON invoices(status);

-- ── Invoice Items ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS invoice_items (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  invoice_id  UUID REFERENCES invoices(id) ON DELETE CASCADE,
  description TEXT NOT NULL,
  quantity    DECIMAL(10,2) DEFAULT 1,
  unit_price  DECIMAL(10,2),
  amount      DECIMAL(10,2)
);

-- ── Documents ─────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS documents (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID REFERENCES users(id) ON DELETE CASCADE,
  filename    TEXT,
  file_url    TEXT,
  doc_type    TEXT,    -- whatsapp_export | pdf | email | manual
  status      TEXT DEFAULT 'pending',  -- pending | processing | indexed | failed
  raw_text    TEXT,   -- first 10k chars for preview
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS documents_user_id_idx ON documents(user_id);
CREATE INDEX IF NOT EXISTS documents_status_idx ON documents(status);

-- ── Agent Runs ────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS agent_runs (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       UUID REFERENCES users(id) ON DELETE CASCADE,
  document_id   UUID REFERENCES documents(id),
  status        TEXT DEFAULT 'running',  -- running | completed | failed
  actions_taken JSONB,  -- array of tool calls made
  summary       TEXT,   -- human-readable summary
  created_at    TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS agent_runs_user_id_idx ON agent_runs(user_id);
CREATE INDEX IF NOT EXISTS agent_runs_document_id_idx ON agent_runs(document_id);

-- ── Memories ──────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS memories (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       UUID REFERENCES users(id) ON DELETE CASCADE,
  memory_type   TEXT,  -- client_preference | pricing | communication_style
  content       TEXT,
  source_doc_id UUID,
  created_at    TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS memories_user_id_idx ON memories(user_id);

-- ── Phase 4 additions ─────────────────────────────────────────────────────────

-- Add Google OAuth + Gmail tracking columns to users
ALTER TABLE users
  ADD COLUMN IF NOT EXISTS google_refresh_token TEXT,
  ADD COLUMN IF NOT EXISTS gmail_history_id      TEXT,
  ADD COLUMN IF NOT EXISTS address               TEXT,
  ADD COLUMN IF NOT EXISTS city                  TEXT,
  ADD COLUMN IF NOT EXISTS state                 TEXT,
  ADD COLUMN IF NOT EXISTS pincode               TEXT,
  ADD COLUMN IF NOT EXISTS phone                 TEXT;

-- Chat history (for future multi-turn memory)
CREATE TABLE IF NOT EXISTS chat_messages (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID REFERENCES users(id) ON DELETE CASCADE,
  role        TEXT NOT NULL,  -- 'user' | 'assistant'
  content     TEXT NOT NULL,
  sources     JSONB,
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS chat_messages_user_id_idx ON chat_messages(user_id);

-- Notifications (overdue alerts, agent completions)
CREATE TABLE IF NOT EXISTS notifications (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID REFERENCES users(id) ON DELETE CASCADE,
  type        TEXT,       -- 'overdue_invoice' | 'agent_complete' | 'gmail_ingested'
  title       TEXT,
  body        TEXT,
  read        BOOLEAN DEFAULT false,
  metadata    JSONB,
  created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS notifications_user_id_idx ON notifications(user_id);
CREATE INDEX IF NOT EXISTS notifications_read_idx    ON notifications(user_id, read);

-- ── Phase 5 additions ─────────────────────────────────────────────────────────
ALTER TABLE users
  ADD COLUMN IF NOT EXISTS subscription_id     TEXT,
  ADD COLUMN IF NOT EXISTS subscription_status TEXT DEFAULT 'inactive';

CREATE INDEX IF NOT EXISTS users_subscription_id_idx ON users(subscription_id);

-- Phase 1.5 usage tracking
CREATE TABLE IF NOT EXISTS public.usage_events (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     UUID NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  event_type  TEXT NOT NULL,
  metadata    JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE public.usage_events
  DROP CONSTRAINT IF EXISTS usage_events_event_type_check;

ALTER TABLE public.usage_events
  ADD CONSTRAINT usage_events_event_type_check CHECK (event_type IN (
    'upload', 'analyze', 'ask', 'agent_run', 'document_indexed', 'document_failed',
    'review_approved', 'invoice_drafted', 'invoice_pdf_generated',
    'whatsapp_link_generated'
  ));

CREATE INDEX IF NOT EXISTS idx_usage_events_user_created
  ON public.usage_events(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_usage_events_user_type_created
  ON public.usage_events(user_id, event_type, created_at DESC);

-- Phase 2 agent run detail used by the review UI and run history.
ALTER TABLE agent_runs
  ADD COLUMN IF NOT EXISTS intent TEXT,
  ADD COLUMN IF NOT EXISTS extraction JSONB,
  ADD COLUMN IF NOT EXISTS confidence DECIMAL(4,3),
  ADD COLUMN IF NOT EXISTS needs_human_review BOOLEAN NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS error TEXT;

-- ── Workflow Analytics (Phase 6) ───────────────────────────────────────────────

-- Append-only event store for workflow (agent) execution steps.
CREATE TABLE IF NOT EXISTS workflow_events (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  workflow_type   TEXT NOT NULL DEFAULT 'agent_execution',
  execution_id    UUID NOT NULL REFERENCES agent_runs(id) ON DELETE CASCADE,
  user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  event_type      TEXT NOT NULL,    -- started | node_started | node_completed | node_failed | completed | failed | tool_executed
  event_name      TEXT,             -- node name (classifier, extractor, ...) or tool name
  payload         JSONB DEFAULT '{}',
  duration_ms     BIGINT,           -- elapsed milliseconds for node_completed / node_failed events
  created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_workflow_events_exec
  ON workflow_events(execution_id, created_at);
CREATE INDEX IF NOT EXISTS idx_workflow_events_user_time
  ON workflow_events(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_workflow_events_type_time
  ON workflow_events(event_type, created_at);

-- Read model: per-execution summary (kept in sync via projection).
CREATE TABLE IF NOT EXISTS workflow_execution_summary (
  execution_id    UUID PRIMARY KEY REFERENCES agent_runs(id) ON DELETE CASCADE,
  workflow_type   TEXT NOT NULL DEFAULT 'agent_execution',
  user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  status          TEXT NOT NULL,
  started_at      TIMESTAMPTZ,
  completed_at    TIMESTAMPTZ,
  duration_ms     BIGINT,
  node_count      INT DEFAULT 0,
  tool_count      INT DEFAULT 0,
  error_message   TEXT,
  created_at      TIMESTAMPTZ DEFAULT now(),
  updated_at      TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_workflow_summary_user
  ON workflow_execution_summary(user_id, created_at DESC);

-- Pre-computed hourly rollup for dashboards.
CREATE TABLE IF NOT EXISTS workflow_hourly_metrics (
  id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  hour_bucket     TIMESTAMPTZ NOT NULL,
  executions      INT DEFAULT 0,
  success_count   INT DEFAULT 0,
  failure_count   INT DEFAULT 0,
  avg_duration_ms BIGINT DEFAULT 0,
  node_breakdown  JSONB DEFAULT '{}',
  created_at      TIMESTAMPTZ DEFAULT now(),
  updated_at      TIMESTAMPTZ DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_workflow_metrics_bucket
  ON workflow_hourly_metrics(user_id, hour_bucket);
