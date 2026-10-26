import { Link } from "react-router";

import { useDocumentTitle } from "../app/DocumentTitle";

export function NotFoundPage() {
  useDocumentTitle("Page not found");
  return (
    <div className="mx-auto max-w-5xl px-4 py-20 sm:px-6">
      <p className="font-mono text-xs uppercase tracking-[0.24em] text-evidence">Case not found</p>
      <h1 className="mt-3 font-display text-4xl text-paper">This lead goes nowhere.</h1>
      <p className="mt-4 text-paper-muted">The page you were looking for does not exist.</p>
      <Link to="/" className="mt-6 inline-block text-brass underline underline-offset-4 hover:text-paper">
        Return to the start
      </Link>
    </div>
  );
}
