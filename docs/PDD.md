# Product Description Document

**Working title:** UniTrack *(placeholder — rename as you like)*
**Document type:** Product Description Document (PDD)
**Status:** Draft v0.2
**Owner:** Vinu Aravindh

---

## 1. Overview

UniTrack is a personal research and tracking workspace for prospective university applicants. It replaces the usual sprawl of browser tabs, scattered notes, and spreadsheets with a single organized profile per university, where information is collected, verified, compared, and carried through to the application itself.

The user seeds each university with its official homepage URL. A crawler and a set of AI research agents work from that seed to populate a structured profile — location, programs, tuition, housing, visa process, and the harder-to-find details that normally take many searches. Every collected fact carries its source, so nothing has to be looked up twice, and the user confirms what they trust with a verification mark.

The tool then helps the user shortlist the universities worth applying to and track each application to submission and decision.

### What it is
A personal note-taking and research tracker that does the legwork of *finding and organizing* information about universities the user has already chosen to look into.

### What it is explicitly NOT
- It does **not** recommend universities or suggest where to apply.
- It does **not** rank or judge which programs are "best" for the user.
- It does **not** discover schools on the user's behalf.

Those problems are already well served elsewhere. UniTrack owns the tracking and organization layer that nothing else handles well.

---

## 2. Goals and Non-Goals

### Goals
- Turn a homepage URL into a structured, sourced university profile with minimal manual effort.
- Guarantee provenance: every collected fact is traceable to a source and a timestamp.
- Let the user verify, correct, and annotate collected information.
- Make universities comparable so the user can shortlist confidently.
- Carry the user from research through application submission and decision.

### Non-Goals
- No recommendation, ranking, or "best fit" engine.
- No university discovery/search marketplace.
- No community, reviews, or social features (at least not in scope for the phases below).

---

## 3. Core Concepts and Data Model

The product rests on one principle: **the atomic unit is a fact with provenance**, not a university row in a database. Everything else follows from that.

### 3.1 Content types
Collected information is stored as one of three types, because they are presented and used differently:

| Type | Purpose | Example | Presentation |
|------|---------|---------|--------------|
| **Field** | Short, structured, comparable value | Country = Canada; Tuition = $32,000/yr | Label–value row in the infobox |
| **Brief** | Longer synthesized answer with sources | "Visa process" summary | Expandable card with citations |
| **Note** | The user's own thoughts (not collected) | "Campus felt isolated on virtual tour" | Timestamped notes stream |

Keeping *observed facts* and *the user's own conclusions* visually distinct is a deliberate design rule.

### 3.2 Verification states
Every field/brief has a verification state rather than a simple on/off flag:

- **Unverified** — AI-collected, not yet reviewed. Shown muted.
- **Verified** — user opened the source and confirmed it. Shows the checkmark.
- **Stale** — source is older than a threshold, or the field is inherently time-sensitive (e.g. fees, deadlines). Shows a subtle re-check prompt.
- **Conflicting** — two sources disagree; flagged for the user to resolve.

### 3.3 The template (two layers)
- **Base template (shared):** a fixed set of fields every university profile has, tuned for **undergraduate applicants** — country/city, programs/majors offered, tuition (domestic and international), application deadlines, application system (Common App / UCAS / direct), admission requirements (grades/GPA, standardized tests such as SAT/ACT, and English tests like IELTS/TOEFL for international applicants), housing/dorms, meal plans, campus life, undergraduate scholarships and financial aid, and visa basics for international applicants. This is what makes profiles comparable and shortlisting possible.
- **Crawler-discovered fields (per-university):** additional fields the crawler surfaces from a specific school's site (a named scholarship, a co-op option). These enrich a profile without breaking cross-university comparison.

### 3.4 Key entities

