import { useState } from "react";
import { useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type NoteKind } from "../lib/api";
import Infobox from "../components/Infobox";
import BriefCard from "../components/BriefCard";
import NotesStream from "../components/NotesStream";

export default function UniversityProfilePage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const [question, setQuestion] = useState("");

  const { data: profile, isLoading } = useQuery({
    queryKey: ["university", id],
    queryFn: () => api.getUniversity(id),
    // poll while an agent run is in flight so results appear as they land
    refetchInterval: (query) => {
      const status = query.state.data?.latest_run?.status;
      return status === "queued" || status === "running" ? 2000 : false;
    },
  });

  const invalidate = () => qc.invalidateQueries({ queryKey: ["university", id] });

  const verify = useMutation({ mutationFn: api.verifyFact, onSuccess: invalidate });
  const edit = useMutation({
    mutationFn: ({ factId, value }: { factId: string; value: string }) => api.updateFact(factId, value),
    onSuccess: invalidate,
  });
  const resolve = useMutation({
    mutationFn: ({ factId, sourceId }: { factId: string; sourceId: string }) =>
      api.resolveConflict(factId, { source_id: sourceId }),
    onSuccess: invalidate,
  });
  const refresh = useMutation({ mutationFn: api.refreshFact, onSuccess: invalidate });
  const fillGap = useMutation({
    mutationFn: (p: { field_key: string; label: string; category: string; value: string }) =>
      api.createFact(id, p),
    onSuccess: invalidate,
  });
  const ask = useMutation({
    mutationFn: (q: string) => api.ask(id, q),
    onSuccess: () => {
      setQuestion("");
      invalidate();
    },
  });
  const addNote = useMutation({
    mutationFn: ({ body, kind }: { body: string; kind: NoteKind }) => api.createNote(id, body, kind),
    onSuccess: invalidate,
  });
  const deleteNote = useMutation({ mutationFn: api.deleteNote, onSuccess: invalidate });

  if (isLoading || !profile) return <p className="text-sm text-slate-400">Loading…</p>;

  const { university, categories, notes, latest_run } = profile;
  const running = latest_run?.status === "queued" || latest_run?.status === "running";
  const fieldCategories = categories
    .map((g) => ({ ...g, fields: g.fields.filter((f) => f.content_type === "field") }))
    .filter((g) => g.fields.length > 0);
  // Ask-box answers land in the "Q&A" category — surface them in their own
  // section rather than mixed into the base briefs, so they're easy to find.
  const qaSlots = categories.flatMap((g) => g.fields).filter((f) => f.category === "Q&A" && f.fact);
  const briefs = categories.flatMap((g) =>
    g.fields.filter((f) => f.content_type === "brief" && f.category !== "Q&A")
  );
  const askRun = latest_run?.trigger === "ask" ? latest_run : null;
  const askAnswered = askRun ? qaSlots.some((s) => s.label === askRun.question) : false;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{university.name}</h1>
        <a
          href={university.official_url}
          target="_blank"
          rel="noreferrer"
          className="text-sm text-blue-600 hover:underline"
        >
          {university.official_url}
        </a>
        <span className="ml-3 rounded-full bg-slate-100 px-2 py-0.5 text-xs capitalize text-slate-600">
          {university.pipeline_stage}
        </span>
      </div>

      {running && (
        <div className="flex items-center gap-2 rounded-md border border-blue-200 bg-blue-50 px-4 py-2 text-sm text-blue-700">
          <span className="animate-pulse">●</span> Research agent is working — results appear below as
          unverified proposals…
        </div>
      )}
      {latest_run?.status === "failed" && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700">
          Last research run failed: {latest_run.error}
        </div>
      )}
      {latest_run?.status === "succeeded" && latest_run.result_summary && (
        <p className="text-xs text-slate-400">Last run: {latest_run.result_summary}</p>
      )}

      <div className="flex gap-2">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && question.trim() && ask.mutate(question.trim())}
          placeholder='Ask anything — "Is there an airport shuttle?" — the answer is saved with sources'
          className="flex-1 rounded-md border border-slate-300 px-3 py-2 text-sm"
        />
        <button
          onClick={() => question.trim() && ask.mutate(question.trim())}
          disabled={ask.isPending || running}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
        >
          Ask
        </button>
      </div>

      {askRun?.status === "succeeded" && !askAnswered && (
        <div className="rounded-md border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-700">
          No answer found for “{askRun.question}” on the crawled pages. Configure a search provider
          (SearXNG or Tavily) to look beyond the site, or add the answer manually below.
        </div>
      )}

      {qaSlots.length > 0 && (
        <section className="space-y-3">
          <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-400">
            Questions &amp; answers
          </h3>
          {qaSlots.map((slot) => (
            <BriefCard
              key={slot.key}
              slot={slot}
              defaultOpen={slot.label === askRun?.question}
              onVerify={(factId) => verify.mutate(factId)}
            />
          ))}
        </section>
      )}

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          {fieldCategories.map((group) => (
            <Infobox
              key={group.category}
              category={group.category}
              fields={group.fields}
              onVerify={(factId) => verify.mutate(factId)}
              onEdit={(factId, value) => edit.mutate({ factId, value })}
              onResolve={(factId, sourceId) => resolve.mutate({ factId, sourceId })}
              onRefresh={(factId) => refresh.mutate(factId)}
              onFillGap={(field_key, label, category, value) =>
                fillGap.mutate({ field_key, label, category, value })
              }
            />
          ))}
        </div>
        <div className="space-y-4">
          <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-400">Briefs</h3>
          {briefs.map((slot) => (
            <BriefCard key={slot.key} slot={slot} onVerify={(factId) => verify.mutate(factId)} />
          ))}
          <NotesStream
            notes={notes}
            onAdd={(body, kind) => addNote.mutate({ body, kind })}
            onDelete={(noteId) => deleteNote.mutate(noteId)}
          />
        </div>
      </div>
    </div>
  );
}
