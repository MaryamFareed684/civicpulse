# User roles

Source: `docs/contracts/contracts.md`, sections 7 and 10.

## What each role can do

| Role | Can see | Can do |
|---|---|---|
| citizen | Own reports; for their cases only status, category, and status history | Create reports, use the emergency button when emergency mode is on |
| officer | All complaint cases, analytics | Verify, reject (with note), assign, reassign, upload after photo, resolve, reopen |
| volunteer | Emergency priority map, emergency cases assigned to them | Move assigned emergency cases to in_progress, upload the after photo. Cannot mark resolved |
| admin | Everything | Everything an officer does, plus undo a rejection and switch emergency mode on or off |

## Endpoint access (proposed)

| Endpoint | citizen | officer | volunteer | admin |
|---|---|---|---|---|
| POST /reports | yes | no | no | yes |
| GET /my/reports | yes | no | no | yes |
| GET /cases | no | yes | emergency only | yes |
| POST /cases/{id}/transition | no | yes | emergency, in_progress only | yes |
| POST /cases/{id}/resolution | no | yes | emergency, assigned only | yes |
| GET /analytics/summary | no | yes | no | yes |
| GET /admin/emergency-mode | yes | yes | yes | yes |
| POST /admin/emergency-mode | no | no | no | yes |

## Decisions (contract v1.1)

1. A wrongly rejected case can be moved back to reported by an admin, with a note.
2. Volunteers can upload the after photo for their assigned emergency cases, but only an officer or admin can mark a case resolved.
3. Citizens see status, category, and status history only. Urgency details, department reason, assignee, and other reports' ids are hidden.