- **University Profile** — anchored by official URL; owns its fields, briefs, notes, application record, and pipeline stage.
- **Fact** — `{ id, university_id, field_key, type (field|brief), value, source_url, source_snapshot_id, fetched_at, confidence, verification_state }`
- **Source Snapshot** — cleaned/stored copy of the crawled page content at fetch time (so facts stay provable even after the site changes).
- **Application Record** — checklist items, required documents, deadlines, fees, status, contacts, attachments.
- **Pipeline Stage** — `Researching → Shortlisted → Applying → Submitted → Decision`.
- **Score Profile** — user-defined criteria and weights used to compute a personal score (user-driven, never system-suggested).

---

## 4. Features

Organized along the user journey: **Research → Shortlist → Apply**, plus cross-cutting capabilities.

### 4.1 Research (capture)
- **URL-seeded profile creation** — paste the homepage URL; the crawler follows the site's internal links (admissions, fees, housing) and, where needed, runs scoped web search to answer base-template fields.
- **AI research agents** — populate fields and briefs with citations; results arrive as *unverified proposals* for the user to confirm.
- **Ask box** — a command box on each profile where the user types a question ("Is there an airport shuttle?"); an agent answers and the result is added as a new sourced field/brief.
- **Source snapshotting** — the crawled page content is stored, not just linked, so facts remain provable after site changes.
- **Browser extension clipper** — capture anything from any page directly into the right university as a note or field, with the source saved. Directly replaces the "many tabs" habit.
- **Questions-to-ask list** — per university, for things to email admissions about.

### 4.2 Shortlist (compare and decide)
- **Comparison view** — universities as columns, base-template fields as rows, for side-by-side evaluation.
- **User-driven scoring** — the user chooses their own criteria and weights; the tool computes a personal score. A decision aid built from the user's inputs, not a recommendation.
- **Tags and filters** — e.g. reach/target/safety, by country, by program.

### 4.3 Apply (track)
- **Application checklist** — required documents (transcripts, statement of purpose, recommendation letters, test scores), application fee, and per-item status.
- **Deadline tracking** — calendar view plus `.ics` export to Google/Apple Calendar; a missed deadline is the worst failure mode in this process.
- **Pipeline board** — Kanban across all universities by stage, for an at-a-glance overview.
- **Attachments** — store SoP drafts, screenshots, offer letters per university.
- **Contacts** — track who was emailed (coordinator, admissions) and when.

### 4.4 Cross-cutting
- **Global semantic search** — across every university and note ("which schools had funding for international students?").
- **Re-verify / refresh** — re-run an agent on a stale field instead of researching from scratch.
- **Conflict resolution** — surface and resolve contradictory sources.
- **Program-type templates** — undergrad vs grad vs specific fields, so base questions fit the user's intent.
- **Profile export** — export a university profile to PDF/markdown to share or archive.

---

## 5. User Flow

**Onboarding → Research → Verify → Shortlist → Apply → Decide**

1. **Add a university.** User pastes the official homepage URL from their dashboard.
2. **Crawl + populate.** The crawler follows the site and agents fill the base template; results appear as unverified proposals with sources.
3. **Review + verify.** User opens the profile — infobox of fields, expandable briefs, notes stream — and confirms trustworthy items (checkmark), edits or discards the rest.
4. **Deepen.** User asks follow-up questions via the ask box or clips extra info from the web; new sourced entries are added.
5. **Compare.** Once several profiles exist, the user opens the comparison view, applies tags/scores, and shortlists.
6. **Apply.** For shortlisted schools, the user works the application checklist, sets deadlines (exported to calendar), and moves the school along the pipeline board.
7. **Track to decision.** User stores documents and contacts, updates status, and records the final outcome.

---

## 6. User Stories

### Research
- As a user, I want to add a university by pasting its homepage URL, so that I don't have to enter details manually.
- As a user, I want agents to collect standard information with sources, so that I can trust and re-check what was found.
- As a user, I want to ask a specific question about a university and have it answered and saved, so that I never look the same thing up twice.
- As a user, I want to clip information from any web page into a university, so that I can capture things I find while browsing.
- As a user, I want the original source content saved, so that a fact stays provable even if the university changes its website.

