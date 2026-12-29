# Case merge test (Member 2, Week 2)

Run on 2026-12-28 04:48 UTC with the 35 fake reports in `fixtures/complaints/m2_duplicates.json` (10 planted duplicate groups, 5 decoys, 5 single reports).

## Settings

- Text similarity at least 0.85
- Distance at most 150 m
- Sent within 14 days of each other

## Result

| Measure | Number |
|---|---|
| Planted groups | 10 |
| Merged correctly (all reports in one case, no outsiders) | 10 |
| Split (reports of one group ended up in different cases) | 0 |
| Group merged together with outsiders | 0 |
| Wrong merges (cases that mix reports that should be apart) | 0 |
| Cases created / reports joined to an existing case | 20 / 15 |
| Report pairs: correct / wrongly joined / missed | 20 / 0 / 0 |
| Pair precision / recall | 1.00 / 1.00 |


## Notes

- The reports are fake and were written by us, so this shows the logic works, not how it will do on real citizen reports.
- A report that matches two different open cases joins the closer one; the two cases are not merged with each other yet.
