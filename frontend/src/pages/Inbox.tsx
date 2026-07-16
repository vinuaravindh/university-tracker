import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../lib/api";
import VerifyBadge from "../components/VerifyBadge";

export default function InboxPage() {
  const qc = useQueryClient();
  const { data: items, isLoading } = useQuery({ queryKey: ["inbox"], queryFn: api.inbox });

  const verify = useMutation({
    mutationFn: api.verifyFact,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["inbox"] }),
  });

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight">Review inbox</h1>
      <p className="mt-1 text-sm text-slate-500">
        Facts the agents collected that need your attention — confirm, edit on the profile, or resolve
        conflicts.
      </p>
      {isLoading && <p className="mt-4 text-sm text-slate-400">Loading…</p>}
      <ul className="mt-4 space-y-2">
        {items?.map((item) => (
          <li
            key={item.fact.id}
            className="flex items-start gap-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
          >
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2 text-xs text-slate-400">
                <Link to={`/universities/${item.university_id}`} className="font-medium text-slate-600 hover:underline">
                  {item.university_name}
                </Link>
                <span>·</span>
                <span>{item.category}</span>
              </div>
              <p className="mt-1 text-sm font-medium">{item.field_label}</p>
              <p className="truncate text-sm text-slate-600">{item.fact.value}</p>
              {item.fact.sources[0] && (
                <a
                  href={item.fact.sources[0].source_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-xs text-blue-600 hover:underline"
                >
                  open source ↗
                </a>
              )}
            </div>
            <div className="flex shrink-0 flex-col items-end gap-2">
              <VerifyBadge
                state={item.fact.verification_state}
                onVerify={() => verify.mutate(item.fact.id)}
              />
              {item.fact.verification_state === "conflicting" && (
                <Link
                  to={`/universities/${item.university_id}`}
                  className="text-xs text-slate-500 hover:underline"
                >
                  resolve on profile →
                </Link>
              )}
            </div>
          </li>
        ))}
      </ul>
      {items?.length === 0 && (
        <p className="mt-6 text-sm italic text-slate-400">Inbox zero — everything is reviewed. ✓</p>
      )}
    </div>
  );
}