### Verify and note
- As a user, I want to mark a fact as verified with a checkmark, so that I can distinguish what I've confirmed from AI-collected guesses.
- As a user, I want to see time-sensitive facts flagged as stale, so that I know when to re-check fees or deadlines.
- As a user, I want to keep my own notes separate from collected facts, so that I don't confuse my impressions with sourced information.

### Shortlist
- As a user, I want to compare universities side by side on the same fields, so that I can shortlist objectively.
- As a user, I want to score universities on criteria I define, so that the ranking reflects my own priorities.
- As a user, I want to tag and filter universities, so that I can organize my shortlist (e.g. reach/target/safety).

### Apply
- As a user, I want a per-university checklist of required documents and status, so that I know exactly what's left to do.
- As a user, I want deadlines exported to my calendar, so that I never miss a submission date.
- As a user, I want a board showing where each application stands, so that I can see my whole process at a glance.
- As a user, I want to store documents and contacts per university, so that everything for an application lives in one place.

### Cross-cutting
- As a user, I want to search across all my universities and notes, so that I can retrieve anything I've collected.
- As a user, I want to export a university profile, so that I can share it or keep an archive.

---

## 7. Technical Architecture

Two guiding constraints from the current decisions: **build as much as possible in-house** (agentic development is a learning goal), and **keep the prototype free or near-free**. The stack below favors open-source and generous free tiers, and notes where a paid service would slot in later at scale. **Prototype cost target: ~$0.**

### 7.1 Frontend
- **React + TypeScript** with **Vite**, hosted free on Vercel, Netlify, or Cloudflare Pages.
- **shadcn/ui** for the structured record view (infobox, brief cards, notes stream), comparison table, Kanban pipeline board, and calendar view.
- No node/canvas UI — the profile is a clean structured page.

### 7.2 Backend API
- **FastAPI** (Python), run locally for the prototype (zero cost). Later deploy to a free/low-cost host (Render, Fly.io, or Railway).

### 7.3 Research agents (built in-house)
- **LangGraph** (open source, free) — the core of the learning goal. Each research run is a graph: **plan → search → crawl/fetch → extract-with-citations → propose**.
- **Structured extraction** via Pydantic schemas so every returned fact is typed *and* bound to its source snippet.
- Agents *propose*; the user *confirms*. Nothing is committed as verified automatically.

**LLM — decided: Gemini free tier for the initial stages.**
- **Primary model:** **Gemini 2.5 Flash** via the Google AI Studio free tier — no credit card, supports JSON mode / function calling and embeddings, and is capable enough for citation-accurate structured extraction.
- **High-volume extraction:** **Gemini 2.5 Flash-Lite** for cheap, simple per-page extraction passes (higher RPM/RPD, well-suited to extraction/classification), reserving 2.5 Flash for planning and harder syntheses.
- **Access:** `langchain-google-genai` (integrates cleanly with LangGraph) or the `google-genai` SDK. Model strings and free-tier quotas change — verify the current Flash model and limits in AI Studio before building.
- **Free-tier constraints to design around:** roughly a few hundred requests/day on 2.5 Flash (Google cut free quotas in Dec 2025, so confirm live numbers), a 429 `RESOURCE_EXHAUSTED` on overuse, and a privacy caveat that free-tier inputs may be used to improve Google's models. Implications: extract **many fields per LLM call** (one call per page, not one per field), add **exponential backoff** on 429, and never send the user's private documents through the free tier — free-tier calls should only handle public university data.
- **Fallback path:** keep an **Ollama** (local open model) adapter behind the same interface for offline/zero-cost experimentation and to avoid lock-in.

### 7.4 Crawl, search, fetch (in-house / free)
- **Crawl:** **crawl4ai** (open source) or self-hosted **Firecrawl** — free, and self-hosting is good learning. Hosted Firecrawl's free tier is the easy fallback.
- **Search:** self-hosted **SearXNG** (free metasearch) or **Tavily's** free tier for convenience.
- **Snapshots:** store cleaned **markdown/text** (cheap) rather than full HTML or screenshots.

