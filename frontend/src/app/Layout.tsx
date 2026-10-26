import { Link, NavLink, Outlet, useLocation } from "react-router";

import { Logo, Wordmark } from "../components/Logo";
import { useAuth } from "../features/auth/AuthProvider";
import { useFeatures } from "../features/flags/FeaturesProvider";

const navLink = ({ isActive }: { isActive: boolean }) =>
  `rounded-sm focus-visible:outline-2 focus-visible:outline-brass ${isActive ? "text-brass" : "text-paper-muted hover:text-paper"}`;

/** Reflects what the server says about the session (never local storage). */
function AccountNav() {
  const { status, user } = useAuth();
  const location = useLocation();
  const onAuthPage = location.pathname === "/signin" || location.pathname === "/register";
  return (
    <nav aria-label="Account" className="font-mono text-[0.7rem] uppercase tracking-[0.2em]">
      {status === "authenticated" && user ? (
        <NavLink to="/account" className={navLink} title={`Signed in as ${user.display_name}`}>
          Account
        </NavLink>
      ) : status === "anonymous" ? (
        <NavLink
          to={onAuthPage ? "/signin" : `/signin?next=${encodeURIComponent(location.pathname)}`}
          className={navLink}
        >
          Sign in
        </NavLink>
      ) : (
        <span className="text-paper-muted/60" aria-hidden="true">
          …
        </span>
      )}
    </nav>
  );
}

export function Layout() {
  const { expired } = useAuth();
  const { lab } = useFeatures();
  const location = useLocation();
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-10 focus:bg-brass focus:px-3 focus:py-2 focus:text-ink"
      >
        Skip to content
      </a>
      <header className="border-b border-paper/10 bg-ink/70">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-6 gap-y-3 px-4 py-4 sm:px-6">
          <Link to="/" className="group flex items-center gap-2.5 rounded-sm focus-visible:outline-2 focus-visible:outline-brass">
            <Logo className="h-8 w-8 text-paper/70 transition-colors group-hover:text-paper" />
            <Wordmark className="text-lg tracking-[0.18em] text-paper" />
          </Link>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
            <nav aria-label="Main">
              <ul className="flex flex-wrap items-center gap-x-5 gap-y-2 font-mono text-[0.7rem] uppercase tracking-[0.2em]">
                {[
                  { to: "/", label: "Home", end: true },
                  { to: "/arena", label: "Arena", end: false },
                  { to: "/cases", label: "Cases", end: false },
                  ...(lab === "on" ? [{ to: "/lab", label: "Lab", end: false }] : []),
                ].map((item) => (
                  <li key={item.to}>
                    <NavLink to={item.to} end={item.end} className={navLink}>
                      {item.label}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </nav>
            <span aria-hidden="true" className="hidden h-4 w-px bg-paper/15 sm:block" />
            <AccountNav />
          </div>
        </div>
      </header>

      {expired && location.pathname !== "/signin" && (
        <div role="status" className="border-b border-brass/30 bg-brass/10">
          <p className="mx-auto max-w-5xl px-4 py-2 text-sm text-paper sm:px-6">
            Your session has ended, so changes are no longer being saved to your account.{" "}
            <Link to={`/signin?next=${encodeURIComponent(location.pathname)}`} className="text-brass underline">
              Sign in again
            </Link>
          </p>
        </div>
      )}

      <main id="main" className="flex-1">
        <Outlet />
      </main>

      <footer className="border-t border-paper/10">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-5 text-xs text-paper-muted sm:px-6">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span className="flex items-center gap-2">
              <Logo className="h-5 w-5 text-paper/60" />
              <Wordmark className="text-sm tracking-[0.16em] text-paper" />
            </span>
            <p>All cases and characters are fictional. Every answer is checked by a solver, not guessed.</p>
          </div>
          <Link
            to="/status"
            className="font-mono uppercase tracking-wider underline-offset-4 hover:text-brass hover:underline focus-visible:outline-2 focus-visible:outline-brass"
          >
            System status
          </Link>
        </div>
      </footer>
    </div>
  );
}
