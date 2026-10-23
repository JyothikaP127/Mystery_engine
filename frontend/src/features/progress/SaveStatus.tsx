import { Link, useLocation } from "react-router";

import { quietButton, secondaryButton } from "../../components/buttons";
import { useAuth } from "../auth/AuthProvider";
import type { Sync } from "./useSyncedProgress";

const LABEL: Record<Sync["status"], string> = {
  loading: "Loading saved progress…",
  "load-error": "Saved progress could not be loaded",
  saved: "Saved to your account",
  unsaved: "Unsaved changes",
  saving: "Saving…",
  error: "Not saved",
  conflict: "Saved elsewhere",
};

/** Save state for account progress, with the actions each state needs. */
export function SaveStatus({ sync }: { sync: Sync }) {
  const { expired } = useAuth();
  const location = useLocation();
  const tone =
    sync.status === "saved" ? "text-verdigris" : sync.status === "error" || sync.status === "conflict" || sync.status === "load-error" ? "text-evidence" : "text-paper";
  return (
    <div aria-live="polite" className="space-y-2" data-testid="save-status">
      <p className="font-mono text-xs uppercase tracking-wider text-paper-muted">
        Progress <span className={tone}>{LABEL[sync.status]}</span>
      </p>
      {sync.status === "error" && (
        <div role="alert" className="rounded-sm border-l-2 border-evidence pl-3 text-sm text-paper">
          <p>
            {expired
              ? "You have been signed out, so your latest changes are not saved. They stay on this page until you leave it."
              : `${sync.error ?? "Your progress could not be saved."} Your changes are still on this page.`}
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {expired ? (
              <Link to={`/signin?next=${encodeURIComponent(location.pathname)}`} className={secondaryButton}>
                Sign in again
              </Link>
            ) : (
              <button type="button" className={secondaryButton} onClick={sync.retry}>
                Try saving again
              </button>
            )}
          </div>
        </div>
      )}
      {sync.status === "conflict" && (
        <div role="alert" className="rounded-sm border-l-2 border-evidence pl-3 text-sm text-paper">
          <p>Your progress was saved from another device or tab after this page loaded it. Which version do you want?</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" className={secondaryButton} onClick={() => void sync.loadSaved()}>
              Load the saved version
            </button>
            <button type="button" className={quietButton} onClick={() => void sync.keepMine()}>
              Keep this page's version
            </button>
          </div>
        </div>
      )}
      {sync.status === "load-error" && (
        <div role="alert" className="rounded-sm border-l-2 border-evidence pl-3 text-sm text-paper">
          <p>{sync.error}</p>
          <button type="button" className={`${secondaryButton} mt-2`} onClick={sync.retry}>
            Try again
          </button>
        </div>
      )}
    </div>
  );
}

/** Shown to anonymous players: where their progress lives, and how to keep it. */
export function LocalSaveNote() {
  const location = useLocation();
  return (
    <p className="text-xs text-paper-muted" data-testid="save-status">
      Progress is saved in this browser only.{" "}
      <Link to={`/signin?next=${encodeURIComponent(location.pathname)}`} className="text-brass underline-offset-2 hover:underline">
        Sign in
      </Link>{" "}
      to keep it on every device.
    </p>
  );
}
