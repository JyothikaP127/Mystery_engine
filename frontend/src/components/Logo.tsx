/**
 * The EnigmaVerse mark: a magnifying lens over a small labyrinth, with a gold
 * clue at its centre. The lens is gold; the maze takes the text colour
 * (pass text-ink for a light background). public/favicon.svg is the same
 * drawing on a navy tile.
 */
export function Logo({ className = "h-8 w-8 text-paper/70" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true" fill="none">
      <path d="M7.75 8.25h10.5v9.5h-7.5v-6h4" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="14.75" cy="14.6" r="1.45" className="fill-brass" />
      <circle cx="13" cy="13" r="9.5" className="stroke-brass" strokeWidth="2.2" />
      <path d="M20 20l8.25 8.25" className="stroke-brass" strokeWidth="3.2" strokeLinecap="round" />
    </svg>
  );
}

/** "ENIGMAVERSE" in the display face. Its accessible name is the plain word "EnigmaVerse". */
export function Wordmark({ className = "" }: { className?: string }) {
  return (
    <span className={`font-display uppercase ${className}`}>
      Enigma<span className="text-brass">Verse</span>
    </span>
  );
}
