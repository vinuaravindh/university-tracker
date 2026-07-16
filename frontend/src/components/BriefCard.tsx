import { useState } from "react";
import type { FieldSlot } from "../lib/api";
import VerifyBadge from "./VerifyBadge";

export default function BriefCard({
  slot,
  onVerify,
  defaultOpen = false,
}: {
  slot: FieldSlot;
  onVerify: (factId: string) => void;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const fact = slot.fact;

  return (
    <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
      <button
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left"
      >
        <div className="min-w-0">
          <p className="text-sm font-semibold">{slot.label}</p>
          {!open && fact?.value && (
            <p className="truncate text-xs text-slate-400">{fact.value.slice(0, 120)}</p>
          )}
          {!fact && <p className="text-xs italic text-slate-300">not researched yet</p>}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {fact && <VerifyBadge state={fact.verification_state} onVerify={() => onVerify(fact.id)} />}
          <span className="text-slate-400">{open ? "▾" : "▸"}</span>
        </div>
      </button>
      {open && fact && (
        <div className="border-t border-slate-100 px-4 py-3">
          <p className="whitespace-pre-wrap text-sm text-slate-700">{fact.value}</p>
          {fact.sources.length > 0 && (
            <div className="mt-3 space-y-1 text-xs">
              <p className="font-medium text-slate-400">Sources</p>
              {fact.sources.map((s) => (
                <div key={s.id}>
                  {s.excerpt && <span className="italic text-slate-500">“{s.excerpt}” — </span>}
                  <a href={s.source_url} target="_blank" rel="noreferrer" className="text-blue-600 hover:underline">
                    {s.source_url}
                  </a>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
