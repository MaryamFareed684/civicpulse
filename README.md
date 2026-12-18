# CivicPulse

CivicPulse is a web platform where citizens report public problems (broken roads, garbage, water leaks, streetlights) with a photo, voice note, or text. AI classifies each report, merges duplicates, estimates urgency, and suggests the right department. Officers review the suggestions and make the final decision. A separate Emergency module handles flood and rescue requests.

> CivicPulse is an independent prototype. It is not integrated with any government department or official API. All data in this repo is fake test data.

## How it works

1. A citizen submits a report (photo, voice, text, location).
2. Voice notes are converted to text (Whisper).
3. A vision-language model classifies the issue and estimates severity.
4. Duplicate reports are found and merged into one case (embeddings, pgvector, PostGIS).
5. An urgency score is calculated by rules in code, and a department is suggested.
6. An officer approves, reassigns, or rejects the case. The AI only suggests; a human decides.
7. Before and after photos are compared to check the fix.

## Tech stack

| Layer | Tools |
|---|---|
| Frontend | Next.js, Leaflet |
| Backend and AI | Python, FastAPI, LangGraph |
| Database, storage, login | Supabase (Postgres, PostGIS, pgvector, Storage, Auth) |
| AI models | Hosted vision-language and language model APIs, Whisper |

## Repository structure

```
api/        FastAPI backend (complaints/, emergency/, shared/)
web/        Next.js frontend
supabase/   Database schema and starter data
scripts/    Standalone Python scripts for each part of the pipeline
fixtures/   Fake test data (complaints/, emergency/)
docs/       Contracts, status flow, roles, progress notes
```

## Team

| Member | Area |
|---|---|
| Member 1 | Reports and Understanding: report form, AI classification and severity |
| Member 2 | Case Intelligence: duplicate clustering, urgency scoring, map dashboard |
| Member 3 | Workflow and Resolution: status flow, human approval, resolution check |

## Getting started

Requirements: Git, Node.js (LTS), Python 3.11 or newer, VS Code.

```bash
git clone https://github.com/<your-username>/civicpulse.git
cd civicpulse
cp .env.example .env
```

Fill in your own values in `.env`. Never commit `.env` or real keys.

| Variable | Purpose |
|---|---|
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_ANON_KEY` | Supabase anonymous key |
| `LLM_API_KEY` | Your own free LLM API key (Gemini or Groq) |

Instructions for running the web app and the API will be added as each part is completed.

## Team rules

- Nobody pushes directly to `main`. Work on your own branch (`feature/m1-...`, `feature/m2-...`, `feature/m3-...`), open a pull request, and have a teammate review it.
- Review rotation: Member 1 reviews Member 2, Member 2 reviews Member 3, Member 3 reviews Member 1.
- Never commit `.env` or real keys. Share keys privately.
- Data formats are defined in [`docs/contracts/contracts.md`](docs/contracts/contracts.md). A change to it needs a pull request that all three members approve.
- Build against the fake data in `fixtures/` until the parts are connected.
- Blocked for more than a few hours? Say so in the group chat right away.

## Documentation

- [Data contracts](docs/contracts/contracts.md)
- [Status flow](docs/status-flow.md)
- [User roles](docs/roles.md)