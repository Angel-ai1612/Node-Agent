# Supabase schema update

Run the SQL below in the Supabase SQL Editor for the Node-Agent project. It is idempotent and safe to run again: it creates missing objects/columns and replaces only the usage-event allow-list constraint inside one transaction. It does not delete application data. Local code changes do not update the live database automatically.

```sql
begin;

create table if not exists public.usage_events (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.users(id) on delete cascade,
  event_type text not null,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

alter table public.usage_events
  drop constraint if exists usage_events_event_type_check;

alter table public.usage_events
  add constraint usage_events_event_type_check check (event_type in (
    'upload', 'analyze', 'ask', 'agent_run', 'document_indexed', 'document_failed',
    'review_approved', 'invoice_drafted', 'invoice_pdf_generated',
    'whatsapp_link_generated'
  ));

create index if not exists idx_usage_events_user_created
  on public.usage_events(user_id, created_at desc);

create index if not exists idx_usage_events_user_type_created
  on public.usage_events(user_id, event_type, created_at desc);

alter table public.agent_runs
  add column if not exists intent text,
  add column if not exists extraction jsonb,
  add column if not exists confidence decimal(4,3),
  add column if not exists needs_human_review boolean not null default false,
  add column if not exists error text;

commit;
```

After it succeeds, restart the backend and verify `GET /usage/summary` with an authenticated request. The new Stage 8 events are `review_approved`, `invoice_drafted`, `invoice_pdf_generated`, and `whatsapp_link_generated`.

## Invoice PDF Storage (manual dashboard step)

Invoice drafts and WhatsApp previews use the existing database schema and need no new SQL migration.
PDF upload requires a private Supabase Storage bucket:

1. Open Supabase Dashboard → Storage.
2. Create a bucket named exactly `invoices`.
3. Keep **Public bucket** disabled. The backend service role uploads files and returns one-hour signed links.
4. Restart the backend, open an invoice draft, and click **Generate PDF**.

Until this bucket exists, the API intentionally returns:

```text
PDF generation failed: Supabase Storage bucket 'invoices' is missing. Create it, then retry.
```

No database migration is required for this bucket setup.