### 7.5 Data and storage
- **Supabase free tier** is a strong fit: it bundles **PostgreSQL + pgvector**, object storage (snapshots/attachments), and **auth** in one free tier — and the bundled auth de-risks the future multi-user move.
- Alternative: self-host **Postgres** locally with the **pgvector** extension.

### 7.6 Async execution
- For a single-user prototype, start simple with **FastAPI background tasks** (no extra infra). Introduce a Redis-backed queue (**RQ**) when volume/concurrency justifies it.
- A **review inbox** surfaces completed findings for the user to verify, so research never blocks the UI.

### 7.7 Integrations
- **Browser extension** (clipper) using standard web-extension APIs — free.
- **Calendar export** via generated `.ics` files — no external service needed.

### 7.8 Multi-user readiness
Although the prototype is single-user, include a `user_id` on every owned record from day one so multi-user becomes a migration, not a rewrite. **Supabase auth + row-level security** is the natural path when that time comes.

---

## 8. Phases / Roadmap

### Phase 0 — MVP: the trust core
Prove that a URL becomes a trustworthy, sourced profile.
- Add one university via URL; crawl + agents answer the base template.
- Structured record view: infobox of fields, expandable briefs, notes stream.
- Provenance on every fact; manual verify (checkmark); manual add/edit of fields and notes.
- **Single-user**; Postgres data model with facts + provenance, carrying a `user_id` on owned records from the start to ease the later multi-user move.

### Phase 1 — Breadth and capture
Make it a real multi-university workspace.
- Dashboard of universities; add/manage many.
- Ask box for on-demand agent questions.
- Source snapshots; global semantic search (pgvector).
- Comparison view; tags and shortlist.

### Phase 2 — Application tracking
Extend from research notes into the application journey.
- Per-university application checklist and document status.
- Deadline tracking with calendar (`.ics`) export.
- Pipeline board across universities.
- Attachments and contacts.
- User-driven scoring.

### Phase 3 — Power features and polish
- Browser extension clipper.
- Re-verify/refresh on stale fields; conflict resolution UI.
- Program-type templates (undergrad/grad/field-specific).
- Profile export to PDF/markdown.

### Phase 4 — Multi-user
Turn the single-user prototype into a multi-user product.
- Authentication and per-user data isolation (Supabase auth + row-level security).
- Hosted deployment and quota/cost controls.
- Migration of existing single-user data behind `user_id`.

---

## 9. Resolved Decisions

- **User model:** single-user for the prototype, architected for multi-user later (`user_id` on all owned records; Supabase auth + RLS as the future path).
- **Audience:** undergraduate applicants first; the base template is tuned accordingly.
- **Agents:** built in-house to support the agentic-development learning goal (LangGraph, self-hosted crawl/search where practical).
- **Cost:** minimize spend — open-source and free-tier services for the prototype, targeting ~$0 to run.
- **LLM:** Gemini 2.5 Flash (free tier) for the initial stages, Flash-Lite for high-volume extraction, with an Ollama fallback adapter.

### Still to decide
- Snapshot retention limits within free-tier storage (favor compressed markdown/text).
- Whether to deploy the prototype at all, or keep it local until Phase 1.

---

## 10. Data Model — Database Schema (Postgres + pgvector)

**Design rules the schema encodes:**
- Facts are stored **EAV-style** (`facts` table keyed by `field_key`) rather than as wide columns, because fields are dynamic (crawler-discovered extras) and each needs its own provenance, timestamp, confidence, and verification state.
- The **base template** lives in `template_fields`, which defines expected fields, their category, type, and order. This drives the infobox layout, the "gaps" logic, and cross-university comparison. Crawler-discovered fields are inserted here with `is_base = false` and a `user_id`.
- **One current fact per field per university** (`unique (university_id, field_key)`), for a clean infobox and comparison grid. A fact can have **many sources** (`fact_sources`). A **conflict** is two sources with different `extracted_value`; the fact is flagged `verification_state = 'conflicting'` for the user to resolve.
- Every owned row carries `user_id` (defaulted to a fixed UUID in the single-user prototype) so multi-user is a later migration, not a rewrite.

