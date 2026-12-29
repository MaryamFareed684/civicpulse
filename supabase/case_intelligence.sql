-- Case Intelligence (Member 2, Week 2)
-- Run once in Supabase -> SQL Editor, AFTER schema.sql, ai_results.sql and case_events.sql.
-- Safe to re-run.

-- 1. Permissions for the API (it uses the secret key = database role "service_role") --------
grant select                         on public.departments  to service_role;
grant select, insert, update, delete on public.cases        to service_role;
grant select, insert, update, delete on public.case_reports to service_role;
grant select, insert, update, delete on public.reports      to service_role;
grant select, insert, update, delete on public.ai_results   to service_role;
grant select                         on public.cases_api    to service_role;

-- 2. Find reports that look like a new report ----------------------------------------------
-- A report is a candidate duplicate when ALL of these are true:
--   * same module (complaint / emergency)
--   * its text meaning is close  (cosine similarity >= q_threshold, from pgvector)
--   * it is near on the map      (within q_radius_m metres, from PostGIS)
--   * it was sent in the time window (created_at >= q_since)
-- Returns the best matches first, plus the case each one already belongs to (if any).
create or replace function public.match_reports(
  q_embedding  extensions.vector(768),
  q_lat        double precision,
  q_lng        double precision,
  q_module     text,
  q_radius_m   double precision default 150,
  q_since      timestamptz      default null,
  q_threshold  double precision default 0.85,
  q_exclude    uuid             default null,
  q_limit      integer          default 10
)
returns table (
  report_id  uuid,
  similarity double precision,
  distance_m double precision,
  created_at timestamptz,
  case_id    uuid
)
language sql
stable
set search_path = public, extensions
as $$
  select r.id,
         1 - (r.embedding <=> q_embedding),
         st_distance(r.location, st_setsrid(st_makepoint(q_lng, q_lat), 4326)::geography),
         r.created_at,
         cr.case_id
  from public.reports r
  left join public.case_reports cr on cr.report_id = r.id
  where r.embedding is not null
    and r.module = q_module
    and (q_exclude is null or r.id <> q_exclude)
    and (q_since   is null or r.created_at >= q_since)
    and st_dwithin(r.location, st_setsrid(st_makepoint(q_lng, q_lat), 4326)::geography, q_radius_m)
    and 1 - (r.embedding <=> q_embedding) >= q_threshold
  order by r.embedding <=> q_embedding
  limit q_limit
$$;

-- only the API may call it, not the public browser keys
revoke execute on function public.match_reports(extensions.vector, double precision, double precision,
       text, double precision, timestamptz, double precision, uuid, integer) from public, anon, authenticated;
grant  execute on function public.match_reports(extensions.vector, double precision, double precision,
       text, double precision, timestamptz, double precision, uuid, integer) to service_role;
