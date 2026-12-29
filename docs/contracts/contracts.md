# CivicPulse Data Contracts (v1.3)

**Version 1.3:** added the `database_error` code and `GET /cases/{id}/events`.

**Version 1.2:** added optional `assigned_to` in the transition body and the list of API error codes.

**Version 1.1:** added rejected → reported (admin), volunteer after-photo upload, citizen visibility rules.

Put this file at `docs/contracts/contracts.md` in the repo.

These contracts define the shape of the data that moves between the three parts of the project. Everyone builds against them, so nobody has to wait for anyone else's code.

**Rules**
- A change to a contract needs a pull request that all three members approve.
- Do not rename or remove a field without updating this file in the same PR.
- Build against the fake data in `fixtures/` until the real parts are connected.

---

## 1. Standards

- IDs are UUIDs (strings).
- Timestamps are ISO 8601 in UTC, for example `2026-12-20T09:30:00Z`.
- Coordinates are `lat` and `lng` in WGS84 (decimal degrees).
- Field names use `snake_case`.
- Photos and voice notes are stored in Supabase Storage. The data only holds their URLs.
- Errors from the API always look like this:

```json
{ "error": { "code": "invalid_status_transition", "message": "Cannot move from reported to resolved" } }
```

Error codes used so far:

| Code | HTTP status | Meaning |
|---|---|---|
| `invalid_status_transition` | 409 | That move is not in the status table (section 7) |
| `forbidden_role` | 403 | This role (or this user) may not do that |
| `note_required` | 400 | This move needs a note |
| `assigned_to_required` | 400 | Moving to `assigned` needs an assignee |
| `after_photo_required` | 400 | Marking a case `resolved` needs an after photo |
| `case_not_found` | 404 | No case with that id |
| `unauthenticated` | 401 | Missing or invalid login |
| `database_error` | 502 (500 if not configured) | The database could not be reached or refused the request |
| `invalid_filter` | 400 | A filter on a list endpoint has a wrong value (for example a bad `bbox`) |

New codes must be added to this table in the same PR that introduces them.

---

## 2. Allowed values (enums)

| Name | Values |
|---|---|
| `module` | `complaint`, `emergency` |
| `language` | `en`, `ur`, `roman_ur`, `ps` |
| `complaint_category` | `road_damage`, `streetlight`, `garbage`, `water_leak`, `sewerage`, `public_facility`, `environment`, `other` |
| `emergency_need` | `rescue_stranded`, `medical`, `food_water`, `shelter`, `road_blocked`, `other` |
| `vulnerable_group` | `children`, `elderly`, `injured`, `pregnant`, `disabled` |
| `severity` | integer 1 (minor) to 5 (critical) |
| `status` | `reported`, `verified`, `assigned`, `in_progress`, `resolved`, `rejected` |
| `user_role` | `citizen`, `officer`, `volunteer`, `admin` |
| `department` | `roads`, `sanitation`, `water`, `electricity`, `sewerage`, `environment`, `disaster_management`, `other` |

---

## 3. Report (what a citizen submits)

Owner: Member 1 (Reports and Understanding)

| Field | Type | Notes |
|---|---|---|
| `id` | uuid | |
| `module` | `module` | `complaint` or `emergency` |
| `reporter_id` | uuid | the citizen's user id |
| `text` | string or null | the written description |
| `voice_url` | string or null | voice note |
| `photo_urls` | string[] | zero or more photos |
| `lat`, `lng` | number | location of the problem |
| `language` | `language` | |
| `emergency` | object or null | only for `module = emergency` (see below) |
| `created_at` | timestamp | |

The `emergency` object:

| Field | Type |
|---|---|
| `people_count` | integer or null |
| `needs` | `emergency_need`[] |
| `vulnerable` | `vulnerable_group`[] |

Example:

