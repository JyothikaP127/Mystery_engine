import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";

import { useDocumentTitle } from "../../app/DocumentTitle";
import type { PuzzleSummary } from "../../api/arena";
import { ApiError } from "../../api/http";
import {
  claimDraft,
  createDraft,
  draftFromPuzzle,
  generatePuzzle,
  listEditablePuzzles,
  listMyDrafts,
  lookupDrafts,
  type DraftSummary,
  type GenerationReport,
} from "../../api/lab";
import { primaryButton, secondaryButton, smallButton } from "../../components/buttons";
import { useAuth } from "../auth/AuthProvider";
import { useFeatures } from "../flags/FeaturesProvider";
import { forgetKey, loadKeys, rememberKey } from "./labStore";
import { StatusBadge } from "./StatusBadge";

type ListState = { kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; items: DraftSummary[]; keyed: DraftSummary[] };

const message = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);
const field = "rounded-sm border border-paper/20 bg-ink-raised px-2 py-1.5 text-sm text-paper";

export function LabPage() {
  const navigate = useNavigate();
  const auth = useAuth();
  const { labRequiresAccount } = useFeatures();
  const signedIn = auth.status === "authenticated";
  useDocumentTitle("Mystery Lab");
  const [claiming, setClaiming] = useState<string | null>(null);
  const [list, setList] = useState<ListState>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [gen, setGen] = useState({ size: 3, categories: 3, ordered: false, seed: "" });
  const [published, setPublished] = useState<PuzzleSummary[]>([]);
  const [fromSlug, setFromSlug] = useState("");

  useEffect(() => {
    if (auth.status === "loading") return;
    const controller = new AbortController();
    setList({ kind: "loading" });
    const keys = loadKeys();
    // Signed in: the account's own drafts, plus any keyed drafts this browser
    // holds (which can be claimed). Anonymous: keyed drafts only.
    const keyed = keys.length || !signedIn ? lookupDrafts(keys, controller.signal) : Promise.resolve({ items: [] });
    Promise.all([signedIn ? listMyDrafts(controller.signal) : null, keyed])
      .then(([mine, held]) =>
        setList(mine ? { kind: "ready", items: mine.items, keyed: held.items } : { kind: "ready", items: held.items, keyed: [] }),
      )
      .catch((e: unknown) => {
        if (!controller.signal.aborted) setList({ kind: "error", message: message(e, "Your drafts could not be loaded.") });
      });
    listEditablePuzzles(controller.signal)
      .then((r) => setPublished(r.items))
      .catch(() => setPublished([]));
    return () => controller.abort();
  }, [attempt, auth.status, auth.workingUserId, signedIn]);

  const claim = async (id: string) => {
    const token = loadKeys().find((k) => k.id === id)?.token;
    if (!token) return;
    setClaiming(id);
    setActionError(null);
    try {
      await claimDraft(id, token);
      forgetKey(id); // the key no longer opens anything
      setAttempt((n) => n + 1);
    } catch (e) {
      setActionError(message(e, "That draft could not be claimed."));
    } finally {
      setClaiming(null);
    }
  };

  const open = useCallback(
    async (action: string, run: () => Promise<{ draft: { id: string }; token: string | null; report?: GenerationReport }>) => {
      setBusy(action);
      setActionError(null);
      try {
        const result = await run();
        // Signed in, drafts belong to the account and there is no key to keep.
        if (result.token) rememberKey({ id: result.draft.id, token: result.token });
        navigate(`/lab/${result.draft.id}`, { state: result.report ? { report: result.report } : undefined });
      } catch (e) {
        setActionError(message(e, "That did not work. Please try again."));
      } finally {
        setBusy(null);
      }
    },
    [navigate],
  );

  return (
    <div className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <p className="font-mono text-xs uppercase tracking-[0.24em] text-brass">Mystery Lab</p>
      <h1 className="mt-3 font-display text-4xl text-paper">Build a puzzle</h1>
      <p className="mt-3 max-w-prose text-paper-muted">
        Write clues as formal rules the solver understands, check them on the server, and publish to the Arena only when
        the solver proves there is exactly one solution.
      </p>
      {signedIn ? (
        <p className="mt-3 max-w-prose rounded-sm border-l-2 border-brass pl-3 text-sm text-paper-muted">
          Drafts you create now belong to your account, {auth.user?.display_name}. Only you can open them, from any device
          where you are signed in.
        </p>
      ) : (
        <p className="mt-3 max-w-prose rounded-sm border-l-2 border-brass pl-3 text-sm text-paper-muted">
          You are not signed in. Each draft you create gets a private edit key kept in this browser; anyone with the key can
          edit the draft, and clearing this site's data forgets your keys.{" "}
          <Link to="/signin?next=%2Flab" className="text-brass hover:underline">
            Sign in
          </Link>{" "}
          to keep drafts in your account instead.
        </p>
      )}

      <div className="mt-8 grid gap-6 lg:grid-cols-2">
        <section aria-labelledby="start-heading" className="rounded-sm border border-paper/15 p-5">
          <h2 id="start-heading" className="font-display text-xl text-paper">
            Start a puzzle
          </h2>
          <button type="button" className={`${primaryButton} mt-4`} disabled={busy !== null} onClick={() => open("new", () => createDraft())}>
            {busy === "new" ? "Creating…" : "New blank puzzle"}
          </button>
          {published.length > 0 && (
            <div className="mt-5 flex flex-wrap items-end gap-2">
              <label className="flex flex-col gap-1 text-sm text-paper-muted">
                Edit a published puzzle (as a new draft)
                <select className={field} value={fromSlug} onChange={(e) => setFromSlug(e.target.value)}>
                  <option value="">Choose a puzzle…</option>
                  {published.map((p) => (
                    <option key={p.slug} value={p.slug}>
                      {p.title}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="button"
                className={secondaryButton}
                disabled={!fromSlug || busy !== null}
                onClick={() => open("from", () => draftFromPuzzle(fromSlug))}
              >
                {busy === "from" ? "Copying…" : "Open as draft"}
              </button>
            </div>
          )}
        </section>

        <section aria-labelledby="generate-heading" className="rounded-sm border border-paper/15 p-5">
          <h2 id="generate-heading" className="font-display text-xl text-paper">
            Generate a candidate
          </h2>
          <p className="mt-1 text-sm text-paper-muted">
            The server plants an answer, adds true clues until the solver proves uniqueness, then removes clues one by one,
            re-checking each time. The result is a draft for you to edit.
          </p>
          <div className="mt-4 flex flex-wrap items-end gap-3">
            <label className="flex flex-col gap-1 text-sm text-paper-muted">
              Items per category
              <select className={field} value={gen.size} onChange={(e) => setGen({ ...gen, size: Number(e.target.value) })}>
                {[3, 4, 5].map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-sm text-paper-muted">
              Categories
              <select className={field} value={gen.categories} onChange={(e) => setGen({ ...gen, categories: Number(e.target.value) })}>
                {[2, 3, 4].map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
            <label className="flex items-center gap-2 text-sm text-paper-muted">
              <input type="checkbox" checked={gen.ordered} onChange={(e) => setGen({ ...gen, ordered: e.target.checked })} />
              Include an ordering
            </label>
            <label className="flex flex-col gap-1 text-sm text-paper-muted">
              Seed (optional)
              <input className={`${field} w-28`} inputMode="numeric" value={gen.seed} onChange={(e) => setGen({ ...gen, seed: e.target.value.replace(/\D/g, "") })} />
            </label>
            <button
              type="button"
              className={secondaryButton}
              disabled={busy !== null}
              onClick={() =>
                open("generate", () =>
                  generatePuzzle({
                    size: gen.size,
                    categories: gen.categories,
                    ordered: gen.ordered,
                    ...(gen.seed ? { seed: Number(gen.seed) } : {}),
                  }),
                )
              }
            >
              {busy === "generate" ? "Generating…" : "Generate"}
            </button>
          </div>
        </section>
      </div>

      {actionError && (
        <p role="alert" className="mt-4 rounded-sm border-l-2 border-evidence pl-3 text-sm text-paper">
          {actionError}
        </p>
      )}

      <section aria-labelledby="drafts-heading" aria-busy={list.kind === "loading"} className="mt-10">
        <h2 id="drafts-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
          Your drafts
        </h2>
        {list.kind === "loading" && (
          <p role="status" className="mt-3 text-paper-muted">
            Loading drafts…
          </p>
        )}
        {list.kind === "error" && (
          <div role="alert" className="mt-3 rounded-sm border border-evidence/50 p-4">
            <p className="text-paper">{list.message}</p>
            <button type="button" className={`${secondaryButton} mt-3`} onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </button>
          </div>
        )}
        {list.kind === "ready" && list.items.length === 0 && (
          <p className="mt-3 text-paper-muted">
            {signedIn ? "No drafts in your account yet. Start one above." : "No drafts in this browser yet. Start one above."}
          </p>
        )}
        {list.kind === "ready" && list.items.length > 0 && (
          <ul className="mt-3 space-y-2">
            {list.items.map((d) => (
              <li key={d.id}>
                <Link
                  to={`/lab/${d.id}`}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-paper/15 bg-ink-raised/60 p-4 hover:border-brass/60 focus-visible:outline-2 focus-visible:outline-brass"
                >
                  <span>
                    <span className="block text-paper">{d.title}</span>
                    <span className="block font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">
                      {d.slug} · revision {d.revision}
                      {d.published_slug && ` · published v${d.published_version}`}
                    </span>
                  </span>
                  <StatusBadge status={d.status} />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      {list.kind === "ready" && list.keyed.length > 0 && (
        <section aria-labelledby="keyed-heading" className="mt-10">
          <h2 id="keyed-heading" className="font-mono text-xs uppercase tracking-[0.2em] text-brass">
            Drafts in this browser (edit keys)
          </h2>
          <p className="mt-2 max-w-prose text-sm text-paper-muted">
            These drafts were made without an account. Claim one to move it into your account; its edit key then stops working,
            so nobody else holding a copy of the key can open it.{labRequiresAccount && " On this site a draft must be claimed before you can open it."}
          </p>
          <ul className="mt-3 space-y-2">
            {list.keyed.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-paper/15 p-4">
                {labRequiresAccount ? (
                  <span className="min-w-0 text-paper">{d.title}</span>
                ) : (
                  <Link to={`/lab/${d.id}`} className="min-w-0 text-paper hover:text-brass focus-visible:outline-2 focus-visible:outline-brass">
                    {d.title}
                  </Link>
                )}
                <span className="flex items-center gap-3">
                  <StatusBadge status={d.status} />
                  <button type="button" className={smallButton} disabled={claiming !== null} onClick={() => void claim(d.id)}>
                    {claiming === d.id ? "Claiming…" : "Claim to my account"}
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
