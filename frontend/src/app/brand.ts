/**
 * The product's name and words, in one place. index.html repeats the title
 * and description for the first paint and for link previews; brand.test.ts
 * keeps the two in step.
 */
export const BRAND = {
  name: "EnigmaVerse",
  tagline: "Think deeper. Follow the clues. Solve the impossible.",
  description:
    "Solve logic puzzles, investigate detective mysteries, and create and publish your own puzzles. Every answer is checked by a solver.",
} as const;

/** The browser-tab title of the home page (and of index.html before the app starts). */
export const HOME_TITLE = `${BRAND.name} · ${BRAND.tagline}`;

export const pageTitle = (title?: string) => (title ? `${title} · ${BRAND.name}` : HOME_TITLE);
