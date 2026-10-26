import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router";

import { listPuzzles, type PuzzleSummary } from "../api/arena";
import { listCases, type CaseSummary } from "../api/cases";
import { ApiError } from "../api/http";
import { secondaryButton } from "../components/buttons";
import { DifficultyBadge, typeLabel } from "../features/arena/labels";
import { useFeatures } from "../features/flags/FeaturesProvider";
import { pickFeatured } from "./featured";

const FEATURED_COUNT = 3;

const experiences: { code: string; title: string; body: string; href: string; linkLabel: string }[] = [
  {
    code: "A",
    title: "Logic Puzzle Arena",
    body: "Grid, ordering, and truth-and-lie puzzles with notes, answer checks, and hints drawn from real deductions.",
    href: "/arena",
    linkLabel: "Open the Arena →",
  },
  {
    code: "B",
    title: "Detective Mysteries",
    body: "Original cases with suspects, alibis, evidence, and timelines, where every accusation is checked against the facts.",
    href: "/cases",
    linkLabel: "Open the case files →",
  },
  {
    code: "C",
    title: "Mystery Lab",
    body: "Write your own puzzles, check them for contradictions, and confirm that there is exactly one solution.",
    href: "/lab",
    linkLabel: "Open the Lab →",
  },
];

type ListState<T> = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; items: T[]; total: number };

/** Loads one published list for the home page. A failure stays inside its own section. */
function useList<T>(load: (signal: AbortSignal) => Promise<{ items: T[]; total: number }>, fallback: string) {
  const [state, setState] = useState<ListState<T>>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState({ kind: "loading" });
    load(controller.signal)
      .then((data) => {
        if (!Array.isArray(data?.items)) throw new Error(fallback);
        setState({ kind: "ready", items: data.items, total: typeof data.total === "number" ? data.total : data.items.length });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setState({ kind: "error", message: error instanceof ApiError ? error.message : fallback });
      });
    return () => controller.abort();
  }, [attempt, load, fallback]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { state, retry };
}

function FeaturedSection<T>({
  id,
  kicker,
  title,
  allHref,
  allLabel,
  state,
  retry,
  loadingText,
  emptyText,
  render,
}: {
  id: string;
  kicker: string;
  title: string;
  allHref: string;
  allLabel: (total: number) => string;
  state: ListState<T>;
  retry: () => void;
  loadingText: string;
  emptyText: string;
  render: (item: T) => ReactNode;
}) {
  const featured = state.kind === "ready" ? pickFeatured(state.items as (T & { difficulty: string })[], FEATURED_COUNT) : [];
  return (
    <section aria-labelledby={id} aria-busy={state.kind === "loading"} className="mt-12">
      <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2">
        <div>
          <p className="font-mono text-[0.7rem] uppercase tracking-[0.2em] text-brass/80">{kicker}</p>
          <h2 id={id} className="mt-1 font-display text-2xl text-paper sm:text-3xl">
            {title}
          </h2>
        </div>
        {state.kind === "ready" && state.total > 0 && (
          <Link
            to={allHref}
            className="font-mono text-xs uppercase tracking-wider text-brass underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-brass"
          >
            {allLabel(state.total)}
          </Link>
        )}
      </div>

      <div className="mt-4">
        {state.kind === "loading" && (
          <ul aria-hidden="true" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: FEATURED_COUNT }, (_, i) => (
              <li key={i} className="h-44 animate-pulse rounded-sm border border-paper/10 bg-ink-raised/40" />
            ))}
          </ul>
        )}
        {state.kind === "loading" && (
          <p role="status" className="sr-only">
            {loadingText}
          </p>
        )}
        {state.kind === "error" && (
          <div role="alert" className="rounded-sm border border-evidence/50 p-4">
            <p className="text-paper">{state.message}</p>
            <button type="button" onClick={retry} className={`${secondaryButton} mt-3`}>
              Try again
            </button>
          </div>
        )}
        {state.kind === "ready" && featured.length === 0 && (
          <p role="status" className="rounded-sm border border-paper/15 p-4 text-paper-muted">
            {emptyText}
          </p>
        )}
        {featured.length > 0 && <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{featured.map(render)}</ul>}
      </div>
    </section>
  );
}

const cardClass =
  "flex h-full flex-col rounded-sm border border-paper/10 bg-ink-raised/60 p-5 shadow-[0_1px_0_0_rgba(243,237,225,0.06)_inset] transition hover:border-brass/40";
const cardLink =
  "mt-auto inline-block pt-4 font-mono text-[0.7rem] uppercase tracking-wider text-brass underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-brass";

