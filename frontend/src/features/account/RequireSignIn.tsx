import type { ReactNode } from "react";
import { Link, useLocation } from "react-router";

import { DocumentTitle } from "../../app/DocumentTitle";
import { secondaryButton } from "../../components/buttons";
import { useAuth } from "../auth/AuthProvider";

/**
 * Renders private pages only for a signed-in user. This is a convenience for
 * the interface; the server enforces access on every request.
 */
export function RequireSignIn({
  children,
  title = "Sign in to see your account",
  reason = "Your saved progress and settings are available after you sign in.",
}: {
  children: ReactNode;
  title?: string;
  reason?: string;
}) {
  const { status, expired, checkFailed, refresh } = useAuth();
  const location = useLocation();
  if (status === "loading") {
    return (
      <p role="status" className="mx-auto max-w-5xl px-4 py-10 text-paper-muted sm:px-6">
        Checking your account…
      </p>
    );
  }
  if (status !== "authenticated") {
    const next = encodeURIComponent(location.pathname);
    return (
      <div className="mx-auto max-w-md px-4 py-10 sm:px-6">
        <DocumentTitle title="Sign in" />
        <h1 className="font-display text-3xl text-paper">{title}</h1>
        <p className="mt-3 text-paper-muted">
          {expired ? "Your session ended. " : ""}
          {checkFailed ? "The server could not be reached to check your session. " : ""}
          {reason}
        </p>
        <div className="mt-5 flex flex-wrap gap-3">
          <Link to={`/signin?next=${next}`} className={secondaryButton}>
            Sign in
          </Link>
          <Link to={`/register?next=${next}`} className={secondaryButton}>
            Create an account
          </Link>
          {checkFailed && (
            <button type="button" className={secondaryButton} onClick={() => void refresh()}>
              Check again
            </button>
          )}
        </div>
      </div>
    );
  }
  return <>{children}</>;
}