```json
{
  "id": "5d3f0a9e-1111-4b6e-9a10-0c5d2f6b7a01",
  "module": "complaint",
  "reporter_id": "a1b2c3d4-2222-4c3d-8e9f-1a2b3c4d5e6f",
  "text": "Bara gaddha hai road pe, bike slip ho rahi hai",
  "voice_url": null,
  "photo_urls": ["https://.../reports/5d3f.jpg"],
  "lat": 34.0151,
  "lng": 71.5249,
  "language": "roman_ur",
  "emergency": null,
  "created_at": "2026-12-20T09:30:00Z"
}
```

---

## 4. AIResult (what the AI understood from one report)

Owner: Member 1 (produced by the analysis step, used by Members 2 and 3)

| Field | Type | Notes |
|---|---|---|
| `report_id` | uuid | |
| `category` | `complaint_category` or `emergency_need` | |
| `severity` | integer 1-5 | |
| `summary` | string | one or two sentences, in English |
| `extracted` | object or null | for emergency reports: `people_count`, `needs`, `vulnerable` |
| `confidence` | number 0 to 1 | |
| `needs_human_review` | boolean | true if the AI is unsure or the report looks suspicious |
| `model` | string | which model produced it |
| `created_at` | timestamp | |

Example:

```json
{
  "report_id": "5d3f0a9e-1111-4b6e-9a10-0c5d2f6b7a01",
  "category": "road_damage",
  "severity": 3,
  "summary": "Large pothole on a main road causing bike slips.",
  "extracted": null,
  "confidence": 0.87,
  "needs_human_review": false,
  "model": "gemini-flash",
  "created_at": "2026-12-20T09:30:08Z"
}
```

---

## 5. Case (one real-world problem, built from one or more reports)

Owner: Member 2 (Case Intelligence) creates and updates it. Member 3 changes its `status`.

| Field | Type | Notes |
|---|---|---|
| `id` | uuid | |
| `module` | `module` | |
| `category` | string | same values as AIResult |
| `status` | `status` | |
| `urgency_score` | integer 0-100 | calculated by rules in code |
| `urgency_reasons` | string[] | for example `"12 reports"`, `"children involved"` |
| `department` | `department` | suggested department |
| `department_reason` | string | why the AI suggested it |
| `report_ids` | uuid[] | all reports merged into this case |
| `report_count` | integer | |
| `lat`, `lng` | number | center of the reports |
| `assigned_to` | uuid or null | officer or volunteer |
| `resolution` | object or null | see below |
| `created_at`, `updated_at` | timestamp | |
| `resolved_at` | timestamp or null | |

The `resolution` object (added by Member 3):

| Field | Type |
|---|---|
| `after_photo_url` | string |
| `ai_check` | `{ "resolved": boolean, "confidence": number, "notes": string }` |

Example:

```json
{
  "id": "9c1e7b44-3333-4d5e-b7a8-2f3e4d5c6b7a",
  "module": "complaint",
  "category": "road_damage",
  "status": "reported",
  "urgency_score": 64,
  "urgency_reasons": ["12 reports", "main road", "open more than 5 days"],
  "department": "roads",
  "department_reason": "Pothole on a public road falls under roads department.",
  "report_ids": ["5d3f0a9e-1111-4b6e-9a10-0c5d2f6b7a01"],
  "report_count": 12,
  "lat": 34.0151,
  "lng": 71.5249,
  "assigned_to": null,
  "resolution": null,
  "created_at": "2026-12-20T09:31:00Z",
  "updated_at": "2026-12-20T09:31:00Z",
  "resolved_at": null
}
```

---

## 6. CaseEvent (history of status changes)

Owner: Member 3

| Field | Type |
|---|---|
| `id` | uuid |
| `case_id` | uuid |
| `from_status` | `status` |
| `to_status` | `status` |
| `actor_id` | uuid |
| `actor_role` | `user_role` |
| `note` | string or null |
| `created_at` | timestamp |

---

## 7. Status flow and permissions

Owner: Member 3

