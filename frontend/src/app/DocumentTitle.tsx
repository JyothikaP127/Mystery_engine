import { useEffect } from "react";

import { pageTitle } from "./brand";

/** Sets the browser-tab title to "<title> · EnigmaVerse" (or the home title when none is given). */
export function useDocumentTitle(title?: string) {
  useEffect(() => {
    document.title = pageTitle(title);
  }, [title]);
}

/** The same, for screens that are plain JSX (such as a sign-in prompt shown instead of a page). */
export function DocumentTitle({ title }: { title?: string }) {
  useDocumentTitle(title);
  return null;
}
