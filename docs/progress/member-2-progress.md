# Member 2 (Case Intelligence): progress log

Branch: `feature/m2-week1-foundation` | Reviewer: Member 3 (M2 is reviewed by M3 in our rotation)

## Week 1 checklist
- [ ] 1. Create the Supabase project, invite both teammates, enable `vector` and `postgis`
- [ ] 2. Apply `supabase/schema.sql` (tables: departments, reports, cases, case_reports + view cases_api)
- [ ] 3. Apply `supabase/seed_departments.sql` (8 departments)
- [ ] 4. Run `scripts/case_intelligence/find_duplicates.py` with Gemini embeddings
- [ ] 5. `fixtures/complaints/m2_duplicates.json` (35 reports, 10 duplicate groups)
- [ ] Pull request opened, reviewed and merged
- [ ] Done-when check: schema applied, both teammates can connect, script finds most planted groups

## Log
| Date | What I did | Notes / problems |
|------|-----------|------------------|
| 2026-12-18 | Read proposal, contracts, Week 1 tasks. Forked repo. | |
| 2026-12-18 | Generated schema, seed, fixtures and script | Offline TF-IDF self-test OK; real test with Gemini still to run |

## Embedding results (fill in after running)
| Backend | Threshold | Radius (m) | Groups found /10 | Precision | Recall | F1 |
|---------|-----------|-----------|------------------|-----------|--------|----|
|         |           |           |                  |           |        |    |

## Questions about contracts.md (needs a PR approved by all 3 to change)
- reports.embedding is vector(768). Everyone must use 768 dimensions.
- Case.report_ids is derived from case_reports (view cases_api), not stored twice.
- No `ai_results` or `case_events` tables yet (owned by M1 and M3).
