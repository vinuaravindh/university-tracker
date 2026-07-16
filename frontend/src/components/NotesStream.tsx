import { useState } from "react";
import type { Note, NoteKind } from "../lib/api";

export default function NotesStream({
  notes,
  onAdd,
  onDelete,
}: {
  notes: Note[];
  onAdd: (body: string, kind: NoteKind) => void;
  onDelete: (id: string) => void;
}) {
  const [body, setBody] = useState("");
  const [kind, setKind] = useState<NoteKind>("note");

  const submit = () => {
    if (!body.trim()) return;
    onAdd(body.trim(), kind);
    setBody("");
  };

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <h3 className="mb-2 text-sm font-semibold uppercase tracking-wide text-slate-400">
        My notes & questions
      </h3>
      <p className="mb-3 text-xs text-slate-400">
        Your own thoughts — kept separate from collected facts.
      </p>
      <div className="mb-4 flex gap-2">
        <select
          value={kind}
          onChange={(e) => setKind(e.target.value as NoteKind)}
          className="rounded-md border border-slate-300 px-2 py-1 text-sm"
        >
          <option value="note">Note</option>
          <option value="question">Question to ask</option>
        </select>
        <input
          value={body}
          onChange={(e) => setBody(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
          placeholder={kind === "note" ? "Add a note…" : "Something to email admissions about…"}
          className="flex-1 rounded-md border border-slate-300 px-3 py-1 text-sm"
        />
        <button onClick={submit} className="rounded-md bg-slate-900 px-3 py-1 text-sm text-white">
          Add
        </button>
      </div>
      <ul className="space-y-2">
        {notes.map((n) => (
          <li key={n.id} className="group flex items-start gap-2 rounded-md bg-slate-50 px-3 py-2">
            <span className="mt-0.5 text-xs">{n.kind === "question" ? "❓" : "📝"}</span>
            <div className="min-w-0 flex-1">
              <p className="text-sm text-slate-700">{n.body}</p>
              <p className="text-xs text-slate-400">{new Date(n.created_at).toLocaleString()}</p>
            </div>
            <button
              onClick={() => onDelete(n.id)}
              className="invisible text-xs text-slate-400 hover:text-red-600 group-hover:visible"
            >
              delete
            </button>
          </li>
        ))}
        {notes.length === 0 && <p className="text-sm italic text-slate-300">No notes yet.</p>}
      </ul>
    </section>
  );
}
