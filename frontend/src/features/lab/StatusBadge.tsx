import type { DraftStatus } from "../../api/lab";

/** Status label with a text label and symbol, so colour is never the only signal. */
const STATUS: Record<DraftStatus, { label: string; symbol: string; style: string }> = {
  VALIDATION_NEEDED: { label: "Validation needed", symbol: "○", style: "border-paper/30 text-paper-muted" },
  INVALID: { label: "Invalid definition", symbol: "!", style: "border-evidence/60 text-evidence" },
  INCONSISTENT: { label: "Inconsistent", symbol: "✕", style: "border-evidence/60 text-evidence" },
  MULTIPLE: { label: "Multiple solutions", symbol: "≠", style: "border-brass/60 text-brass" },
  UNVERIFIED: { label: "Unverified", symbol: "?", style: "border-brass/60 text-brass" },
  UNIQUE: { label: "Unique, proven", symbol: "✓", style: "border-verdigris/60 text-verdigris" },
};

export function StatusBadge({ status }: { status: DraftStatus }) {
  const s = STATUS[status];
  return (
    <span className={`inline-flex items-center gap-1 rounded-sm border px-2 py-0.5 font-mono text-[0.65rem] uppercase tracking-wider ${s.style}`}>
      <span aria-hidden="true">{s.symbol}</span>
      {s.label}
    </span>
  );
}
