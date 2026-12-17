# User roles

Source: `docs/contracts/contracts.md`, sections 7 and 10.

## What each role can do

| Role | Can see | Can do |
|---|---|---|
| citizen | Own reports and the status of their cases | Create reports, use the emergency button when emergency mode is on |
| officer | All complaint cases, analytics | Verify, reject (with note), assign, reassign, upload after photo, resolve, reopen |
| volunteer | Emergency priority map, emergency cases assigned to them | Move assigned emergency cases from assigned to in_progress |
| admin | Everything | Everything an officer does, plus switch emergency mode on or off |

## Endpoint access (proposed)

| Endpoint | citizen | officer | volunteer | admin |
|---|---|---|---|---|
| POST /reports | yes | no | no | yes |
| GET /my/reports | yes | no | no | yes |
| GET /cases | no | yes | emergency only | yes |
| POST /cases/{id}/transition | no | yes | emergency, in_progress only | yes |
| POST /cases/{id}/resolution | no | yes | no | yes |
| GET /analytics/summary | no | yes | no | yes |
| GET /admin/emergency-mode | yes | yes | yes | yes |
| POST /admin/emergency-mode | no | no | no | yes |

## Open questions for the team

1. `rejected` has no way out in the contract. Is a rejection final?
2. Can a volunteer also mark an emergency case resolved? The contract only lets them start work.
3. Should citizens see the full case or only its status?