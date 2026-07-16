# Run the Node-Agent Supabase migration

This migration is required before live Usage and the complete Phase 2 agent-run history can be verified.

## Safety

The migration is idempotent and non-destructive:

- `create table if not exists` creates only the missing `public.usage_events` table.
- `create index if not exists` creates only missing usage indexes.
- `alter table ... add column if not exists` adds only missing Phase 2 columns.
- The statements run inside one transaction.
- It contains no `drop`, `delete`, `truncate`, data reset, credential, or frontend key.

## Run it

1. Open the Supabase dashboard: `https://supabase.com/dashboard`.
2. Select the project used by this local Node-Agent checkout.
3. In the left sidebar, open **SQL Editor**.
4. Click **New query**.
5. Open `docs/schema-update.md` locally.
6. Copy only the complete SQL block, from `begin;` through `commit;`.
7. Paste it into the Supabase SQL Editor.
8. Click **Run** once and wait for a successful completion message.

Running the same block again is safe and should also succeed.

## Verify it

Run this read-only verification query in a new SQL Editor query:

```sql
select to_regclass('public.usage_events') as usage_events_table;

select column_name, data_type, is_nullable
from information_schema.columns
where table_schema = 'public'
  and table_name = 'agent_runs'
  and column_name in (
    'intent', 'extraction', 'confidence', 'needs_human_review', 'error'
  )
order by column_name;

select indexname
from pg_indexes
where schemaname = 'public'
  and tablename = 'usage_events'
  and indexname in (
    'idx_usage_events_user_created',
    'idx_usage_events_user_type_created'
  )
order by indexname;
```

Success looks like:

- `usage_events_table` is `usage_events` (the UI may display `public.usage_events`).
- The `agent_runs` query returns exactly five rows: `confidence`, `error`, `extraction`, `intent`, and `needs_human_review`.
- The index query returns both usage index names.
- No existing document, client, project, deliverable, or agent-run rows are removed.

If the SQL succeeds but the API still reports `PGRST205`, wait a few seconds and retry. If needed, run:

```sql
notify pgrst, 'reload schema';
```

Then restart the Node-Agent backend and confirm the migration is complete before running live usage or agent-write verification.
