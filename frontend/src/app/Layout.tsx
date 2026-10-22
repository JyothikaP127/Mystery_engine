import { Link, NavLink, Outlet } from "react-router";

import { Logo } from "../components/Logo";

export function Layout() {
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-10 focus:bg-brass focus:px-3 focus:py-2 focus:text-ink"
      >
        Skip to content
      </a>
      <header className="border-b border-paper/10">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-4 py-4 sm:px-6">
          <Link to="/" className="flex items-center gap-3 rounded-sm focus-visible:outline-2 focus-visible:outline-brass">
            <Logo />
            <span className="font-display text-xl tracking-wide text-paper">Mystery Engine</span>
          </Link>
          <nav aria-label="Main">
            <ul className="flex items-center gap-5 font-mono text-[0.7rem] uppercase tracking-[0.2em]">
              {[
                { to: "/", label: "Home", end: true },
                { to: "/arena", label: "Arena", end: false },
                { to: "/cases", label: "Cases", end: false },
                { to: "/lab", label: "Lab", end: false },
              ].map((item) => (
                <li key={item.to}>
                  <NavLink
                    to={item.to}
                    end={item.end}
                    className={({ isActive }) =>
                      `rounded-sm focus-visible:outline-2 focus-visible:outline-brass ${isActive ? "text-brass" : "text-paper-muted hover:text-paper"}`
                    }
                  >
                    {item.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </header>

      <main id="main" className="flex-1">
        <Outlet />
      </main>

      <footer className="border-t border-paper/10">
        <p className="mx-auto max-w-5xl px-4 py-5 text-xs text-paper-muted sm:px-6">
          All cases and characters are fictional. Every answer is checked by a solver, not guessed.
        </p>
      </footer>
    </div>
  );
}
