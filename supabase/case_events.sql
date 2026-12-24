-- CaseEvent: the history of status changes (contracts.md section 6).
-- Owner: Member 3. Run this in the Supabase SQL editor AFTER schema.sql
-- (it points at public.cases).

create table if not exists public.case_events (
  id          uuid primary key default gen_random_uuid(),
  case_id     uuid not null references public.cases (id) on delete cascade,
  from_status text not null
    check (from_status in ('reported', 'verified', 'assigned', 'in_progress', 'resolved', 'rejected')),
  to_status   text not null
    check (to_status in ('reported', 'verified', 'assigned', 'in_progress', 'resolved', 'rejected')),
  actor_id    uuid not null,
  actor_role  text not null
    check (actor_role in ('citizen', 'officer', 'volunteer', 'admin')),
  note        text,
  created_at  timestamptz not null default now()
);

-- A case's history is always read oldest first
create index if not exists case_events_case_id_created_at_idx
  on public.case_events (case_id, created_at);

-- Only the API (using the service role key) reads and writes events.
-- Row level security with no policies keeps the public anon key out.
alter table public.case_events enable row level security;
