-- Lets the API use the tables it needs.
--
-- The API talks to Supabase with the SECRET key, which acts as the database
-- role "service_role". New Supabase projects no longer give that role access
-- to new tables automatically, so without these lines every request fails with
-- error 42501 "permission denied".
--
-- Run once in Supabase -> SQL Editor. Safe to run twice.
-- Only service_role (our server) gets access. The public roles used by
-- browsers (anon, authenticated) get nothing here.

-- Read a Case (this view joins cases and case_reports)
grant select on public.cases_api to service_role;

-- Change a Case's status. PostgREST also needs "select" to return the updated row.
grant select, update on public.cases to service_role;

-- The history of status changes
grant select, insert on public.case_events to service_role;

-- If a later error says "permission denied for table X", add the same kind of
-- line for table X. Member 1 and Member 2 need lines like these for the tables
-- their own endpoints use (reports, departments, case_reports, ai_results ...).
