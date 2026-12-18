-- CivicPulse database schema (Member 2, Week 1)
-- Based on docs/contracts/contracts.md v1.
-- Run this whole file once in Supabase -> SQL Editor. It is safe to re-run.
-- Any change to a column that the contract defines needs a PR approved by all three members.

-- 1. Extensions -------------------------------------------------------------
create extension if not exists vector  with schema extensions;
create extension if not exists postgis with schema extensions;

-- 2. departments ------------------------------------------------------------
-- "code" holds the contract's department enum value.
create table if not exists public.departments (
  id          uuid primary key default gen_random_uuid(),
  code        text not null unique
              check (code in ('roads','sanitation','water','electricity',
                              'sewerage','environment','disaster_management','other')),
  name        text not null,
  description text,
  created_at  timestamptz not null default now()
);

-- 3. reports (contract section 3: Report) -----------------------------------
create table if not exists public.reports (
  id            uuid primary key default gen_random_uuid(),
  module        text not null check (module in ('complaint','emergency')),
  reporter_id   uuid not null,          -- citizen's user id (FK to auth users is added in Week 2)
  text          text,
  voice_url     text,
  photo_urls    text[] not null default '{}',
  lat           double precision not null check (lat between -90 and 90),
  lng           double precision not null check (lng between -180 and 180),
  language      text not null check (language in ('en','ur','roman_ur','ps')),
  emergency     jsonb,                  -- { people_count, needs[], vulnerable[] } only if module = 'emergency'
  created_at    timestamptz not null default now(),

  -- helper columns (not part of the API contract)
  location      extensions.geography(Point, 4326)
                generated always as
                (extensions.st_setsrid(extensions.st_makepoint(lng, lat), 4326)::extensions.geography) stored,
  embedding     extensions.vector(768), -- text embedding used for duplicate search

  check ((module = 'emergency') = (emergency is not null))
);

create index if not exists reports_location_idx  on public.reports using gist (location);
create index if not exists reports_embedding_idx on public.reports using hnsw (embedding extensions.vector_cosine_ops);
create index if not exists reports_module_idx    on public.reports (module, created_at desc);

-- 4. cases (contract section 5: Case) ---------------------------------------
create table if not exists public.cases (
  id                uuid primary key default gen_random_uuid(),
  module            text not null check (module in ('complaint','emergency')),
  category          text not null,
  status            text not null default 'reported'
                    check (status in ('reported','verified','assigned','in_progress','resolved','rejected')),
  urgency_score     integer not null default 0 check (urgency_score between 0 and 100),
  urgency_reasons   text[] not null default '{}',
  department        text references public.departments(code),
  department_reason text,
  report_count      integer not null default 0,
  lat               double precision not null,
  lng               double precision not null,
  assigned_to       uuid,
  resolution        jsonb,              -- { after_photo_url, ai_check: { resolved, confidence, notes } }
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  resolved_at       timestamptz,

  location          extensions.geography(Point, 4326)
                    generated always as
                    (extensions.st_setsrid(extensions.st_makepoint(lng, lat), 4326)::extensions.geography) stored
);

create index if not exists cases_location_idx on public.cases using gist (location);
create index if not exists cases_status_idx   on public.cases (module, status);
create index if not exists cases_dept_idx     on public.cases (department);

-- keep updated_at fresh
create or replace function public.set_updated_at() returns trigger
language plpgsql as $$
begin
  new.updated_at = now();
  return new;
end $$;

drop trigger if exists cases_set_updated_at on public.cases;
create trigger cases_set_updated_at before update on public.cases
for each row execute function public.set_updated_at();

-- 5. case_reports (which reports were merged into which case) ---------------
create table if not exists public.case_reports (
  case_id    uuid not null references public.cases(id)   on delete cascade,
  report_id  uuid not null references public.reports(id) on delete cascade,
  similarity double precision,          -- how close this report was to the case when merged
  added_at   timestamptz not null default now(),
  primary key (case_id, report_id),
  unique (report_id)                    -- a report belongs to exactly one case
);

create index if not exists case_reports_case_idx on public.case_reports (case_id);

-- 6. View that returns a Case exactly as the contract describes it ----------
-- (the contract has report_ids as an array; we derive it from case_reports)
create or replace view public.cases_api as
select
  c.id, c.module, c.category, c.status, c.urgency_score, c.urgency_reasons,
  c.department, c.department_reason,
  coalesce(array_agg(cr.report_id) filter (where cr.report_id is not null), '{}') as report_ids,
  c.report_count, c.lat, c.lng, c.assigned_to, c.resolution,
  c.created_at, c.updated_at, c.resolved_at
from public.cases c
left join public.case_reports cr on cr.case_id = c.id
group by c.id;
