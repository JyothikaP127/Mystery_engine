import type { ReactNode } from "react";
import { Link } from "react-router";

import { DocumentTitle } from "../../app/DocumentTitle";
import { RequireSignIn } from "../account/RequireSignIn";
import { useFeatures } from "../flags/FeaturesProvider";

/**
 * Renders the Lab only when the server has it switched on, and (where the
 * server requires it) only for a signed-in account. No Lab request is sent
 * otherwise. The server enforces both rules on every request.
 */
export function LabGate({ children }: { children: ReactNode }) {
  const { lab, labRequiresAccount } = useFeatures();
  if (lab === "on" && labRequiresAccount) {
    return (
      <RequireSignIn
        title="Sign in to use the Mystery Lab"
        reason="The Mystery Lab is open to signed-in authors. Your drafts and published puzzles belong to your account."
      >
        {children}
      </RequireSignIn>
    );
  }
  if (lab === "on") return children;
  if (lab === "loading") {
    return (
      <p role="status" className="mx-auto max-w-5xl px-4 py-20 text-paper-muted sm:px-6">
        <DocumentTitle title="Mystery Lab" />
        Checking whether the Mystery Lab is available…
      </p>
    );
  }
  return (
    <div className="mx-auto max-w-5xl px-4 py-20 sm:px-6">
      <DocumentTitle title="Mystery Lab" />
      <p className="font-mono text-xs uppercase tracking-[0.24em] text-brass">Mystery Lab</p>
      <h1 className="mt-3 font-display text-4xl text-paper">The Mystery Lab isn't available on this site.</h1>
      <p className="mt-4 max-w-prose text-paper-muted">
        Puzzle authoring is switched off here. The Arena and the detective cases are open as usual.
      </p>
      <div className="mt-6 flex flex-wrap gap-x-6 gap-y-2">
        <Link to="/arena" className="text-brass underline underline-offset-4 hover:text-paper">
          Go to the Arena
        </Link>
        <Link to="/cases" className="text-brass underline underline-offset-4 hover:text-paper">
          Open the case files
        </Link>
      </div>
    </div>
  );
}
