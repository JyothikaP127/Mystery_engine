import type { Difficulty } from "../../api/arena";

const TYPE_LABELS: Record<string, string> = {
  grid: "Logic grid",
  ordering: "Ordering",
  truth: "Truth & lies",
};

/** Unknown types still get a sensible label rather than breaking the page. */
export const typeLabel = (type: string) => TYPE_LABELS[type] ?? "Logic puzzle";

const DIFFICULTY_STYLES: Record<Difficulty, string> = {
  easy: "border-verdigris/50 text-verdigris",
  medium: "border-brass/60 text-brass",
  hard: "border-evidence/60 text-evidence",
};

export function DifficultyBadge({ difficulty }: { difficulty: Difficulty }) {
  return (
    <span
      className={`rounded-sm border px-2 py-0.5 font-mono text-[0.65rem] uppercase tracking-wider ${
        DIFFICULTY_STYLES[difficulty] ?? "border-paper/20 text-paper-muted"
      }`}
    >
      {difficulty}
    </span>
  );
}
