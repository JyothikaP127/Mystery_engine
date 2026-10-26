import { useCallback, useEffect, useState } from "react";
import { Link, useBlocker, useLocation, useNavigate, useParams } from "react-router";

import { useDocumentTitle } from "../../app/DocumentTitle";
import type { PuzzleDetail } from "../../api/arena";
import { ApiError } from "../../api/http";
import {
  deleteDraft,
  getDraft,
  previewDraft,
  publishDraft,
  unpublishPuzzle,
  saveDraft,
  validateDraft,
  type Draft,
  type GenerationReport,
  type LabContent,
  type ValidationReport,
} from "../../api/lab";
import { primaryButton, quietButton, secondaryButton, smallButton } from "../../components/buttons";
import { useAuth } from "../auth/AuthProvider";
import { incompleteFields } from "./draftModel";
import { CluesSection, DetailsSection, GridSection, PreviewSection, ValidationSection } from "./EditorSections";
import { forgetKey, tokenFor } from "./labStore";
import { StatusBadge } from "./StatusBadge";

const TABS = [
  { id: "details", label: "Details" },
  { id: "grid", label: "Categories & items" },
  { id: "clues", label: "Clues" },
  { id: "validation", label: "Validation" },
  { id: "preview", label: "Player preview" },
  { id: "publish", label: "Publish" },
] as const;
type TabId = (typeof TABS)[number]["id"];

type Notice = { tone: "good" | "bad" | "info"; text: string; details?: string[]; reload?: boolean } | null;

const message = (e: unknown, fallback: string) => (e instanceof ApiError ? e.message : fallback);
const clone = (c: LabContent): LabContent => JSON.parse(JSON.stringify(c)) as LabContent;

export function LabEditor() {
  const { id = "" } = useParams();
  // A keyed draft is opened with this browser's edit key; a draft that belongs
  // to the signed-in account is opened through the session (no key needed).
  const token = tokenFor(id);
  const auth = useAuth();
  const viaAccount = !token && auth.status === "authenticated";
  const [state, setState] = useState<{ kind: "loading" } | { kind: "error"; message: string } | { kind: "ready"; draft: Draft }>({ kind: "loading" });
  const [attempt, setAttempt] = useState(0);
  useDocumentTitle(state.kind === "ready" && state.draft.content.title ? `${state.draft.content.title} · Mystery Lab` : "Mystery Lab");

  useEffect(() => {
    if (auth.status === "loading") return;
    if (!token && !viaAccount) {
      setState({
        kind: "error",
        message: "This browser does not hold the edit key for this draft. If the draft belongs to your account, sign in to open it.",
      });
      return;
    }
    const controller = new AbortController();
    setState({ kind: "loading" });
    getDraft(id, token, controller.signal)
      .then((draft) => setState({ kind: "ready", draft }))
      .catch((e: unknown) => {
        if (!controller.signal.aborted) setState({ kind: "error", message: message(e, "The draft could not be loaded.") });
      });
    return () => controller.abort();
  }, [id, token, viaAccount, auth.status, auth.workingUserId, attempt]);

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <Link to="/lab" className="font-mono text-xs uppercase tracking-[0.18em] text-paper-muted hover:text-brass">
        ← Mystery Lab
      </Link>
      {state.kind === "loading" && (
        <p role="status" className="mt-8 text-paper-muted">
          Opening draft…
        </p>
      )}
      {state.kind === "error" && (
        <div role="alert" className="mt-8 rounded-sm border border-evidence/50 p-4">
          <p className="text-paper">{state.message}</p>
          {(token || viaAccount) && (
            <button type="button" className={`${secondaryButton} mt-3`} onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </button>
          )}
          {!token && auth.status === "anonymous" && (
            <Link to={`/signin?next=${encodeURIComponent(`/lab/${id}`)}`} className={`${secondaryButton} mt-3`}>
              Sign in
            </Link>
          )}
        </div>
      )}
      {state.kind === "ready" && (token || viaAccount) && (
        <Workspace key={`${state.draft.id}:${auth.workingUserId ?? "anon"}`} initial={state.draft} token={token} />
      )}
    </div>
  );
}

