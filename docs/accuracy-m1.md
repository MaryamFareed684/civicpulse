# Accuracy of the report classifier on the 35 fake complaints

Date: 2026-12-24  
Model: gemini-3.5-flash-lite  
Input: report text only (no photos)  
Source of correct answers: `fixtures/complaints/m1_complaints.json` (`expected` block)

## Overall

- Reports analysed: 35 of 35
- Category correct: **33/35 (94%)**
- Severity exactly equal: **22/35 (63%)**
- Severity within 1 point: **35/35 (100%)**
- Average severity error: 0.37 points
- Flagged `needs_human_review`: 1 of 35

## By language

| Language | Reports | Category correct | Severity exact | Severity within 1 |
|---|---|---|---|---|
| English | 10 | 9/10 (90%) | 7/10 (70%) | 10/10 (100%) |
| Roman Urdu | 10 | 10/10 (100%) | 6/10 (60%) | 10/10 (100%) |
| Urdu | 8 | 7/8 (88%) | 4/8 (50%) | 8/8 (100%) |
| Pashto | 7 | 7/7 (100%) | 5/7 (71%) | 7/7 (100%) |

## By category (expected category)

| Category | Reports | Category correct | Severity exact | Severity within 1 |
|---|---|---|---|---|
| environment | 5 | 5/5 (100%) | 3/5 (60%) | 5/5 (100%) |
| garbage | 5 | 5/5 (100%) | 4/5 (80%) | 5/5 (100%) |
| other | 5 | 3/5 (60%) | 2/5 (40%) | 5/5 (100%) |
| public_facility | 5 | 5/5 (100%) | 4/5 (80%) | 5/5 (100%) |
| road_damage | 4 | 4/4 (100%) | 3/4 (75%) | 4/4 (100%) |
| sewerage | 4 | 4/4 (100%) | 0/4 (0%) | 4/4 (100%) |
| streetlight | 3 | 3/3 (100%) | 2/3 (67%) | 3/3 (100%) |
| water_leak | 4 | 4/4 (100%) | 4/4 (100%) | 4/4 (100%) |

## Wrong categories

| Report no. | Language | Expected | Got | Confidence | Flagged for review |
|---|---|---|---|---|---|
| 16 | English | other | environment | 0.9 | no |
| 18 | Urdu | other | environment | 0.9 | no |

## Severity off by 2 or more

None.

## Notes and limits

- The fake reports were written by the team, so the texts are clearer than real citizen reports. Real accuracy is likely lower.
- Severity is partly a judgement call. "Within 1 point" is the fairer measure.
- The Pashto texts have not been checked by a native speaker.
- Only 35 reports, so small differences between languages or categories are not reliable.
