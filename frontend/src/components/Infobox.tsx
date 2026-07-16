import { useState } from "react";
import type { Fact, FactSource, FieldSlot } from "../lib/api";
import VerifyBadge from "./VerifyBadge";

interface Props {
  category: string;
  fields: FieldSlot[];
  onVerify: (factId: string) => void;
  onEdit: (factId: string, value: string) => void;
  onResolve: (factId: string, sourceId: string) => void;
  onRefresh: (factId: string) => void;
  onFillGap: (fieldKey: string, label: string, category: string, value: string) => void;
}

function SourceList({ fact, onResolve }: { fact: Fact; onResolve: (sourceId: string) => void }) {
  const conflicting = fact.verification_state === "conflicting";
  return (
    <div className="mt-2 space-y-2 rounded-md bg-slate-50 p-3 text-xs">
      {fact.sources.length === 0 && <p className="text-slate-400">No sources (manually added).</p>}
      {fact.sources.map((s: FactSource) => (
        <div key={s.id} className="border-l-2 border-slate-300 pl-2">
          {s.excerpt && <p className="italic text-slate-600">“{s.excerpt}”</p>}
          <div className="mt-1 flex items-center gap-2">
            <a
              href={s.source_url}
              target="_blank"
              rel="noreferrer"
              className="truncate text-blue-600 hover:underline"
            >
              {s.source_url}
            </a>
            <span className="text-slate-400">{new Date(s.created_at).toLocaleDateString()}</span>
            {conflicting && s.extracted_value && (
              <button
                onClick={() => onResolve(s.id)}
                className="rounded bg-slate-900 px-2 py-0.5 text-white hover:bg-slate-700"
              >
                Accept “{s.extracted_value.slice(0, 40)}”
              </button>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}

function FieldRow({
  slot,
  onVerify,
  onEdit,
  onResolve,
  onRefresh,
  onFillGap,
}: { slot: FieldSlot } & Omit<Props, "category" | "fields">) {
  const [showSources, setShowSources] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const fact = slot.fact;

  const startEdit = () => {
    setDraft(fact?.value ?? "");
    setEditing(true);
  };
  const commit = () => {
    if (draft.trim()) {
      if (fact) onEdit(fact.id, draft.trim());
      else onFillGap(slot.key, slot.label, slot.category, draft.trim());
    }
    setEditing(false);
  };

  return (
    <div className="border-b border-slate-100 py-2 last:border-0">
      <div className="flex items-start gap-3">
        <div className="w-48 shrink-0 pt-0.5 text-sm font-medium text-slate-500" title={slot.description ?? ""}>
          {slot.label}
        </div>
        <div className="min-w-0 flex-1">
          {editing ? (
            <div className="flex gap-2">
              <input
                autoFocus
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && commit()}
                className="w-full rounded-md border border-slate-300 px-2 py-1 text-sm"
              />
              <button onClick={commit} className="rounded-md bg-slate-900 px-3 py-1 text-sm text-white">
                Save
              </button>
              <button onClick={() => setEditing(false)} className="text-sm text-slate-500">
                Cancel
              </button>
            </div>
          ) : fact ? (
            <p
              className={`cursor-pointer text-sm ${
                fact.verification_state === "unverified" ? "text-slate-500" : "text-slate-900"
              }`}
              onClick={startEdit}
              title="Click to edit"
            >
              {fact.value ?? "—"}
            </p>
          ) : (
            <p className="cursor-pointer text-sm italic text-slate-300 hover:text-slate-500" onClick={startEdit}>
              — not found yet · click to add
            </p>
          )}
          {fact && showSources && <SourceList fact={fact} onResolve={(sid) => onResolve(fact.id, sid)} />}
        </div>
        {fact && (
          <div className="flex shrink-0 items-center gap-2">
            {fact.verification_state === "stale" && (
              <button
                onClick={() => onRefresh(fact.id)}
                className="rounded-md border border-amber-300 px-2 py-0.5 text-xs text-amber-700 hover:bg-amber-50"
                title="Re-run the agent on this field"
              >
                Refresh
              </button>
            )}
            <button
              onClick={() => setShowSources((v) => !v)}
              className="text-xs text-slate-400 hover:text-slate-700"
            >
              {fact.sources.length} src
            </button>
            <VerifyBadge state={fact.verification_state} onVerify={() => onVerify(fact.id)} />
          </div>
        )}
      </div>
    </div>
  );
}

export default function Infobox(props: Props) {
  const { category, fields } = props;
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <h3 className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-400">{category}</h3>
      {fields.map((slot) => (
        <FieldRow key={slot.key} slot={slot} {...props} />
      ))}
    </section>
  );
}