function Workspace({ initial, token }: { initial: Draft; token: string | undefined }) {
  const navigate = useNavigate();
  const location = useLocation();
  const generated = (location.state as { report?: GenerationReport } | null)?.report;
  const [saved, setSaved] = useState<Draft>(initial);
  const [content, setContent] = useState<LabContent>(() => clone(initial.content));
  const [tab, setTab] = useState<TabId>("details");
  const [busy, setBusy] = useState<"save" | "validate" | "publish" | "unpublish" | "delete" | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [report, setReport] = useState<ValidationReport | null>(null);
  const [preview, setPreview] = useState<{ revision: number; data: PuzzleDetail } | { revision: number; error: string } | null>(null);
  const [confirm, setConfirm] = useState<"discard" | "delete" | "unpublish" | null>(null);

  const dirty = JSON.stringify(content) !== JSON.stringify(saved.content);
  const incomplete = incompleteFields(content);
  const blocker = useBlocker(dirty && busy !== "delete");

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  const update = useCallback((change: (c: LabContent) => LabContent) => setContent((c) => change(c)), []);

  const save = async (): Promise<Draft | null> => {
    if (!dirty) return saved;
    if (incomplete.length) {
      setNotice({ tone: "bad", text: "Fill in the missing fields before saving.", details: incomplete });
      return null;
    }
    setBusy("save");
    try {
      const next = await saveDraft(saved.id, token, saved.revision, content);
      setSaved(next);
      setContent(clone(next.content));
      setNotice({ tone: "good", text: `Saved (revision ${next.revision}).` });
      return next;
    } catch (e) {
      const stale = e instanceof ApiError && e.code === "stale_revision";
      const details = e instanceof ApiError && Array.isArray(e.details) ? (e.details as { loc?: unknown[]; msg?: string }[]).map((d) => `${(d.loc ?? []).join(".")}: ${d.msg}`) : undefined;
      setNotice({ tone: "bad", text: message(e, "The draft could not be saved."), details, reload: stale });
      return null;
    } finally {
      setBusy(null);
    }
  };

  const validate = async () => {
    const current = await save();
    if (!current) return;
    setBusy("validate");
    try {
      const r = await validateDraft(current.id, token);
      setReport(r);
      setSaved({ ...current, validation: { revision: r.revision, status: r.solver ? r.solver.status : "INVALID", eligible_to_publish: r.eligible_to_publish, checked_at: r.checked_at } });
      setTab("validation");
      setNotice(null);
    } catch (e) {
      setNotice({ tone: "bad", text: message(e, "Validation could not run.") });
    } finally {
      setBusy(null);
    }
  };

  const loadPreview = useCallback(async () => {
    try {
      setPreview({ revision: saved.revision, data: await previewDraft(saved.id, token) });
    } catch (e) {
      const issues = e instanceof ApiError ? ((e.details as { issues?: { message: string }[] } | undefined)?.issues ?? []) : [];
      setPreview({ revision: saved.revision, error: [message(e, "The preview could not be loaded."), ...issues.map((i) => i.message)].join(" ") });
    }
  }, [saved.id, saved.revision, token]);

  useEffect(() => {
    if (tab === "preview" && preview?.revision !== saved.revision) void loadPreview();
  }, [tab, preview, saved.revision, loadPreview]);

  const reportCurrent = report !== null && report.revision === saved.revision;
  const summary = saved.validation && saved.validation.revision === saved.revision ? saved.validation : null;
  const eligible = !dirty && (reportCurrent ? report!.eligible_to_publish : summary?.eligible_to_publish === true);

  const publish = async () => {
    setBusy("publish");
    setNotice(null);
    try {
      const r = await publishDraft(saved.id, token, saved.revision);
      setSaved(await getDraft(saved.id, token));
      setNotice({ tone: "good", text: `${r.message} It is live at /arena/${r.slug}.` });
    } catch (e) {
      const blockers = e instanceof ApiError ? ((e.details as { blockers?: string[] } | undefined)?.blockers ?? []) : [];
      setNotice({ tone: "bad", text: `${message(e, "Publishing failed.")} Your draft was not changed.`, details: blockers });
    } finally {
      setBusy(null);
    }
  };

  const unpublish = async () => {
    if (!saved.published_slug) return;
    setConfirm(null);
    setBusy("unpublish");
    setNotice(null);
    try {
      const r = await unpublishPuzzle(saved.published_slug);
      setSaved(await getDraft(saved.id, token));
      setNotice({ tone: "good", text: r.message });
    } catch (e) {
      setNotice({ tone: "bad", text: `${message(e, "The puzzle could not be unpublished.")} It is still published.` });
    } finally {
      setBusy(null);
    }
  };

  const discard = () => {
    setContent(clone(saved.content));
    setConfirm(null);
    setNotice({ tone: "info", text: "Unsaved changes discarded." });
  };

  const remove = async () => {
    setBusy("delete");
    try {
      await deleteDraft(saved.id, token);
      forgetKey(saved.id);
      navigate("/lab");
    } catch (e) {
      setNotice({ tone: "bad", text: message(e, "The draft could not be deleted.") });
      setBusy(null);
    }
  };

  const statusLabel = summary ? summary.status : "VALIDATION_NEEDED";

  return (
    <article className="mt-6" aria-labelledby="draft-title">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-[0.65rem] uppercase tracking-wider text-paper-muted">
            Draft · revision {saved.revision}
            {saved.based_on_slug && ` · edits ${saved.based_on_slug}`}
            {saved.published_slug && ` · published as v${saved.published_version}`}
          </p>
          <h1 id="draft-title" className="mt-2 font-display text-3xl text-paper">
            {content.title || "Untitled"}
          </h1>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <StatusBadge status={dirty ? "VALIDATION_NEEDED" : statusLabel} />
            <span role="status" className={`font-mono text-xs uppercase tracking-wider ${dirty ? "text-brass" : "text-paper-muted"}`}>
              {dirty ? "Unsaved changes" : "All changes saved"}
            </span>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={primaryButton} disabled={!dirty || busy !== null} onClick={() => void save()}>
            {busy === "save" ? "Saving…" : "Save draft"}
          </button>
          <button type="button" className={secondaryButton} disabled={busy !== null} onClick={() => void validate()}>
            {busy === "validate" ? "Validating…" : dirty ? "Save & validate" : "Validate"}
          </button>
          {dirty && (
            <button type="button" className={quietButton} onClick={() => setConfirm("discard")}>
              Discard changes
            </button>
          )}
          <button type="button" className={quietButton} onClick={() => setConfirm("delete")}>
            Delete draft
          </button>
        </div>
      </header>

      {generated && (
        <p role="note" className="mt-4 rounded-sm border-l-2 border-verdigris pl-3 text-sm text-paper">
          Generated with seed {generated.seed}: {generated.candidate_clues} candidate clues reduced to {generated.final_clues} in{" "}
          {generated.solver_calls} solver checks. {generated.minimal ? "Every remaining clue is needed." : "Minimality is not claimed."} It is a
          draft: write a summary, review the wording, validate, then publish.
        </p>
      )}

      {confirm && (
        <div
          role="alertdialog"
          aria-label={confirm === "discard" ? "Discard changes" : confirm === "delete" ? "Delete draft" : "Unpublish puzzle"}
          className="mt-4 rounded-sm border border-evidence/60 p-4 text-sm text-paper"
        >
          <p>
            {confirm === "discard"
              ? "Discard all unsaved changes and go back to the last saved revision?"
              : confirm === "delete"
                ? "Delete this draft? Anything already published stays in the Arena, and you can still unpublish it."
                : "Take this puzzle out of the Arena? Players will no longer see it. Nothing is deleted, and publishing the draft again restores it."}
          </p>
          <div className="mt-3 flex gap-2">
            <button
              type="button"
              className={secondaryButton}
              onClick={() => (confirm === "discard" ? discard() : confirm === "delete" ? void remove() : void unpublish())}
            >
              {confirm === "discard" ? "Discard" : confirm === "delete" ? "Delete" : "Unpublish"}
            </button>
            <button type="button" className={smallButton} onClick={() => setConfirm(null)}>
              Cancel
            </button>
          </div>
        </div>
      )}

      {blocker.state === "blocked" && (
        <div role="alertdialog" aria-label="Unsaved changes" className="mt-4 rounded-sm border border-evidence/60 p-4 text-sm text-paper">
          <p>You have unsaved changes. Leave and discard them?</p>
          <div className="mt-3 flex gap-2">
            <button type="button" className={secondaryButton} onClick={() => blocker.proceed()}>
              Leave and discard
            </button>
            <button type="button" className={smallButton} onClick={() => blocker.reset()}>
              Stay
            </button>
          </div>
        </div>
      )}

      <div aria-live="polite">
        {notice && (
          <div role={notice.tone === "bad" ? "alert" : "status"} className={`mt-4 rounded-sm border-l-2 pl-3 text-sm text-paper ${notice.tone === "good" ? "border-verdigris" : notice.tone === "bad" ? "border-evidence" : "border-brass"}`}>
            <p>{notice.text}</p>
            {notice.details && notice.details.length > 0 && (
              <ul className="mt-1 list-disc pl-5">
                {notice.details.map((d) => (
                  <li key={d}>{d}</li>
                ))}
              </ul>
            )}
            {notice.reload && (
              <button type="button" className={`${secondaryButton} mt-2`} onClick={() => window.location.reload()}>
                Reload saved version (discards unsaved changes)
              </button>
            )}
          </div>
        )}
      </div>

      <div role="tablist" aria-label="Draft sections" className="mt-6 flex max-w-full gap-1 overflow-x-auto border-b border-paper/15">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            id={`lab-tab-${t.id}`}
            aria-selected={tab === t.id}
            aria-controls={`lab-panel-${t.id}`}
            onClick={() => setTab(t.id)}
            className={`shrink-0 border-b-2 px-3 py-2 font-mono text-xs uppercase tracking-[0.14em] focus-visible:outline-2 focus-visible:outline-brass ${tab === t.id ? "border-brass text-brass" : "border-transparent text-paper-muted hover:text-paper"}`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel" id={`lab-panel-${tab}`} aria-labelledby={`lab-tab-${tab}`} className="pt-5">
        {tab === "details" && <DetailsSection content={content} update={update} />}
        {tab === "grid" && <GridSection content={content} update={update} />}
        {tab === "clues" && <CluesSection content={content} update={update} report={reportCurrent ? report : null} />}
        {tab === "validation" && <ValidationSection report={report} stale={report !== null && (report.revision !== saved.revision || dirty)} content={content} />}
        {tab === "preview" && (
          <div>
            {dirty && <p className="mb-3 text-sm text-brass">You have unsaved changes; the preview shows the last saved revision.</p>}
            {!preview && <p role="status">Loading preview…</p>}
            {preview && "error" in preview && <p role="alert" className="text-sm text-evidence">{preview.error}</p>}
            {preview && "data" in preview && <PreviewSection key={preview.revision} preview={preview.data} />}
          </div>
        )}
        {tab === "publish" && (
          <section aria-labelledby="publish-heading" className="space-y-4">
            <h2 id="publish-heading" className="font-display text-xl text-paper">
              Publish to the Arena
            </h2>
            <p className="text-sm text-paper-muted">
              Publishing creates a new, permanent version. Earlier versions are never changed. The server re-validates the
              saved draft and refuses anything that is not proven to have exactly one solution.
            </p>
            {dirty && <p className="text-sm text-brass">Save and validate your changes first.</p>}
            {!dirty && !reportCurrent && !summary && <p className="text-sm text-brass">Validate this revision first.</p>}
            {!dirty && (reportCurrent || summary) && !eligible && (
              <div className="text-sm text-paper">
                <p>Not eligible yet:</p>
                <ul className="mt-1 list-disc pl-5">
                  {(reportCurrent ? report!.publish_blockers : ["See the Validation tab for details."]).map((b) => (
                    <li key={b}>{b}</li>
                  ))}
                </ul>
              </div>
            )}
            {eligible && <p className="text-sm text-verdigris">✓ The latest validation of this revision proved a unique solution.</p>}
            <button type="button" className={primaryButton} disabled={!eligible || busy !== null} onClick={() => void publish()}>
              {busy === "publish" ? "Publishing…" : "Publish"}
            </button>
            {saved.published_slug && saved.published_live !== false && (
              <div className="flex flex-wrap items-center gap-3">
                <p className="text-sm text-paper-muted">
                  Currently published: <Link className="text-brass underline" to={`/arena/${saved.published_slug}`}>{saved.published_slug}</Link> (version{" "}
                  {saved.published_version}).
                </p>
                {saved.access === "account" && (
                  <button type="button" className={smallButton} disabled={busy !== null} onClick={() => setConfirm("unpublish")}>
                    {busy === "unpublish" ? "Unpublishing…" : "Unpublish"}
                  </button>
                )}
              </div>
            )}
            {saved.published_slug && saved.published_live === false && (
              <p className="text-sm text-paper-muted">
                <span className="font-mono text-xs uppercase tracking-wider text-brass">Unpublished</span>: {saved.published_slug} (version{" "}
                {saved.published_version}) is not in the Arena. Publish again to restore it.
              </p>
            )}
          </section>
        )}
      </div>
    </article>
  );
}