```sql
-- Extensions (Supabase has these available)
create extension if not exists pgcrypto;   -- gen_random_uuid()
create extension if not exists vector;      -- pgvector

-- Enums
create type pipeline_stage    as enum ('researching','shortlisted','applying','submitted','decision');
create type content_type      as enum ('field','brief');
create type data_type         as enum ('text','number','currency','date','boolean','long_text');
create type verification_state as enum ('unverified','verified','stale','conflicting');
create type note_kind         as enum ('note','question');
create type checklist_status  as enum ('todo','in_progress','done','na');
create type run_trigger       as enum ('initial_crawl','ask','refresh');
create type run_status        as enum ('queued','running','succeeded','failed');

-- Template: defines base + custom fields
create table template_fields (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid,                       -- null = global base field
  key         text not null,              -- e.g. 'tuition_international'
  label       text not null,
  category    text not null,              -- 'Overview','Costs','Housing','Admissions','Location'...
  content_type content_type not null default 'field',
  data_type   data_type not null default 'text',
  description text,                        -- hint fed to the extraction prompt
  is_base     boolean not null default true,
  sort_order  int not null default 0,
  created_at  timestamptz not null default now(),
  unique (user_id, key)
);

-- University profile
create table universities (
  id             uuid primary key default gen_random_uuid(),
  user_id        uuid not null,
  name           text not null,
  official_url   text not null,
  homepage_domain text,                    -- normalized, used to scope site searches
  pipeline_stage pipeline_stage not null default 'researching',
  tags           text[] not null default '{}',
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);

-- Cleaned page snapshots (cheap markdown storage)
create table source_snapshots (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null,
  university_id uuid references universities(id) on delete cascade,
  url           text not null,
  title         text,
  content_markdown text not null,
  content_hash  text not null,             -- dedupe identical fetches
  fetched_at    timestamptz not null default now()
);

-- The current value for each field on a university
create table facts (
  id                 uuid primary key default gen_random_uuid(),
  user_id            uuid not null,
  university_id      uuid not null references universities(id) on delete cascade,
  field_key          text not null,        -- logical ref to template_fields.key
  content_type       content_type not null default 'field',
  value              text,                  -- field value, or brief markdown
  confidence         numeric(3,2),          -- 0.00–1.00
  verification_state verification_state not null default 'unverified',
  fetched_at         timestamptz,
  verified_at        timestamptz,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now(),
  unique (university_id, field_key)
);

-- Provenance: many sources per fact; conflicts live here
create table fact_sources (
  id             uuid primary key default gen_random_uuid(),
  fact_id        uuid not null references facts(id) on delete cascade,
  snapshot_id    uuid references source_snapshots(id) on delete set null,
  source_url     text not null,
  excerpt        text,                      -- the snippet the value came from
  extracted_value text,                     -- value this source implies (conflict detection)
  agent_run_id   uuid,                      -- ref to agent_runs.id
  created_at     timestamptz not null default now()
);

-- User's own notes & questions-to-ask
create table notes (
  id             uuid primary key default gen_random_uuid(),
  user_id        uuid not null,
  university_id  uuid not null references universities(id) on delete cascade,
  kind           note_kind not null default 'note',
  body           text not null,
  linked_field_key text,                    -- optional link to a field
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);

-- Application record (1:1 with university)
create table applications (
  id                 uuid primary key default gen_random_uuid(),
  user_id            uuid not null,
  university_id      uuid not null unique references universities(id) on delete cascade,
  application_system text,                   -- Common App / UCAS / direct
  portal_url         text,
  application_fee    numeric,
  created_at         timestamptz not null default now(),
  updated_at         timestamptz not null default now()
);

create table application_deadlines (
  id             uuid primary key default gen_random_uuid(),
  user_id        uuid not null,
  application_id uuid not null references applications(id) on delete cascade,
  label          text not null,             -- 'Early Action','Regular','Scholarship'
  due_date       date not null,
  created_at     timestamptz not null default now()
);

create table checklist_items (
  id             uuid primary key default gen_random_uuid(),
  user_id        uuid not null,
  application_id uuid not null references applications(id) on delete cascade,
  label          text not null,             -- 'Transcript','SoP','2x LoR','IELTS'
  status         checklist_status not null default 'todo',
  due_date       date,
  sort_order     int not null default 0,
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);

create table attachments (
  id             uuid primary key default gen_random_uuid(),
  user_id        uuid not null,
  university_id  uuid not null references universities(id) on delete cascade,
  storage_path   text not null,             -- Supabase Storage object path
  filename       text not null,
  mime_type      text,
  size_bytes     bigint,
  kind           text,                      -- 'sop','offer','screenshot','other'
  created_at     timestamptz not null default now()
);

create table contacts (
  id               uuid primary key default gen_random_uuid(),
  user_id          uuid not null,
  university_id    uuid not null references universities(id) on delete cascade,
  name             text,
  role             text,
  email            text,
  last_contacted_at timestamptz,
  notes            text,
  created_at       timestamptz not null default now()
);

-- Async agent jobs / review inbox source
create table agent_runs (
  id             uuid primary key default gen_random_uuid(),
  user_id        uuid not null,
  university_id  uuid not null references universities(id) on delete cascade,
  trigger        run_trigger not null,
  question       text,                       -- for 'ask' runs
  target_field_key text,                     -- for 'refresh' runs
  status         run_status not null default 'queued',
  error          text,
  result_summary text,
  created_at     timestamptz not null default now(),
  started_at     timestamptz,
  finished_at    timestamptz
);

-- Semantic search over notes, briefs, and snapshots (Gemini embeddings)
create table embeddings (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null,
  university_id uuid references universities(id) on delete cascade,
  source_type   text not null,              -- 'note','brief','snapshot'
  source_id     uuid not null,
  content       text not null,
  embedding     vector(768),                -- Gemini text-embedding-004 (768 dims); adjust if model changes
  created_at    timestamptz not null default now()
);

-- Indexes
create index on universities (user_id);
create index on facts (university_id);
create index on facts (university_id, verification_state);
create index on fact_sources (fact_id);
create index on source_snapshots (content_hash);
create index on notes (university_id);
create index on agent_runs (university_id, status);
create index on embeddings using hnsw (embedding vector_cosine_ops);
```

