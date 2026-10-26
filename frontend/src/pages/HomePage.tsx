import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router";

import { listPuzzles, type PuzzleSummary } from "../api/arena";
import { listCases, type CaseSummary } from "../api/cases";
import { ApiError } from "../api/http";
import { BRAND } from "../app/brand";
import { useDocumentTitle } from "../app/DocumentTitle";
import { primaryButton, secondaryButton } from "../components/buttons";
import { Wordmark } from "../components/Logo";
import { DifficultyBadge, typeLabel } from "../features/arena/labels";
import { useFeatures } from "../features/flags/FeaturesProvider";
import { pickFeatured } from "./featured";

const FEATURED_COUNT = 3;

type Experience = { mode: string; title: string; body: string; href: string; linkLabel: string; icon: ReactNode };

const iconProps = {
  viewBox: "0 0 24 24",
  className: "h-6 w-6",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.5,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": true,
} as const;

const experiences: Experience[] = [
  {
    mode: "Solve",
    title: "Logic Puzzle Arena",
    body: "Challenge your reasoning, uncover patterns, and solve logic puzzles.",
    href: "/arena",
    linkLabel: "Open the Arena →",
    // A logic grid with one deduced cell.
    icon: (
      <svg {...iconProps}>
        <rect x="3.5" y="3.5" width="17" height="17" rx="1.5" />
        <path d="M9.17 3.5v17M14.83 3.5v17M3.5 9.17h17M3.5 14.83h17" opacity="0.55" />
        <rect x="9.9" y="9.9" width="4.2" height="4.2" fill="currentColor" stroke="none" />
      </svg>
    ),
  },
  {
    mode: "Investigate",
    title: "Detective Cases",
    body: "Investigate evidence, connect clues, and discover what really happened.",
    href: "/cases",
    linkLabel: "Open the case files →",
    // Three clues joined by a thread.
    icon: (
      <svg {...iconProps}>
        <path d="M6 7l6 10 6-8" opacity="0.55" />
        <circle cx="6" cy="7" r="2.25" />
        <circle cx="12" cy="17" r="2.25" />
        <circle cx="18" cy="9" r="2.25" fill="currentColor" />
      </svg>
    ),
  },
  {
    mode: "Create",
    title: "Mystery Lab",
    body: "Create, test, and publish your own puzzles and challenges.",
    href: "/lab",
    linkLabel: "Open the Lab →",
    // A flask, for the laboratory.
    icon: (
      <svg {...iconProps}>
        <path d="M9.5 3.5h5M10.5 3.5v5.2L5.2 18.3A1.5 1.5 0 0 0 6.5 20.5h11a1.5 1.5 0 0 0 1.3-2.2l-5.3-9.6V3.5" />
        <path d="M7.6 14.5h8.8" opacity="0.55" />
      </svg>
    ),
  },
];

/** The large mark beside the hero: a lens over a maze, with the route to a clue marked in gold. */
function HeroEmblem() {
  return (
    <svg viewBox="0 0 240 240" className="h-full w-full" fill="none" aria-hidden="true">
      <defs>
        <clipPath id="hero-lens">
          <circle cx="104" cy="104" r="74" />
        </clipPath>
        <radialGradient id="hero-glow">
          <stop offset="0" stopColor="#d9b45a" stopOpacity="0.16" />
          <stop offset="1" stopColor="#d9b45a" stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle cx="104" cy="104" r="104" fill="url(#hero-glow)" />
      <g clipPath="url(#hero-lens)" className="stroke-paper/25" strokeWidth="3" strokeLinecap="round">
        <path d="M24 48h96M144 48v48M48 72h48v24M120 72h48M72 96v48h24M24 120h24M120 96v24h48M48 144v24h48M120 144h24v48M168 120v48M72 192h24" />
      </g>
      <g clipPath="url(#hero-lens)" className="stroke-brass" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" strokeDasharray="2 7">
        <path d="M30 60h102v24H60v24h24v24h48v24H108" />
      </g>
      <circle cx="108" cy="156" r="6" className="fill-brass" />
      <circle cx="104" cy="104" r="74" className="stroke-brass" strokeWidth="7" />
      <circle cx="104" cy="104" r="84" className="stroke-brass/25" strokeWidth="1" />
      <path d="M160 160l50 50" className="stroke-brass" strokeWidth="16" strokeLinecap="round" />
    </svg>
  );
}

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
  "flex h-full flex-col rounded-sm border border-paper/10 bg-ink-raised/60 p-5 shadow-[0_1px_0_0_rgba(237,231,218,0.06)_inset] transition hover:border-brass/40";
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
  useDocumentTitle();

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6 sm:py-16">
      <div className="grid items-center gap-10 lg:grid-cols-[minmax(0,1fr)_17rem]">
        <div className="max-w-3xl">
          <p className="font-mono text-xs uppercase tracking-[0.24em] text-brass">Logic · Evidence · Invention</p>
          <h1 className="mt-4">
            <Wordmark className="text-4xl leading-none tracking-[0.06em] text-paper sm:text-6xl" />
          </h1>
          <p className="mt-5 font-display text-xl italic leading-snug text-paper sm:text-2xl">{BRAND.tagline}</p>
          <p className="mt-4 max-w-prose text-base leading-relaxed text-paper-muted sm:text-lg">
            Solve logic puzzles and investigate detective mysteries
            {lab === "on" ? ", then create and publish puzzles of your own" : ""}. Every puzzle and case is checked by a
            solver, so every solution is proven, not assumed.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link to="/arena" className={primaryButton}>
              Enter the Arena
            </Link>
            <Link to="/cases" className={secondaryButton}>
              Investigate a case
            </Link>
          </div>
        </div>
        <div className="hidden h-68 w-68 lg:block">
          <HeroEmblem />
        </div>
      </div>

      <section aria-labelledby="paths-heading" className="mt-14">
        <h2 id="paths-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-paper-muted">
          {shown.length === 3 ? "Three ways in" : "Two ways in"}
        </h2>
        <ul className={`mt-4 grid gap-4 sm:grid-cols-2 ${shown.length > 2 ? "lg:grid-cols-3" : ""}`}>
          {shown.map((e) => (
            <li key={e.href}>
              <article className="flex h-full flex-col rounded-sm border border-paper/10 bg-ink-raised/60 p-5 transition hover:border-brass/45 motion-safe:hover:-translate-y-0.5">
                <div className="flex items-center justify-between gap-3">
                  <span className="flex h-11 w-11 items-center justify-center rounded-sm border border-brass/35 bg-brass/5 text-brass">
                    {e.icon}
                  </span>
                  <span className="font-mono text-[0.65rem] uppercase tracking-[0.2em] text-paper-muted">{e.mode}</span>
                </div>
                <h3 className="mt-4 font-display text-xl text-paper">{e.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-paper-muted">{e.body}</p>
                <Link to={e.href} className={cardLink}>
                  {e.linkLabel}
                </Link>
              </article>
            </li>
          ))}
        </ul>
      </section>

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
