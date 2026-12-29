# Member 2 (Case Intelligence): progress log

## Week 1: done
- [x] Supabase project created, `vector` and `postgis` enabled, teammates invited (Member 3's `profiles` table and mock case are already in this project, so they can connect)
- [x] `supabase/schema.sql`: tables departments, reports, cases, case_reports and the view cases_api
- [x] `supabase/seed_departments.sql`: 8 departments
- [x] `scripts/case_intelligence/find_duplicates.py`: embeddings and duplicate finder
- [x] `fixtures/complaints/m2_duplicates.json`: 35 fake reports, 10 planted duplicate groups, 5 decoys
- [x] Pull request #10 merged

| Backend | Threshold | Radius (m) | Groups found /10 | Precision | Recall | F1 |
|---------|-----------|-----------|------------------|-----------|--------|----|
| gemini-embedding-001 | 0.85 | 150 | 10/10 | 1.00 | 1.00 | 1.00 |

## Week 2: Case Intelligence
- [x] 1. `GET /cases` (filters module, status, category, department, bbox; limit and offset) and `GET /cases/{id}` (case, its reports with AIResult, its events). Code in `api/cases/reader.py` and `api/cases/router.py`
- [x] 2. Officer dashboard at `/dashboard`: Leaflet map (colour = urgency, size = number of reports), case list, filters, case details
- [x] 3. Embeddings in pgvector (`reports.embedding`, 768 numbers) and the SQL function `match_reports` (meaning + distance + time window), in `supabase/case_intelligence.sql`
- [x] 4. Case creation: `api/cases/intelligence.py` (`process_report`). A report joins an open case or starts a new one; fills report_ids, report_count, centre lat/lng, category, department, urgency
- [x] 5. Merge test on the 35 fake reports, saved in `docs/case-merge-test.md`

### Merge test result (Gemini embeddings, similarity 0.85, 150 m, 14 days)
- Planted groups merged correctly: 10 of 10
- Split groups: 0. Groups merged with outsiders: 0. Wrong merges: 0 (all 5 decoys stayed apart)
- Report pairs: precision 1.00, recall 1.00
- Caveat: the reports are fake and written by us, so this shows the logic works, not how it does on real citizens' reports

### Decisions to confirm with the team
- Who sees which cases in `GET /cases`: admin all, officer complaint cases, volunteer their assigned emergency cases, citizen none (follows docs/roles.md; the citizen view is Week 3)
- New error code `invalid_filter` (400), `bbox` format `min_lng,min_lat,max_lng,max_lat`, and the response shapes of both endpoints: added to contracts.md in the same PR (needs all three approvals)
- Resolved and rejected cases are never reopened by a new report (a repeat problem starts a new case)
- A report that matches two open cases joins the closer one. The two cases are not merged with each other yet (idea for later)
- Urgency is a simple rule in code: severity x 10 (max 50) + repeat reports (max 25) + days open (max 14). It is explainable and will change when the team refines it

## Still open
- Midweek hand-off with Member 1: how a saved report with its AIResult reaches `process_report`. Proposal: after the AIResult is saved, `POST /reports` calls `process_report(SupabaseCaseDB(Rest.from_env()), report_id, embed=embed_texts)`
- Midweek hand-off with Member 3: the officer action panel can now take case ids from `GET /cases`. `web/components/CaseDetails.tsx` is the place to put the action buttons
- Add a link to `/dashboard` in the header (needs the team's decision, so not done here)
- Create the Week 3 issues together with the team

## Notes on contracts.md
- `reports.embedding` is `vector(768)`: every part that writes embeddings must use 768 numbers
- `Case.report_ids` is derived from `case_reports` (view `cases_api`), not stored twice
