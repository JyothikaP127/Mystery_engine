/** Shared button styles for the investigation screens. */
const base =
  "inline-flex min-h-10 items-center justify-center rounded-sm border px-4 py-2 font-mono text-xs uppercase tracking-[0.16em] transition focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brass disabled:cursor-not-allowed disabled:opacity-40";

export const primaryButton = `${base} border-brass bg-brass text-ink hover:bg-brass/90`;
export const secondaryButton = `${base} border-brass/60 text-brass hover:bg-brass hover:text-ink disabled:hover:bg-transparent disabled:hover:text-brass`;
export const quietButton = `${base} border-paper/20 text-paper-muted hover:border-paper/50 hover:text-paper`;
export const smallButton =
  "rounded-sm border border-paper/20 px-2 py-1 font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted transition hover:border-brass/60 hover:text-brass focus-visible:outline-2 focus-visible:outline-brass";