| From | To | Who can do it | Condition |
|---|---|---|---|
| `reported` | `verified` | officer, admin | |
| `reported` | `rejected` | officer, admin | a note is required |
| `rejected` | `reported` | admin | a note is required (undoes a wrong rejection) |
| `verified` | `assigned` | officer, admin | `assigned_to` is set (sent in the request body, or already on the case) |
| `assigned` | `in_progress` | officer, volunteer (emergency only), admin | |
| `in_progress` | `resolved` | officer, admin | `resolution.after_photo_url` is set |
| `resolved` | `in_progress` | officer, admin | reopening, a note is required |

The AI only **suggests** (category, severity, department, resolution check). A human always makes the final status change.

| Role | Can do |
|---|---|
| `citizen` | create reports, see their own reports; for their cases only the status, category, and status history (urgency_score, urgency_reasons, department_reason, assigned_to and report_ids are hidden) |
| `officer` | see all complaint cases, approve, reassign, reject, resolve |
| `volunteer` | see the emergency priority map, update emergency cases they are assigned (start work, upload the after photo); cannot mark a case resolved |
| `admin` | everything, plus switch emergency mode on or off |

---

## 8. Emergency mode setting

Owner: Member 3

```json
{
  "enabled": false,
  "activated_by": null,
  "activated_at": null,
  "note": null
}
```

---

## 9. How data moves

1. A citizen submits a **Report** (Member 1's form).
2. Member 1's analysis step creates an **AIResult** for it.
3. Member 2's step finds duplicates, then creates a new **Case** or adds the report to an existing one, with an urgency score and a suggested department.
4. Member 3's workflow handles the **status changes** and the human approval, and the before and after photo check.

---

## 10. API endpoints (REST, JSON)

| Endpoint | Owner | What it does |
|---|---|---|
| `POST /reports` | Member 1 | submit a report |
| `GET /reports/{id}` | Member 1 | get one report with its AIResult |
| `GET /my/reports` | Member 1 | the logged-in citizen's reports |
| `GET /cases` | Member 2 | list cases, most urgent first, as `{ "cases": [Case] }` (filters: `module`, `status`, `category`, `department`, `bbox`; paging: `limit` up to 500, `offset`). `bbox` is `min_lng,min_lat,max_lng,max_lat`. Officers see complaint cases, volunteers their assigned emergency cases, admins all. |
| `GET /cases/{id}` | Member 2 | one case with its reports and events, as `{ "case": Case, "reports": [{ "report": Report, "ai_result": AIResult or null }], "events": [CaseEvent] }` |
| `GET /hotspots` | Member 2 | areas with repeated problems |
| `GET /emergency/priority-map` | Member 2 | emergency cases ranked by urgency |
| `POST /cases/{id}/transition` | Member 3 | change status (body: `to_status`, `note`, and `assigned_to` when moving to `assigned`) |
| `GET /cases/{id}/events` | Member 3 | history of a case, oldest first (officer, admin, or the assigned volunteer for emergency cases) |
| `POST /cases/{id}/resolution` | Member 3 | upload the after photo and run the AI check (officer, admin, or the assigned volunteer for emergency cases) |
| `GET /analytics/summary` | Member 3 | pending cases and resolution times per department |
| `GET /admin/emergency-mode` | Member 3 | current emergency setting |
| `POST /admin/emergency-mode` | Member 3 | switch emergency mode on or off (admin only) |

---

## 11. Fixture format (fake test data)

Every file in `fixtures/` is a JSON array. Each item is a **Report** plus an `expected` block with the correct answers, which we use later to measure accuracy:

```json
{
  "report": { "...": "a Report object as above" },
  "expected": {
    "category": "road_damage",
    "severity": 3,
    "duplicate_group": "pothole-main-road-01"
  }
}
```

- Items that describe the same real problem share the same `duplicate_group`.
- Items with no duplicates use `"duplicate_group": null`.
- Emergency items also include `expected.people_count` and `expected.needs`.
