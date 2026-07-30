# UniTrack

A personal research and tracking workspace for prospective university applicants. Paste a
university's official homepage URL and an AI research agent crawls the site, fills a structured
undergraduate profile with **sourced, unverified proposals**, and lets you confirm what you trust
with a verification checkmark. Every fact carries provenance — a source URL, an excerpt, and a
stored snapshot of the page — so nothing has to be looked up twice.

Built from the Product Description Document in this repo's planning docs. **Current state:
Phase 0 — the trust core** (URL → sourced profile → review & verify), plus the ask box and
refresh-on-stale from later phases since the same agent graph powers them.

## What it does

- **URL-seeded profiles** — `POST /universities` with a homepage URL enqueues an `initial_crawl`
  agent run that crawls admissions/fees/housing pages and fills the undergraduate base template.
- **Facts with provenance** — every collected value stores its source URL, the exact excerpt it
  was grounded in, and a cleaned-markdown snapshot of the page (provable even if the site changes).
  The extraction rule is strict: *no citation ⇒ no fact*.
- **Verification states** — `unverified` (muted proposal) → `verified` (you checked the source),
  plus `stale` (time-sensitive fact past the re-check threshold) and `conflicting` (sources
  disagree; you pick the winner). Conflict flagging is reserved for comparable **numeric** values
  (tuition, fees, acceptance rate) — prose fields and briefs vary in wording page to page, so the
  highest-confidence value wins and the alternates are kept as sources rather than flagged.
- **Ask box** — ask a specific question on a profile; the answer arrives as a new sourced brief.
- **Notes stream** — your own notes and questions-to-ask, kept visually separate from collected facts.
- **Review inbox** — everything needing attention (unverified / stale / conflicting) across all
  universities.
- **Dashboard** — add/manage universities, pipeline stage (`researching → … → decision`), tags.

## Architecture

| Layer | Choice |
|---|---|
| Frontend | React + TypeScript + Vite, Tailwind, TanStack Query |
| Backend | FastAPI (Python 3.11+), SQLAlchemy 2 |
| Agent | LangGraph graph: `plan → crawl → extract → (gap-crawl/search → extract)* → reconcile → finalize` |
| LLM | Gemini 2.5 Flash (AI Studio free tier), JSON mode; Ollama fallback adapter |
| Crawl | httpx + BeautifulSoup → cleaned markdown (crawl4ai optional extra) |
| Search | SearXNG or Tavily (optional; agent skips gap-search when unset) |
| DB | SQLite by default (zero setup); Postgres/Supabase via `DATABASE_URL` — SQL in `backend/migrations/` |

One research graph serves all three triggers (`initial_crawl`, `ask`, `refresh`); the `plan` node
decides which fields are in scope. Free-tier guardrails are built in: per-run budgets
(`CRAWL_MAX_PAGES`, `RUN_MAX_LLM_CALLS`, `RUN_MAX_SEARCHES`), one extraction call per page (never
per field), and exponential backoff on `429 RESOURCE_EXHAUSTED`.

**Coverage.** The initial crawl only reaches so far, so the agent keeps a pool of every internal
link it sees (with anchor text) and runs a **gap-driven crawl**: for the fields still missing, it
follows the pooled links whose text/URL best match them (an anchor reading "Tuition & Fees" for the
tuition fields, "Housing & Residence" for housing). This needs no search provider; a configured
SearXNG/Tavily is an additional fallback for gaps the site itself doesn't answer.

**Progressive fill.** Facts are persisted per page as they're extracted, so the profile fills in
while the run is still going (the profile page polls every 2s during a run).

**Reconciliation.** After extraction, one bounded LLM call reviews any field whose sources disagree:
it merges equivalent phrasings ("research university" ≡ "public research university") and flags only
genuine conflicts. This complements the cheap numeric heuristic (which catches tuition/fee/rate
disagreements without an LLM call). Toggle with `ENABLE_LLM_RECONCILE`.

Single-user prototype, multi-user ready: every owned row carries a `user_id` (fixed
`APP_USER_ID`), so Phase 4 (Supabase auth + RLS) is a migration, not a rewrite.

## Getting started

### Backend

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,gemini]"

cp .env.example .env   # add your GOOGLE_API_KEY (free at https://aistudio.google.com)
uvicorn app.main:app --reload
```

The API runs at `http://localhost:8000` (interactive docs at `/docs`). With no `DATABASE_URL` it
uses a local SQLite file and seeds the base template automatically. For Supabase/Postgres, set
`DATABASE_URL` and apply `migrations/001_init.sql` + `migrations/002_seed_template_fields.sql`.

Without an LLM key configured, research runs fail fast with a clear message — profiles, manual
fields, and notes still work.

### Frontend

```bash
cd frontend
npm install
npm run dev    # http://localhost:5173
```

Set `VITE_API_URL` if the backend isn't on `localhost:8000`.

### Tests

```bash
cd backend && .venv/bin/python -m pytest
```

The suite drives the full Phase 0 flow (URL → crawl → extract → persist → review → verify → 
conflict resolution) against a deterministic fake LLM and crawler.

### Maintenance & diagnostics

Inspect why facts were flagged as conflicting — dumps every conflicting fact with its sources,
excerpts, and a suspected cause (`numeric-heuristic` vs `llm-reconcile`, and a unit/context-mismatch
hint for per-credit vs per-year style numbers). Read-only:

```bash
cd backend && python -m app.scripts.dump_conflicts            # text report
python -m app.scripts.dump_conflicts --university Calgary     # filter by name
python -m app.scripts.dump_conflicts --json > conflicts.json  # machine-readable
```

If you researched universities before the conflict rule was narrowed to numeric fields, clear the
old false conflicts in place (no re-crawl, uses stored sources):

```bash
cd backend && python -m app.scripts.recheck_conflicts
```

## Project structure

```
backend/
├── app/
│   ├── main.py          # FastAPI app + router registration
│   ├── config.py        # env settings (pydantic-settings)
│   ├── db.py            # engine/session; create_all + seed for SQLite dev
│   ├── seed.py          # undergraduate base template fields
│   ├── api/             # routers: universities, facts, runs, notes
│   ├── models/          # ORM models + Pydantic schemas
│   ├── agents/          # LangGraph graph, extraction schema, prompts
│   ├── services/        # crawl, search, LLM adapters (Gemini/Ollama)
│   └── worker.py        # background-task runner for agent runs
├── migrations/          # Postgres + pgvector schema (deployment source of truth)
└── tests/
frontend/
└── src/
    ├── pages/           # Dashboard, UniversityProfile, Inbox
    ├── components/      # Infobox, BriefCard, NotesStream, VerifyBadge
    └── lib/api.ts       # typed API client
```

## Roadmap

- **Phase 0 — trust core** ✅ (this build)
- **Phase 1 — breadth & capture**: source-snapshot browser, global semantic search (pgvector +
  Gemini embeddings), comparison view, tags/shortlist UI
- **Phase 2 — application tracking**: checklists, deadlines + `.ics` export, pipeline board,
  attachments, contacts, user-driven scoring
- **Phase 3 — power features**: browser-extension clipper, conflict-resolution polish,
  program-type templates, profile export
- **Phase 4 — multi-user**: Supabase auth + row-level security

What it deliberately is **not**: a recommender. It never suggests where to apply or ranks
programs — it owns the tracking and organization layer.
