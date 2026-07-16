import type { VerificationState } from "../lib/api";

const STYLES: Record<VerificationState, { label: string; cls: string; icon: string }> = {
  unverified: { label: "Unverified", cls: "bg-slate-100 text-slate-500 border-slate-200", icon: "○" },
  verified: { label: "Verified", cls: "bg-emerald-50 text-emerald-700 border-emerald-200", icon: "✓" },
  stale: { label: "Stale — re-check", cls: "bg-amber-50 text-amber-700 border-amber-200", icon: "⟳" },
  conflicting: { label: "Conflicting", cls: "bg-red-50 text-red-700 border-red-200", icon: "⚠" },
};

export default function VerifyBadge({
  state,
  onVerify,
}: {
  state: VerificationState;
  onVerify?: () => void;
}) {
  const s = STYLES[state];
  const clickable = onVerify && state !== "verified" && state !== "conflicting";
  return (
    <button
      type="button"
      onClick={clickable ? onVerify : undefined}
      title={clickable ? "Mark as verified — I checked the source" : s.label}
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${s.cls} ${
        clickable ? "cursor-pointer hover:ring-2 hover:ring-emerald-200" : "cursor-default"
      }`}
    >
      <span>{s.icon}</span>
      {s.label}
    </button>
  );
}
