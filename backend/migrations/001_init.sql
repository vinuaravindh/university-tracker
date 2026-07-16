-- UniTrack schema (Postgres + pgvector) — PDD Section 10.
-- For Supabase/Postgres deployments. Local SQLite dev uses SQLAlchemy create_all.

-- Extensions (Supabase has these available)
create extension if not exists pgcrypto;   -- gen_random_uuid()
create extension if not exists vector;      -- pgvector

-- Enums
create type pipeline_stage     as enum ('researching','shortlisted','applying','submitted','decision');
create type content_type       as enum ('field','brief');
create type data_type          as enum ('text','number','currency','date','boolean','long_text');
create type verification_state as enum ('unverified','verified','stale','conflicting');
create type note_kind          as enum ('note','question');
create type checklist_status   as enum ('todo','in_progress','done','na');
create type run_trigger        as enum ('initial_crawl','ask','refresh');
create type run_status         as enum ('queued','running','succeeded','failed');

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
  embedding     vector(768),                -- Gemini text-embedding-004 (768 dims)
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