**Row-Level Security:** for multi-user (Phase 4), enable RLS on every table with a policy `user_id = auth.uid()`. In the single-user prototype, RLS can stay off and `user_id` defaults to a fixed `APP_USER_ID`.

**Review inbox query:** facts needing attention = `verification_state in ('unverified','conflicting','stale')` for the user, newest first.

---

## 11. API Design (FastAPI, REST)

All routes are user-scoped (via `APP_USER_ID` now, `auth.uid()` later).

**Universities**
- `POST /universities` — body `{ official_url }`; creates the profile and enqueues an `initial_crawl` agent run. Returns `{ university, run_id }`.
- `GET /universities` — list (dashboard), with stage/tags/filters.
- `GET /universities/{id}` — profile with facts grouped by category, briefs, and notes.
- `PATCH /universities/{id}` — update name, `pipeline_stage`, `tags`.
- `DELETE /universities/{id}`.

**Facts**
- `GET /universities/{id}/facts` — grouped by template category; includes gaps (template fields with no fact).
- `PATCH /facts/{id}` — edit value.
- `POST /facts/{id}/verify` — set `verified`, stamp `verified_at`.
- `POST /facts/{id}/resolve-conflict` — pick the accepted value/source.
- `GET /facts/{id}/sources` — provenance list.

**Research (agents)**
- `POST /universities/{id}/ask` — body `{ question }`; enqueues an `ask` run.
- `POST /facts/{id}/refresh` — enqueues a `refresh` run for a stale field.
- `GET /universities/{id}/runs` and `GET /runs/{id}` — poll status.
- `GET /inbox` — facts pending review across all universities.

