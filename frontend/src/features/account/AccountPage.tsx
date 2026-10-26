import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";

import { useDocumentTitle } from "../../app/DocumentTitle";
import { ApiError } from "../../api/http";
import { getDashboard, type Dashboard, type ProgressItem } from "../../api/progress";
import { quietButton, secondaryButton } from "../../components/buttons";
import { useAuth } from "../auth/AuthProvider";
import { useFeatures } from "../flags/FeaturesProvider";
import { RequireSignIn } from "./RequireSignIn";

type State = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; data: Dashboard };

const when = (iso: string) =>
  new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

export function AccountPage() {
  return (
    <RequireSignIn>
      <AccountOverview />
    </RequireSignIn>
  );
}

function AccountOverview() {
  const { user, signOut } = useAuth();
  const { lab } = useFeatures();
  const navigate = useNavigate();
  const [state, setState] = useState<State>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [signOutError, setSignOutError] = useState<string | null>(null);
  useDocumentTitle("Your account");
  const [signingOut, setSigningOut] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setState({ kind: "loading" });
    getDashboard(controller.signal)
      .then((data) => setState({ kind: "ready", data }))
      .catch((e: unknown) => {
        if (!controller.signal.aborted)
          setState({ kind: "error", message: e instanceof ApiError ? e.message : "Your progress could not be loaded." });
      });
    return () => controller.abort();
  }, [attempt]);

  const onSignOut = async () => {
    setSigningOut(true);
    setSignOutError(null);
    try {
      await signOut();
      navigate("/", { replace: true });
    } catch (e) {
      setSignOutError(e instanceof ApiError ? e.message : "Signing out failed. Please try again.");
      setSigningOut(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <p className="font-mono text-xs uppercase tracking-[0.24em] text-brass">Your account</p>
      <h1 className="mt-3 font-display text-4xl text-paper">{user?.display_name}</h1>
      <p className="mt-2 break-all text-sm text-paper-muted">{user?.email}</p>
      <nav aria-label="Account shortcuts" className="mt-5 flex flex-wrap gap-3">
        <Link to="/account/settings" className={quietButton}>
          Settings
        </Link>
        {lab === "on" && (
          <Link to="/lab" className={quietButton}>
            Your Lab drafts
          </Link>
        )}
        <button type="button" className={quietButton} onClick={onSignOut} disabled={signingOut}>
          {signingOut ? "Signing out…" : "Sign out"}
        </button>
      </nav>
      {signOutError && (
        <p role="alert" className="mt-3 rounded-sm border-l-2 border-evidence pl-3 text-sm text-paper">
          {signOutError}
        </p>
      )}

      <section aria-labelledby="progress-heading" aria-busy={state.kind === "loading"} className="mt-10">
        <h2 id="progress-heading" className="font-display text-2xl text-paper">
          Your progress
        </h2>
        {state.kind === "loading" && (
          <p role="status" className="mt-3 text-paper-muted">
            Loading your progress…
          </p>
        )}
        {state.kind === "error" && (
          <div role="alert" className="mt-3 rounded-sm border border-evidence/50 p-4">
            <p className="text-paper">{state.message}</p>
            <button type="button" className={`${secondaryButton} mt-3`} onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </button>
          </div>
        )}
        {state.kind === "ready" && <ProgressLists data={state.data} />}
      </section>
    </div>
  );
}

function ProgressLists({ data }: { data: Dashboard }) {
  const all = [...data.arena, ...data.cases];
  if (all.length === 0) {
    return (
      <div className="mt-3 rounded-sm border border-paper/15 p-5 text-paper-muted">
        <p>Nothing saved yet. Progress appears here as soon as you mark a grid, take notes, or check an answer.</p>
        <p className="mt-3 flex flex-wrap gap-3">
          <Link to="/arena" className={secondaryButton}>
            Browse puzzles
          </Link>
          <Link to="/cases" className={secondaryButton}>
            Open a case
          </Link>
        </p>
      </div>
    );
  }
  const unfinished = all
    .filter((i) => i.is_current && i.status === "in_progress")
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at));
  const completed = all.filter((i) => i.completed).length;
  return (
    <div className="mt-4 space-y-8">
      <dl className="flex flex-wrap gap-x-8 gap-y-2 font-mono text-xs uppercase tracking-wider text-paper-muted">
        <div>
          <dt className="inline">Completed </dt>
          <dd className="inline text-paper">{completed}</dd>
        </div>
        <div>
          <dt className="inline">Unfinished </dt>
          <dd className="inline text-paper">{unfinished.length}</dd>
        </div>
      </dl>

      <section aria-labelledby="continue-heading">
        <h3 id="continue-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
          Continue where you left off
        </h3>
        {unfinished.length === 0 ? (
          <p className="mt-2 text-sm text-paper-muted">No unfinished puzzles or cases.</p>
        ) : (
          <ItemList items={unfinished.slice(0, 5)} />
        )}
      </section>

      <section aria-labelledby="arena-heading">
        <h3 id="arena-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
          Arena puzzles
        </h3>
        {data.arena.length === 0 ? <p className="mt-2 text-sm text-paper-muted">No Arena activity yet.</p> : <ItemList items={data.arena} />}
      </section>

      <section aria-labelledby="cases-heading">
        <h3 id="cases-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
          Detective cases
        </h3>
        {data.cases.length === 0 ? <p className="mt-2 text-sm text-paper-muted">No case activity yet.</p> : <ItemList items={data.cases} />}
      </section>
    </div>
  );
}

function ItemList({ items }: { items: ProgressItem[] }) {
  return (
    <ul className="mt-3 space-y-2">
      {items.map((i) => {
        const href = i.kind === "arena" ? `/arena/${i.slug}` : `/cases/${i.slug}`;
        const status = i.status === "solved" ? "Solved" : i.completed ? "Replaying" : "In progress";
        return (
          <li key={`${i.kind}:${i.slug}:${i.version}`} className="rounded-sm border border-paper/15 bg-ink-raised/60 p-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0">
                <p className="text-paper">{i.title}</p>
                <p className="font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">
                  {i.kind === "arena" ? "Puzzle" : "Case"} · version {i.version} · {i.placed} / {i.total} placed · {i.attempts}{" "}
                  {i.kind === "arena" ? "checks" : "accusations"} · {when(i.updated_at)}
                </p>
                {!i.is_current && (
                  <p className="mt-1 text-xs text-paper-muted">
                    {i.current_version
                      ? `Updated to version ${i.current_version} since you played. Your notes on version ${i.version} are kept but cannot be resumed.`
                      : "No longer published."}
                  </p>
                )}
              </div>
              <div className="flex items-center gap-3">
                <span className={`font-mono text-xs uppercase tracking-wider ${i.status === "solved" ? "text-verdigris" : "text-paper"}`}>{status}</span>
                {i.is_current && (
                  <Link to={href} className={secondaryButton} aria-label={`${i.status === "solved" ? "Open" : "Resume"} ${i.title}`}>
                    {i.status === "solved" ? "Open" : "Resume"}
                  </Link>
                )}
              </div>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
