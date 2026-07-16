// Typed API client for the UniTrack backend.

const API_URL = (import.meta.env.VITE_API_URL as string | undefined) ?? "http://localhost:8000";

export type PipelineStage = "researching" | "shortlisted" | "applying" | "submitted" | "decision";
export type VerificationState = "unverified" | "verified" | "stale" | "conflicting";
export type ContentType = "field" | "brief";
export type RunStatus = "queued" | "running" | "succeeded" | "failed";
export type NoteKind = "note" | "question";

export interface University {
  id: string;
  name: string;
  official_url: string;
  homepage_domain: string | null;
  pipeline_stage: PipelineStage;
  tags: string[];
  created_at: string;
  updated_at: string;
}

export interface UniversityListItem extends University {
  facts_total: number;
  facts_unverified: number;
}

export interface FactSource {
  id: string;
  snapshot_id: string | null;
  source_url: string;
  excerpt: string | null;
  extracted_value: string | null;
  agent_run_id: string | null;
  created_at: string;
}

export interface Fact {
  id: string;
  field_key: string;
  content_type: ContentType;
  value: string | null;
  confidence: number | null;
  verification_state: VerificationState;
  fetched_at: string | null;
  verified_at: string | null;
  updated_at: string;
  sources: FactSource[];
}

export interface FieldSlot {
  key: string;
  label: string;
  category: string;
  content_type: ContentType;
  data_type: string;
  description: string | null;
  is_base: boolean;
  sort_order: number;
  fact: Fact | null;
}

export interface CategoryGroup {
  category: string;
  fields: FieldSlot[];
}

export interface Note {
  id: string;
  kind: NoteKind;
  body: string;
  linked_field_key: string | null;
  created_at: string;
  updated_at: string;
}

export interface Run {
  id: string;
  university_id: string;
  trigger: "initial_crawl" | "ask" | "refresh";
  question: string | null;
  target_field_key: string | null;
  status: RunStatus;
  error: string | null;
  result_summary: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface UniversityProfile {
  university: University;
  categories: CategoryGroup[];
  notes: Note[];
  latest_run: Run | null;
}

export interface InboxItem {
  fact: Fact;
  university_id: string;
  university_name: string;
  field_label: string;
  category: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!resp.ok) {
    const body = await resp.text();
    throw new Error(`${resp.status}: ${body}`);
  }
  return resp.status === 204 ? (undefined as T) : resp.json();
}

export const api = {
  listUniversities: () => request<UniversityListItem[]>("/universities"),
  createUniversity: (official_url: string, name?: string) =>
    request<{ university: University; run_id: string }>("/universities", {
      method: "POST",
      body: JSON.stringify({ official_url, name: name || null }),
    }),
  getUniversity: (id: string) => request<UniversityProfile>(`/universities/${id}`),
  updateUniversity: (id: string, patch: Partial<Pick<University, "name" | "pipeline_stage" | "tags">>) =>
    request<University>(`/universities/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteUniversity: (id: string) => request<void>(`/universities/${id}`, { method: "DELETE" }),

  updateFact: (id: string, value: string) =>
    request<Fact>(`/facts/${id}`, { method: "PATCH", body: JSON.stringify({ value }) }),
  verifyFact: (id: string) => request<Fact>(`/facts/${id}/verify`, { method: "POST" }),
  resolveConflict: (id: string, resolution: { source_id?: string; value?: string }) =>
    request<Fact>(`/facts/${id}/resolve-conflict`, {
      method: "POST",
      body: JSON.stringify(resolution),
    }),
  refreshFact: (id: string) => request<Run>(`/facts/${id}/refresh`, { method: "POST" }),
  createFact: (
    universityId: string,
    payload: { field_key?: string; label?: string; category?: string; value: string }
  ) =>
    request<Fact>(`/universities/${universityId}/facts`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  ask: (universityId: string, question: string) =>
    request<Run>(`/universities/${universityId}/ask`, {
      method: "POST",
      body: JSON.stringify({ question }),
    }),
  getRun: (id: string) => request<Run>(`/runs/${id}`),

  listNotes: (universityId: string) => request<Note[]>(`/universities/${universityId}/notes`),
  createNote: (universityId: string, body: string, kind: NoteKind = "note") =>
    request<Note>(`/universities/${universityId}/notes`, {
      method: "POST",
      body: JSON.stringify({ body, kind }),
    }),
  deleteNote: (id: string) => request<void>(`/notes/${id}`, { method: "DELETE" }),

  inbox: () => request<InboxItem[]>("/inbox"),
};