**Notes / questions**
- `GET|POST /universities/{id}/notes`, `PATCH|DELETE /notes/{id}` (respects `kind`).

**Compare & search**
- `GET /compare?ids=...&fields=...` — matrix for the comparison view.
- `GET /search?q=...` — semantic search (embeddings) across notes/briefs/snapshots.

**Applications**
- `GET|PATCH /universities/{id}/application`.
- `GET|POST /applications/{id}/checklist`, `PATCH|DELETE /checklist/{id}`.
- `GET|POST /applications/{id}/deadlines`, `DELETE /deadlines/{id}`.
- `GET /applications/{id}/calendar.ics` — deadline export.

**Attachments / contacts**
- `POST /universities/{id}/attachments` (uploads to Supabase Storage, stores metadata), `GET`, `DELETE`.
- `GET|POST /universities/{id}/contacts`, `PATCH|DELETE /contacts/{id}`.

---

## 12. Research Agent Design (LangGraph)

Each run is a single stateful graph. The **same graph handles all three triggers** (`initial_crawl`, `ask`, `refresh`) — the `plan` node decides which fields/questions are in scope.

**Graph state (TypedDict):**
```python
class ResearchState(TypedDict):
    run_id: str
    university: dict            # id, name, official_url, homepage_domain
    trigger: str               # initial_crawl | ask | refresh
    question: str | None
    target_fields: list[dict]  # {key, label, description, data_type} to fill
    pages: list[dict]          # {url, title, markdown} crawled/fetched
    search_results: list[dict] # {title, url, snippet}
    extracted: list[dict]      # {field_key, value, confidence, source_url, excerpt}
    budget: dict               # remaining pages / searches / llm_calls
```

**Nodes:**
1. `plan` — determine `target_fields` (unfilled base fields for `initial_crawl`; the asked field(s) for `ask`; the single stale field for `refresh`) and seed URLs from `official_url`.
2. `crawl` — crawl the official site (crawl4ai), following relevant internal links (admissions, tuition, housing, international). Save each page as a `source_snapshots` row.
3. `extract` — **one Gemini call per page** returning structured output for all target fields present on that page (batching keeps free-tier request counts low).
4. `search` — for fields still empty, run scoped search (`site:{domain}` first, then open web via SearXNG/Tavily), fetch top results, snapshot them.
5. `extract` (again) over the fetched pages.
6. `persist` — upsert `facts` as `unverified`; write `fact_sources` (with `extracted_value` for conflict detection); mark `conflicting` when sources disagree; update `agent_runs` to `succeeded`.

**Flow:** `plan → crawl → extract → (gaps? → search → extract) → persist`, with a conditional loop on remaining gaps and budget.

**Structured extraction schema (Pydantic → Gemini JSON mode):**
```python
class ExtractedFact(BaseModel):
    field_key: str
    value: str
    confidence: float = Field(ge=0, le=1)
    source_url: str
    excerpt: str          # short quote the value is grounded in; empty => drop the fact

class PageExtraction(BaseModel):
    facts: list[ExtractedFact]
```

**Cost / safety guardrails (critical on the free tier):**
- Hard budget per run: max pages crawled, max searches, max LLM calls; stop when exhausted.
- One extraction call per page, never one per field.
- Exponential backoff (1s, 2s, 4s, 8s) on `429 RESOURCE_EXHAUSTED`.
- Drop any fact whose `excerpt` is empty (no citation ⇒ no fact) to keep provenance honest.
- Only public university content goes through the Gemini free tier; never the user's private attachments.

---

## 13. Project Structure, Setup & Configuration

