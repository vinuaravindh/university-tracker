import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type PipelineStage } from "../lib/api";

const STAGES: PipelineStage[] = ["researching", "shortlisted", "applying", "submitted", "decision"];

export default function Dashboard() {
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: universities, isLoading } = useQuery({
    queryKey: ["universities"],
    queryFn: api.listUniversities,
  });

  const create = useMutation({
    mutationFn: (officialUrl: string) => api.createUniversity(officialUrl),
    onSuccess: (data) => {
      qc.invalidateQueries({ queryKey: ["universities"] });
      navigate(`/universities/${data.university.id}`);
    },
    onError: (e: Error) => setError(e.message),
  });

  const setStage = useMutation({
    mutationFn: ({ id, stage }: { id: string; stage: PipelineStage }) =>
      api.updateUniversity(id, { pipeline_stage: stage }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["universities"] }),
  });

  const remove = useMutation({
    mutationFn: api.deleteUniversity,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["universities"] }),
  });

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
        <h2 className="text-base font-semibold">Add a university</h2>
        <p className="mt-1 text-sm text-slate-500">
          Paste the official homepage URL — the research agent crawls the site and fills the base
          profile with sourced, unverified proposals for you to review.
        </p>
        <div className="mt-3 flex gap-2">
          <input
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && url.trim() && create.mutate(url.trim())}
            placeholder="https://www.university.edu"
            className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            onClick={() => url.trim() && create.mutate(url.trim())}
            disabled={create.isPending}
            className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
          >
            {create.isPending ? "Adding…" : "Add & research"}
          </button>
        </div>
        {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      </section>

      <section>
        <h2 className="mb-3 text-base font-semibold">Your universities</h2>
        {isLoading && <p className="text-sm text-slate-400">Loading…</p>}
        <div className="grid gap-3 sm:grid-cols-2">
          {universities?.map((u) => (
            <div key={u.id} className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-start justify-between gap-2">
                <Link to={`/universities/${u.id}`} className="font-medium hover:underline">
                  {u.name}
                </Link>
                <button
                  onClick={() => confirm(`Delete ${u.name} and everything collected?`) && remove.mutate(u.id)}
                  className="text-xs text-slate-300 hover:text-red-600"
                >
                  delete
                </button>
              </div>
              <p className="truncate text-xs text-slate-400">{u.official_url}</p>
              <div className="mt-3 flex items-center justify-between">
                <select
                  value={u.pipeline_stage}
                  onChange={(e) => setStage.mutate({ id: u.id, stage: e.target.value as PipelineStage })}
                  className="rounded-md border border-slate-200 px-2 py-1 text-xs capitalize"
                >
                  {STAGES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
                <span className="text-xs text-slate-500">
                  {u.facts_total} facts
                  {u.facts_unverified > 0 && (
                    <span className="ml-1 rounded-full bg-amber-100 px-2 py-0.5 text-amber-700">
                      {u.facts_unverified} to review
                    </span>
                  )}
                </span>
              </div>
            </div>
          ))}
        </div>
        {universities?.length === 0 && (
          <p className="text-sm italic text-slate-400">Nothing yet — add your first university above.</p>
        )}
      </section>
    </div>
  );
}
