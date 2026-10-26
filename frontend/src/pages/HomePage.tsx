import { Link } from "react-router";

import { useFeatures } from "../features/flags/FeaturesProvider";
import { SystemStatus } from "../features/status/SystemStatus";

const experiences: { code: string; title: string; body: string; phase?: string; href?: string; linkLabel?: string }[] = [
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

export function HomePage() {
  const { lab } = useFeatures();
  const shown = experiences.filter((e) => e.href !== "/lab" || lab === "on");
  return (
    <div className="mx-auto grid max-w-5xl gap-10 px-4 py-10 sm:px-6 sm:py-14 lg:grid-cols-[1.15fr_1fr] lg:gap-12">
      <div>
        <p className="font-mono text-xs uppercase tracking-[0.24em] text-brass">Logic · Evidence · Deduction</p>
        <h1 className="mt-3 font-display text-4xl leading-tight text-paper sm:text-5xl">Mystery Engine</h1>
        <p className="mt-4 max-w-prose text-base leading-relaxed text-paper-muted sm:text-lg">
          A home for logic puzzles and detective cases where every clue counts and every solution is proven, not
          assumed.
        </p>

        <h2 className="mt-10 font-mono text-xs uppercase tracking-[0.2em] text-paper-muted">Experiences</h2>
        <ul className="mt-3 space-y-3">
          {shown.map((e) => (
            <li key={e.code} className="flex gap-4 rounded-sm border border-paper/10 bg-ink-raised/50 p-4">
              <span
                aria-hidden="true"
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border border-brass/40 font-display text-lg text-brass"
              >
                {e.code}
              </span>
              <div>
                <div className="flex flex-wrap items-baseline gap-x-3">
                  <h3 className="font-display text-lg text-paper">{e.title}</h3>
                  {e.href ? (
                    <Link
                      to={e.href}
                      className="font-mono text-[0.65rem] uppercase tracking-wider text-brass underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-brass"
                    >
                      {e.linkLabel}
                    </Link>
                  ) : (
                    <span className="font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">
                      Coming in {e.phase}
                    </span>
                  )}
                </div>
                <p className="mt-1 text-sm leading-relaxed text-paper-muted">{e.body}</p>
              </div>
            </li>
          ))}
        </ul>
      </div>

      <div className="lg:pt-16">
        <SystemStatus />
      </div>
    </div>
  );
}