```
uni-tracker/
├── backend/
│   ├── app/
│   │   ├── main.py                # FastAPI app + router registration
│   │   ├── config.py              # env settings (pydantic-settings)
│   │   ├── db.py                  # engine / session (SQLAlchemy or supabase client)
│   │   ├── api/                   # routers: universities, facts, runs, notes,
│   │   │                          #          applications, search, attachments
│   │   ├── models/                # Pydantic request/response + ORM models
│   │   ├── agents/                # LangGraph graph, nodes, prompts, extraction schema
│   │   ├── services/              # crawl (crawl4ai), search, embeddings, ics export
│   │   └── worker.py              # background-task runner for agent_runs
│   ├── migrations/                # SQL from Section 10 + seed for template_fields
│   └── pyproject.toml
├── frontend/
│   └── src/
│       ├── pages/                 # Dashboard, UniversityProfile, Compare, Inbox, Applications
│       ├── components/            # Infobox, BriefCard, NotesStream, VerifyBadge, PipelineBoard
│       ├── lib/api.ts             # typed API client
│       └── hooks/                 # TanStack Query hooks
└── README.md
```

**Backend dependencies:** Python 3.11+, `fastapi`, `uvicorn`, `pydantic` / `pydantic-settings`, `langgraph`, `langchain-google-genai` (or `google-genai`), `sqlalchemy` + `psycopg` (or `supabase`), `crawl4ai`, `httpx`, `ics` (calendar export).

**Frontend dependencies:** `react`, `vite`, `typescript`, `tailwindcss`, `shadcn/ui`, `@tanstack/react-query`, `react-router-dom`.

**Environment variables:**
```
GOOGLE_API_KEY=            # Gemini free-tier key from AI Studio
GEMINI_MODEL=gemini-2.5-flash
GEMINI_MODEL_LITE=gemini-2.5-flash-lite
GEMINI_EMBED_MODEL=text-embedding-004
DATABASE_URL=             # Supabase Postgres connection string
SUPABASE_URL=
SUPABASE_SERVICE_ROLE_KEY=
SUPABASE_ANON_KEY=
SEARCH_PROVIDER=searxng   # or 'tavily'
SEARXNG_URL=              # if self-hosted
TAVILY_API_KEY=           # if using Tavily free tier
APP_USER_ID=             # fixed UUID for the single-user prototype
CRAWL_MAX_PAGES=8
RUN_MAX_LLM_CALLS=12
RUN_MAX_SEARCHES=5
```

**Local run:** Postgres/pgvector via Supabase (or Docker) → apply `migrations/` → seed `template_fields` → `uvicorn app.main:app --reload` → `npm run dev` in `frontend/`. No paid services required.

---

## 14. Phase 0 Build Order (for the coding agent)

A concrete sequence that yields the trust core end-to-end:

1. **Database** — enable extensions, create enums + tables (Section 10), seed `template_fields` with the undergraduate base set (Overview, Academics, Costs, Housing & Dining, Location & Travel, Admissions/Visa categories).
2. **Backend skeleton** — FastAPI app, config, DB session, health check.
3. **Crawl service** — crawl4ai wrapper that fetches a URL, cleans to markdown, and writes `source_snapshots`.
4. **Extraction** — `PageExtraction` schema + a Gemini 2.5 Flash call (JSON mode) that extracts target fields from one page's markdown, with backoff.
5. **LangGraph `initial_crawl` graph** — `plan → crawl → extract → persist`, writing `facts` (unverified) + `fact_sources`.
6. **Core endpoints** — `POST /universities` (enqueues the run), `GET /universities/{id}` (facts grouped by category with gaps), `PATCH /facts/{id}`, `POST /facts/{id}/verify`, `GET /inbox`.
7. **Frontend** — add-university form; profile record view (infobox of fields with `VerifyBadge`, expandable brief cards, notes stream); the verify checkmark interaction; a simple review inbox.
8. **Manual capture** — add/edit a field and add a note by hand.

Deliverable at the end of Phase 0: paste a university URL → agents populate a sourced profile → user reviews and verifies → everything is stored with provenance. Everything after this (multi-university dashboard, ask box, comparison, application tracking) builds on these same tables and the same graph.

---

*End of document.*