function PuzzleCard({ puzzle }: { puzzle: PuzzleSummary }) {
  return (
    <li>
      <article className={cardClass}>
        <div className="flex flex-wrap items-center gap-2">
          <DifficultyBadge difficulty={puzzle.difficulty} />
          <span className="font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">{typeLabel(puzzle.puzzle_type)}</span>
        </div>
        <h3 className="mt-3 font-display text-xl leading-snug text-paper">{puzzle.title}</h3>
        <p className="mt-2 text-sm leading-relaxed text-paper-muted">{puzzle.summary}</p>
        <p className="mt-3 font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">
          {puzzle.size_label} · {puzzle.clue_count} clues
        </p>
        <Link to={`/arena/${puzzle.slug}`} className={cardLink} aria-label={`Solve ${puzzle.title}`}>
          Solve the puzzle →
        </Link>
      </article>
    </li>
  );
}

function CaseCard({ item }: { item: CaseSummary }) {
  return (
    <li>
      <article className={cardClass}>
        <div className="flex flex-wrap items-center gap-2">
          <DifficultyBadge difficulty={item.difficulty} />
          <span className="font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">{item.setting}</span>
        </div>
        <h3 className="mt-3 font-display text-xl leading-snug text-paper">{item.title}</h3>
        <p className="mt-2 text-sm leading-relaxed text-paper-muted">{item.summary}</p>
        <p className="mt-3 font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">
          {item.suspect_count} suspects · {item.evidence_count} pieces of evidence
        </p>
        <Link to={`/cases/${item.slug}`} className={cardLink} aria-label={`Open ${item.title}`}>
          Open the case →
        </Link>
      </article>
    </li>
  );
}

export function HomePage() {
  const { lab } = useFeatures();
  const shown = experiences.filter((e) => e.href !== "/lab" || lab === "on");
  const puzzles = useList<PuzzleSummary>(listPuzzles, "The featured puzzles could not be loaded.");
  const cases = useList<CaseSummary>(listCases, "The featured cases could not be loaded.");

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 sm:py-14">
      <div className="max-w-3xl">
        <p className="font-mono text-xs uppercase tracking-[0.24em] text-brass">Logic · Evidence · Deduction</p>
        <h1 className="mt-3 font-display text-4xl leading-tight text-paper sm:text-5xl">Mystery Engine</h1>
        <p className="mt-4 max-w-prose text-base leading-relaxed text-paper-muted sm:text-lg">
          A home for logic puzzles and detective cases where every clue counts and every solution is proven, not
          assumed.
        </p>
      </div>

      <h2 className="mt-10 font-mono text-xs uppercase tracking-[0.2em] text-paper-muted">Experiences</h2>
      <ul className={`mt-3 grid gap-3 sm:grid-cols-2 ${shown.length > 2 ? "lg:grid-cols-3" : ""}`}>
        {shown.map((e) => (
          <li key={e.code} className="flex gap-4 rounded-sm border border-paper/10 bg-ink-raised/50 p-4">
            <span
              aria-hidden="true"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border border-brass/40 font-display text-lg text-brass"
            >
              {e.code}
            </span>
            <div className="min-w-0">
              <h3 className="font-display text-lg text-paper">{e.title}</h3>
              <p className="mt-1 text-sm leading-relaxed text-paper-muted">{e.body}</p>
              <Link
                to={e.href}
                className="mt-2 inline-block font-mono text-[0.65rem] uppercase tracking-wider text-brass underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-brass"
              >
                {e.linkLabel}
              </Link>
            </div>
          </li>
        ))}
      </ul>

      <FeaturedSection
        id="featured-puzzles-heading"
        kicker="From the Arena"
        title="Featured puzzles"
        allHref="/arena"
        allLabel={(n) => `All ${n} puzzle${n === 1 ? "" : "s"} →`}
        state={puzzles.state}
        retry={puzzles.retry}
        loadingText="Loading featured puzzles…"
        emptyText="No puzzles have been published yet."
        render={(p) => <PuzzleCard key={p.slug} puzzle={p} />}
      />

      <FeaturedSection
        id="featured-cases-heading"
        kicker="From the case files"
        title="Featured cases"
        allHref="/cases"
        allLabel={(n) => `All ${n} case${n === 1 ? "" : "s"} →`}
        state={cases.state}
        retry={cases.retry}
        loadingText="Loading featured cases…"
        emptyText="No cases have been published yet."
        render={(c) => <CaseCard key={c.slug} item={c} />}
      />
    </div>
  );
}
