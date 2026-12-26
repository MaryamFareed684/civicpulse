-- AIResult table (contract section 4). Added by Member 1, Week 2.
-- Run once in Supabase -> SQL Editor. Safe to re-run.

create table if not exists public.ai_results (
  report_id          uuid primary key references public.reports(id) on delete cascade,
  category           text not null
                     check (category in ('road_damage','streetlight','garbage','water_leak',
                                         'sewerage','public_facility','environment','other',
                                         'rescue_stranded','medical','food_water','shelter','road_blocked')),
  severity           integer not null check (severity between 1 and 5),
  summary            text not null,
  extracted          jsonb,  -- emergency reports only: { people_count, needs[], vulnerable[] }
  confidence         double precision not null check (confidence between 0 and 1),
  needs_human_review boolean not null default false,
  model              text not null,
  created_at         timestamptz not null default now()
);

create index if not exists ai_results_review_idx on public.ai_results (needs_human_review);

-- No policies on purpose: only the API (server key) reads and writes this table.
alter table public.ai_results enable row level security;

-- The API uses the secret key (service_role), which needs explicit permission on each table.
-- "reports" belongs to schema.sql (Member 2); the grant is kept here until it moves there.
grant select, insert, update, delete on public.reports to service_role;
grant select, insert, update, delete on public.ai_results to service_role;