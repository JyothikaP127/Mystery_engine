/** A magnifying lens over a logic grid: deduction meets investigation. */
export function Logo({ className = "h-8 w-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true" fill="none">
      <rect x="3" y="3" width="16" height="16" rx="1" className="stroke-paper/40" strokeWidth="1.2" />
      <path d="M8.33 3v16M13.67 3v16M3 8.33h16M3 13.67h16" className="stroke-paper/25" strokeWidth="1" />
      <circle cx="16" cy="16" r="7.5" className="fill-ink stroke-brass" strokeWidth="2" />
      <path d="M13 16.2l2.1 2.1 4-4.4" className="stroke-brass" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M21.6 21.6l6.4 6.4" className="stroke-brass" strokeWidth="2.6" strokeLinecap="round" />
    </svg>
  );
}
