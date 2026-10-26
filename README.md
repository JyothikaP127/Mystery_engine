# EnigmaVerse

![EnigmaVerse: Think deeper. Follow the clues. Solve the impossible.](frontend/public/og-image.png)

**Think deeper. Follow the clues. Solve the impossible.**

EnigmaVerse is a platform where you solve logic puzzles, investigate detective mysteries, and create and publish your own puzzles. Every puzzle and case is backed by a constraint solver, so answers and hints come from verified deductions, not guesses. (The project was called Mystery Engine until October 2026; see [Brand](#brand) for the identifiers that keep the old name.)

It has three connected experiences:

- **Logic Puzzle Arena:** grid, ordering, and truth-and-lie puzzles with notes, answer checking, and hints.
- **Detective Cases:** original fictional cases with suspects, evidence, timelines, and a final accusation.
- **Mystery Lab:** create puzzles, check them for contradictions, and confirm they have exactly one solution.

> **Status: after Phase 7.** All three experiences and accounts are in place and verified end to end in a real browser. The project owner has deployed the production configuration (one container, one origin) on Render; the Mystery Lab stays off there until `LAB_ENABLED=true` is set deliberately. See [`docs/deployment.md`](docs/deployment.md).

---

## What works now

### Rebrand: EnigmaVerse

- **Name and words** live in `frontend/src/app/brand.ts` (name, tagline, description). Every page sets its browser-tab title as "<page> · EnigmaVerse" (`app/DocumentTitle.tsx`); `index.html` repeats the home title and description for the first paint and link previews, and a test keeps the two in step.
- **Mark:** a magnifying lens over a small labyrinth with a gold clue at its centre (`components/Logo.tsx`), beside the "ENIGMAVERSE" wordmark. The same drawing on a navy tile is `public/favicon.svg`.
- **Palette:** midnight navy surfaces, warm paper text, and gold accents, set once as theme tokens in `src/index.css` (the token names `ink`, `paper`, and `brass` predate the rebrand).
- **Home page:** the tagline, the three experiences as cards (the Mystery Lab card appears only when the server has the Lab switched on), and the existing featured puzzles and cases.

### After Phase 7: content discovery, a signed-in Lab, more content

- **Home page:** featured puzzles and cases (real data from the list APIs, one per difficulty first) with links to open them, and graceful loading, empty, and error states per section. Diagnostics moved to **System status** (`/status`, linked from the footer).
- **Mystery Lab for signed-in authors:** in production every Lab call needs a session; edit keys can only claim legacy drafts; only your own puzzles can be updated; per-account quotas. `LAB_ENABLED` still defaults to off ([rules](docs/mystery-lab.md#public-lab-in-production)).
- **Unpublishing and moderation:** owners can unpublish their own Arena puzzles from the Lab editor (nothing is deleted; publishing again restores it), and operators use `python -m app.moderation` instead of SQL. Ownership now lives on the puzzle (migration `0006`, applied automatically on start). Site-wide caps on registrations and Lab work limit abuse even from forged client addresses ([moderation and recovery](docs/mystery-lab.md#11-unpublishing-moderation-and-recovery)).
- **Content:** 10 new Arena puzzles (14 in total) and 5 new detective cases (8 in total), each verified by the solver and an independent brute-force check ([`docs/arena.md`](docs/arena.md), [`docs/detective-mysteries.md`](docs/detective-mysteries.md)).

### Phase 7: end-to-end tests, security review, deployment readiness

- **End-to-end tests** (`npm run e2e`, Playwright) drive a real browser against the real API and a disposable PostgreSQL database, at 1280 px and 375 px. The app runs in **production mode** through the real start-up path. Journeys covered:
  1. sign-up, refresh, and sign-out;
  2. Arena progress on two devices, then solving;
  3. a detective case from notes to accusation;
  4. Lab publishing, which is refused unless the puzzle is proven unique;
  5. privacy between accounts;
  6. claiming an edit-key draft;
  7. stale saves;
  8. session revocation and account deletion.

  Each journey checks what the server stored.
- **Security review** with fixes and regression tests ([`docs/security.md`](docs/security.md)):
  - a race in the sign-in rate limits;
  - production silently trusting the development origin;
  - memory exhaustion from parallel password hashing;
  - strict security headers (CSP, framing, HSTS).
- **Deployment readiness** ([`docs/deployment.md`](docs/deployment.md)):
  - a `Dockerfile` that serves the API and the built frontend from one origin;
  - `backend/scripts/start.py` (validate settings, migrate, seed, serve);
  - a Render Blueprint (`render.yaml`);
  - stricter production settings.
- **Stable tests:** two frontend tests depended on typing speed. They were fixed, and the save timing is now tested with fake timers.

### Phase 6: accounts and saved progress (`/register`, `/signin`, `/account`)

- **Accounts:** register with an email address, display name, and password, then sign in and out. Passwords are hashed with **Argon2id**; only the hash is stored.
- **Server-side sessions:** a random session id in an `HttpOnly`, `SameSite=Lax` cookie (`Secure` in production). Only a SHA-256 hash of the id is stored. Sessions expire after 14 days, are renewed at every sign-in, and are revoked on the server at sign-out.
- **Request protection:**
  - **CSRF:** a per-session CSRF token on every state-changing request, plus an origin check.
  - **CORS:** exact origins only (`*` is refused).
  - **Rate limits:** sign-in, registration, and password checks are limited, with the counters stored in PostgreSQL so every worker shares them.
- **Saved progress:** Arena grid marks and notes, and the case notebook (notes, working theory, evidence links, accepted hint facts), are saved to the account.
  - **On every device:** progress resumes wherever the player signs in.
  - **Per version:** each record belongs to the exact published version, so an update never reinterprets old progress.
  - **No overwrites:** saves use a revision number, so a stale tab or device can never silently overwrite newer progress; the player chooses which version to keep.
  - **Server-verified completion:** a puzzle or case is marked solved only by the server's own answer check; the client cannot mark it solved.
- **Dashboard and settings:**
  - **Dashboard:** recent Arena and case activity, unfinished and completed items, and Resume links.
  - **Settings:** change the display name or password (a password change signs out other devices), sign out other devices, or delete the account.
- **Lab ownership:** drafts created while signed in belong to the account and only the owner can open them. Anonymous edit-key drafts still work, and can be **claimed** into an account; the key then stops working.
- **Anonymous play still works.** Progress then stays in the browser, and the page says so. An explicit **Import from this browser** moves it into an account.
- **Not included:** no password reset by email (no email service is configured), no email verification, and no AI features.
- **Details:** see [`docs/accounts.md`](docs/accounts.md).

### Phase 5: Mystery Lab (`/lab`)

- **Author puzzles:** build them from categories, items, and clues. Each clue holds one or more formal constraints, chosen with form controls; every constraint type the solver supports is available, including a statement builder for truth-and-lie puzzles.
- **Validate with the real solver** on the server, with bounded limits. The report shows definition problems, the status (**INCONSISTENT / UNIQUE / MULTIPLE / UNVERIFIED**), whether the result is proven, search statistics, contradictions, ambiguous items, and (author-only) the verified solution.
- **Preview** a draft exactly as the Arena would show it.
- **Publish safely:** the server re-validates on every publish, and only a proven-UNIQUE puzzle becomes a **new version**. Published versions are never modified, and a failed publish writes nothing.
- **Generate candidate puzzles:** plant an answer, add true clues until the puzzle is unique, then remove clues one at a time, re-checking uniqueness after each removal. The result is a draft, not a published puzzle.
- **Access:** drafts created while signed in belong to the account (Phase 6). Anonymous drafts have a private edit key kept in the browser. The Lab is off in production unless `LAB_ENABLED=true`; when on there, it is for signed-in accounts only, with their own puzzles and quotas ([rules](docs/mystery-lab.md#public-lab-in-production)).
- **Details:** see [`docs/mystery-lab.md`](docs/mystery-lab.md).

### Phase 4: Detective Mysteries (`/cases`)

- **Three original cases**, each with a different deduction pattern: a country-house theft, an auction-vault timeline, and a polar-station sabotage with one lying witness. Every case is proven **UNIQUE** by the solver before it's published.
- **Narrative and logic are kept apart.** Every key piece of evidence is linked to the formal constraint it stands for. Background evidence and suspects' own claims are labelled as such.
- **Investigation workspace:** briefing, suspect profiles, evidence (with your own tentative connections), a timeline that separates known order from unknown, a board, notes, solver-backed hints, and an accusation form.
- **Server-checked accusations:** the server checks each accusation with the solver's independent checker. A wrong accusation reveals only a count. The culprit and epilogue appear only after a correct accusation.
- **Details:** see [`docs/detective-mysteries.md`](docs/detective-mysteries.md).

### Phase 3: Logic Puzzle Arena (`/arena`)

- **Puzzles:** four published, solver-verified puzzles, stored in PostgreSQL as immutable versions. They cover grid, ordering, and truth-and-lie types.
- **Seeding:** a repeatable seed command publishes a puzzle **only** if the solver proves it has exactly one solution.
- **Playing:** browse puzzles, read the clues, and mark the grid by mouse or keyboard. Notes and marks are kept in the browser, or in your account when signed in (Phase 6). Restart at any time.
- **Answer checks:** done **on the server** by the solver's independent checker. A wrong answer reveals only how many clues are broken.
- **Hints:** come from the solver's forced deductions (never guesses), cite the clue they rely on, and point out a mark that contradicts the clues.
- **Privacy:** public API responses never include the solution, and tests check this.
- **Details:** the puzzle format, API, and security rules are in [`docs/arena.md`](docs/arena.md).

### Phase 2: constraint solver (`backend/solver/`)

- A **standalone Python package** with no web, database, or AI imports. It validates puzzle definitions and solves them with constraint propagation plus backtracking (minimum-remaining-values heuristic).
- **Constraint types:** `same`, `different`, `fixed`, `excluded`, `all_different`, ordering (`before`, `after`, `adjacent`, `offset`), and truth-and-lie (`claim` with not/and/or/iff, and `truth_count`).
- **Statuses:**
  - `INCONSISTENT` / `UNIQUE`: proven by an exhaustive search.
  - `MULTIPLE`: two verified solutions found.
  - `UNVERIFIED`: a node or time limit stopped the search before the answer was proven. Uniqueness is never claimed without proof.
- **Independent verification:** every solution is checked against the puzzle definition by separate code before it is returned.
- **Deduction trace and hints:** the trace separates forced deductions from search guesses, and hints only ever use forced deductions.
- **Five example puzzles** with outcomes checked by tests: `python -m solver.examples`.
- Full details are in [`backend/solver/README.md`](backend/solver/README.md).

### Phase 1: foundation


- A **FastAPI backend** with environment-based configuration, consistent JSON error responses, and `GET /api/health`.
  - The health endpoint opens a real database connection and reports the current migration version.
  - It returns **HTTP 200** when the database is connected, and **HTTP 503** with `"status": "degraded"` when it is not.
  - Error details (hosts, users, passwords) are logged on the server, never sent to clients.
- **PostgreSQL** through SQLAlchemy 2 and psycopg 3, with **Alembic** migrations.
  - The first migration creates a small `app_metadata` table that proves models, migrations, and the database agree.
- A **React + TypeScript + Vite + Tailwind** frontend.
  - It shows the live backend and database status, with loading, healthy, degraded, and unreachable states and a "Check again" button.
- **Tests:** pytest for the backend and Vitest with Testing Library for the frontend.
- **GitHub Actions CI** that runs both test suites against a throwaway PostgreSQL container and builds the frontend.

## Brand

| Asset | Where | Notes |
|---|---|---|
| Name, tagline, description | `frontend/src/app/brand.ts` | Repeated in `frontend/index.html` (checked by `src/app/brand.test.tsx`). |
| Mark and wordmark | `frontend/src/components/Logo.tsx` | The lens and clue are gold; the labyrinth takes the text colour, so it works on light or dark backgrounds. |
| Favicon | `frontend/public/favicon.svg` | The mark on a navy tile. |
| App icons, link-preview card | `frontend/public/icon-192.png`, `icon-512.png`, `apple-touch-icon.png`, `og-image.png` | Generated from the favicon: `node scripts/render-brand-assets.mjs` in `frontend/` (uses the Playwright Chromium the e2e tests install). |
| Web app manifest | `frontend/public/manifest.webmanifest` | Served as `application/manifest+json`. |

The link-preview tags in `index.html` name the live site (`https://mystery-engine-3bwh.onrender.com/`) because crawlers need absolute URLs; change them if the site moves.

**Identifiers that keep the old name, on purpose.** Renaming any of these would break something users or operators rely on, and none is shown in the interface:

- browser storage keys (`mystery-engine:arena:…`, `mystery-engine:case:…`, `mystery-engine:lab:drafts`): renaming them would lose anonymous players' saved progress and Lab edit keys;
- the CSRF key label (`mystery-engine:csrf:v1`): renaming it would invalidate every signed-in session's CSRF token;
- the `mystery_session` cookie, database and role names (`mystery_engine`, `mystery_engine_test`, `mystery_engine_app`), and the applied migration's schema marker;
- package names (`mystery-engine-frontend`, `mystery-engine-backend`), the Render service name and URL (`mystery-engine`), and the repository name.

## Architecture

```
Browser ──► Vite dev server (localhost:5173) ──/api proxy──► FastAPI (localhost:8000) ──► PostgreSQL (localhost:5432)
            React + TypeScript + Tailwind                    SQLAlchemy 2 + Alembic         database: mystery_engine
```

- In **development**, the browser only talks to the Vite dev server. Vite forwards `/api/*` to FastAPI, so no CORS setup is needed locally.
- In **production**, one container serves the API under `/api` and the built frontend everywhere else, so both share one origin (`FRONTEND_DIST`; see [`docs/deployment.md`](docs/deployment.md)). `CORS_ORIGINS` must list that `https://` origin explicitly.
- The solver (`backend/solver/`) is a separate, pure Python package with no web or database code, so it can be tested on its own. Later phases call it from FastAPI routes.

### Repository layout

```
backend/
  app/
    main.py              # create_app() application factory
    api/router.py        # mounts every route under /api
    api/deps.py          # session lookup, CSRF rules, session cookie
    api/routes/          # health, auth, account, progress (/me), arena, cases, lab
    core/config.py       # settings from environment / backend/.env
    core/errors.py       # consistent JSON error responses
    core/security.py     # Argon2id hashing, session and CSRF tokens
    core/origin.py       # refuses state-changing requests from other sites
    core/logging.py
    db/base.py           # SQLAlchemy Base with naming conventions
    db/session.py        # engine, per-request sessions (always closed)
    models/              # ORM models: puzzles, cases, lab_drafts, users, user_sessions, auth_rate_limits, arena/case progress
    content/             # seed content: Arena puzzles and detective cases
    schemas/             # Pydantic response models
    services/health.py   # the database check itself
    services/arena.py    # Arena: puzzle loading, answer checks, hints
    services/publishing.py  # validate, solve, and publish puzzles (UNIQUE only)
    services/cases.py    # detective cases: loading, accusations, hints
    services/case_publishing.py  # dossier integrity checks + case publishing
    services/lab.py      # Mystery Lab: drafts, validation, preview, publishing
    services/lab_generator.py  # solver-verified puzzle generation
    services/auth.py     # registration, sign-in, sessions, rate limits, account settings
    services/progress.py # saved progress: validation, revisions, server-recorded results
    seed.py              # python -m app.seed
  solver/                # standalone constraint solver (see solver/README.md)
    model.py             # puzzle, category, constraint, and claim definitions
    validation.py        # definition checks -> ValidationIssue list
    propagators.py       # one propagator per constraint type (registry)
    atoms.py, claims.py  # same/different/ordering relations; truth-and-lie logic
    search.py            # propagation loop, MRV backtracking, statuses, limits
    verify.py            # independent solution checker
    hints.py             # hints from forced deductions only
    examples.py          # verified example puzzles
  alembic/               # migration environment and versions/
  scripts/setup_local_db.sql  # one-time local database + role setup
  tests/                 # api/, db/, config, solver/, arena/, cases/, lab/, accounts/ tests
  alembic.ini
  pyproject.toml         # dependencies and pytest settings
  requirements.lock.txt  # exact, tested dependency versions
  .env.example
frontend/
  src/
    api/                 # API client (base URL handling, health request)
    app/                 # router setup and page layout
    components/          # shared UI pieces
    features/status/     # system status panel (the /status page) and its hook and tests
    features/arena/      # Arena list, puzzle page, grid, progress storage, and tests
    features/cases/      # case list, investigation workspace, model, and tests
    features/lab/        # Lab landing page, draft editor, constraint editor, and tests
    features/auth/       # session state (AuthProvider), sign-in and registration pages
    features/account/    # dashboard and settings pages
    features/progress/   # account-backed progress syncing and save-status display
    pages/               # route pages
    test/                # test setup and helpers
  vite.config.ts         # dev proxy and Vitest config
  package.json / package-lock.json
  .env.example
  e2e/                   # Playwright end-to-end journeys, global setup (starts/stops the server)
  playwright.config.ts
backend/scripts/start.py       # production start: validate settings, migrate, seed, serve
backend/scripts/e2e_server.py  # the same start path on the disposable test database, for e2e
Dockerfile, .dockerignore      # one production image (frontend build + API)
render.yaml                    # optional Render Blueprint (no secrets, no database)
.github/workflows/ci.yml       # backend, frontend, and end-to-end jobs
```

## Prerequisites (Windows)

| Tool | Version used | Check |
|---|---|---|
| Python | 3.11 | `python --version` |
| Node.js | 22 or 24 (developed on 24) | `node --version` |
| PostgreSQL | 18 (local Windows service) | `psql --version` |
| Git | any recent | `git --version` |

> Use `python`, **not** `py`. On this machine the `py` launcher selects an old Python 3.7.

All commands below are for **PowerShell** in VS Code, starting from the repository root.

## First-time setup

### 1. Backend dependencies

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.lock.txt
.\.venv\Scripts\python -m pip install -e . --no-deps
```

`requirements.lock.txt` pins the exact versions the tests passed with. To pick up newer versions instead, use `pip install -e ".[dev]"`.

The commands call `.\.venv\Scripts\python` directly, so the virtual environment never needs activating. If you prefer to activate it with `.\.venv\Scripts\Activate.ps1`, you may first need `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### 2. Database and role (once)

This creates:

- a login role `mystery_engine_app`. It is **not** a superuser and cannot create databases or roles.
- the databases `mystery_engine` (development) and `mystery_engine_test` (integration tests), both owned by that role.

Run from `backend/`:

```powershell
psql -h localhost -U postgres -d postgres -f scripts/setup_local_db.sql
```

psql asks for:

1. the **postgres admin password**, then
2. a **new password for `mystery_engine_app`**, typed twice.

Passwords are typed into psql's own prompts. They are not written to any file or shown in the terminal.

The script is safe to re-run: it never drops anything, skips objects that already exist, and doesn't touch other databases or roles. Running it again only resets the app role's password.

**pgAdmin alternative:**

1. Create a Login Role `mystery_engine_app` with "Can login" checked and nothing else.
2. Create the databases `mystery_engine` and `mystery_engine_test`, each with that role as owner.

### 3. Environment configuration

```powershell
Copy-Item .env.example .env    # skip if backend/.env already exists
code .env                      # set DB_PASSWORD to the app role password
```

| Variable | Purpose |
|---|---|
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Local connection details. Special characters in the password are fine; the app escapes them when building the URL. |
| `DATABASE_URL` | Optional full URL for hosted databases (e.g. Neon). Takes priority over the `DB_*` values. `postgres://` and `postgresql://` URLs are both accepted. |
| `TEST_DB_NAME` | Disposable database for integration tests, using the same credentials. The name **must end in `_test`**; the tests refuse to run otherwise because they empty it. |
| `CORS_ORIGINS` | Comma-separated frontend origins allowed to call the API (exact origins; `*` is rejected because sessions use cookies). Also used to refuse writes from other sites. |
| `LAB_ENABLED` | Turns the Mystery Lab on or off. When unset, it's on except in production. In production it is then for signed-in accounts only, with quotas. |
| `AUTH_MAX_REGISTRATIONS_TOTAL` | Registrations per hour from all clients together (default 100). |
| `SESSION_*`, `AUTH_*` | Optional session lifetime, cookie, and rate-limit settings. The defaults suit local development; see [`docs/accounts.md`](docs/accounts.md#configuration). |
| `APP_ENV` | `development`, `test`, or `production`. Production disables `/api/docs`. |
| `LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, or `ERROR`. |

`backend/.env` is ignored by Git. Only `.env.example` files, which contain placeholders, are committed.

The frontend needs no `.env` for local development. `frontend/.env.example` documents `VITE_API_BASE_URL`, which is used for production builds, and `API_PROXY_TARGET`. Never put secrets in `VITE_*` variables: they are embedded in the public JavaScript.

### 4. Apply migrations

From `backend/`:

```powershell
.\.venv\Scripts\alembic upgrade head     # create or upgrade tables in a fresh or existing database
.\.venv\Scripts\alembic current          # show the database's migration version (expect: 0005 (head))
.\.venv\Scripts\alembic history          # list all migrations
.\.venv\Scripts\alembic upgrade head --sql   # preview the SQL without running it
```

`upgrade head` only ever moves forward and is safe to run repeatedly. Avoid `alembic downgrade` on a database with data you care about, because downgrades drop tables.

Migrations:
- `0001` creates the `app_metadata` marker.
- `0002` adds the Arena tables (`puzzles`, `puzzle_versions`, `puzzle_attempts`).
- `0003` adds detective cases (`cases`, `case_versions`, and `puzzles.kind`).
- `0004` adds Mystery Lab drafts (`lab_drafts`).
- `0005` adds accounts, sessions, rate-limit counters, saved progress, and draft ownership (`users`, `user_sessions`, `auth_rate_limits`, `arena_progress`, `case_progress`, `lab_drafts.owner_id`). Existing drafts are unchanged.

### 4b. Seed the Arena puzzles and detective cases

```powershell
.\.venv\Scripts\python -m app.seed      # prints created / unchanged / new_version for each puzzle and case
```

Run it after `upgrade head`.
- **Safe to repeat:** unchanged puzzles are skipped, nothing is deleted, and recorded attempts are untouched.
- **Unique only:** each puzzle is solved again and published only if the solver proves it **UNIQUE**. Otherwise the run writes nothing.

See [`docs/arena.md`](docs/arena.md) to add a puzzle and [`docs/detective-mysteries.md`](docs/detective-mysteries.md) to add a case.

### 5. Frontend dependencies

```powershell
cd frontend
npm ci
```

## Running locally (two VS Code terminals)

**Terminal 1: backend** (from `backend/`)

```powershell
.\.venv\Scripts\python -m uvicorn app.main:create_app --factory --reload --port 8000
```

**Terminal 2: frontend** (from `frontend/`)

```powershell
npm run dev
```

Then open **http://localhost:5173**.
- The home page features three puzzles and three cases (one per difficulty first) loaded from `GET /api/arena/puzzles` and `GET /api/cases`, with links to open them. Each list loads on its own; if one fails, that section offers **Try again** and the rest of the page still works.
- **System status** (footer link, or **http://localhost:5173/status**) shows the live result of `GET /api/health`.
- **Arena** in the header (or **http://localhost:5173/arena**) lists the playable puzzles.
- **Cases** (or **http://localhost:5173/cases**) lists the detective cases.
- **Lab** (or **http://localhost:5173/lab**) opens the puzzle-authoring workspace.
- **Sign in** (top right) leads to sign-in and registration. When signed in, **Account** shows your progress and settings.

| URL | What |
|---|---|
| http://localhost:5173 | Frontend |
| http://localhost:8000/api/health | Health check (JSON) |
| http://localhost:8000/api/arena/puzzles | Published Arena puzzles (JSON) |
| http://localhost:8000/api/cases | Published detective cases (JSON) |
| http://localhost:8000/api/docs | Interactive API docs (not available in production) |

## Testing and building

**Backend** (from `backend/`):

```powershell
.\.venv\Scripts\python -m pytest            # all tests
.\.venv\Scripts\python -m pytest -m "not integration"   # skip tests that need PostgreSQL
.\.venv\Scripts\python -m pytest tests/solver           # solver tests only
.\.venv\Scripts\python -m pytest tests/arena            # Arena API, seeding, and contract tests (need the test DB)
.\.venv\Scripts\python -m pytest tests/cases            # Detective Mysteries API, publishing, and contract tests (need the test DB)
.\.venv\Scripts\python -m pytest tests/lab              # Mystery Lab drafts, validation, publishing, generator (need the test DB)
.\.venv\Scripts\python -m pytest tests/accounts         # accounts, sessions, CSRF, rate limits, saved progress, Lab ownership (need the test DB)
.\.venv\Scripts\python -m solver.examples               # run the example puzzles
```

- **Solver tests** need no database or server. They include a comparison with an independent brute-force solver on 250 seeded random puzzles. On the development machine, the 518 solver tests took about 30 seconds and the full backend suite about 40 seconds. A busy machine is slower.

- Unit tests never touch your databases. The healthy case uses an in-memory SQLite engine; the unavailable case points at a closed port.
- **Integration tests** run real migrations against PostgreSQL. They run when `TEST_DB_NAME` (in `backend/.env`) or `TEST_DATABASE_URL` is set, and show as *skipped* otherwise. Once configured, they **fail** if the test database can't be reached, so a broken setup is never hidden. They upgrade, check, and then downgrade the **test** database only.

**Frontend** (from `frontend/`):

```powershell
npm test            # run tests once
npm run test:watch  # rerun tests on save
npm run typecheck   # TypeScript only (app and end-to-end tests)
npm run build       # type-check + production build into frontend/dist
npm run preview     # serve the production build locally
npm run e2e         # build, then run the end-to-end journeys (needs the test database; see below)
```

**End-to-end** (from `frontend/`): `npm run e2e`.
- **What it starts:** it builds the frontend, then `e2e/global-setup.ts` starts `backend/scripts/e2e_server.py`. That script:
  - refuses any database not named `*_test`;
  - migrates the test database and **empties** it;
  - runs the production start path, in production mode with the Lab enabled deliberately, on http://127.0.0.1:8123.
- **Browser:** locally it uses the installed Google Chrome.
- **Results:** the 13 tests run at 1280 px and 375 px (26 in total), in about 2 minutes.
- **Never run it at the same time as the backend `pytest` suite:** both use the test database.
- **Server log:** `frontend/test-results/e2e-server.log`.

**CI** (`.github/workflows/ci.yml`) runs on every push to `main` and on every pull request:

- **Backend:** Python 3.11 and 3.12 against a `postgres:18` service container. It applies migrations, then runs all tests, including integration tests.
- **Frontend:** Node 22 and 24. It runs `npm ci`, the tests, and the build.
- **End-to-end:** after both pass, Playwright's Chromium runs `npm run e2e` against a fresh `postgres:18` container. Traces of failed tests are kept as an artifact.

CI uses throwaway credentials that exist only inside the container. It never deploys.

## Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Status page: **"API unreachable"** | The backend isn't running. Start Terminal 1. Check http://localhost:8000/api/health directly. |
| Status page: **"Database unavailable"** (HTTP 503) | PostgreSQL is stopped or `backend/.env` is wrong. Check the service with `Get-Service postgresql*`, check credentials in `.env`, and look at the backend terminal log, which names the error type. |
| Status page: Migration **"Not applied"** | Run `.\.venv\Scripts\alembic upgrade head` in `backend/`. |
| Lab says **"This browser does not hold the edit key"** | Anonymous drafts can only be opened in the browser that created them (the key is in this site's local storage). If the draft belongs to your account, sign in. To keep an anonymous draft in your account, open the Lab in its original browser while signed in and choose **Claim to my account**. |
| **"Too many attempts"** when signing in | Too many failed sign-ins for that email or from this computer. Wait for the time shown (15 minutes by default). |
| Signed out unexpectedly / **"Your session has ended"** | The session expired (14 days), you signed out elsewhere, or your password was changed on another device. Sign in again. Unsaved changes stay on the open page until you leave it. |
| `npm run e2e`: **"Port 8123 is already in use"** | An earlier end-to-end server is still running. Stop it (Task Manager: the `python` process running `e2e_server.py`), or set `E2E_PORT` to another port. |
| `npm run e2e`: **"e2e server exited early"** | Read `frontend/test-results/e2e-server.log`. Usually the test database isn't configured (`TEST_DB_NAME` in `backend/.env`) or `npm run build` failed. |
| Sign-in works locally but **not in production** | Production requires HTTPS (the session cookie is `Secure`) and the frontend origin in `CORS_ORIGINS`. See [`docs/accounts.md`](docs/accounts.md#local-http-versus-production-https). |
| "Forgot password" | Password reset by email is not available yet; no email service is configured. |
| `/api/lab/...` returns **404** in production | The Lab is off in production unless `LAB_ENABLED=true`. The frontend hides it when `GET /api/health` reports `"features": {"lab": false}`; a client built before this change still links to it. |
| Lab returns **429** `lab_limit_reached` or **503** `lab_busy` | A production quota was reached (wait for `Retry-After`), or every solver slot was busy (retry in a few seconds). |
| Cases page says **"No cases have been published yet"** | Run `.\.venv\Scripts\alembic upgrade head`, then `.\.venv\Scripts\python -m app.seed` in `backend/`. |
| Arena says **"No puzzles have been published yet"** | Run `.\.venv\Scripts\alembic upgrade head`, then `.\.venv\Scripts\python -m app.seed` in `backend/`. |
| Arena puzzle says it **"has been updated since you opened it"** | The puzzle was re-seeded with new content. Click **Reload puzzle**. Progress for the old version stays in the browser under that version. |
| Backend exits with **"Database is not configured"** | `backend/.env` is missing or lacks `DB_HOST`/`DB_NAME`/`DB_USER`. Copy `.env.example` to `.env`. |
| `password authentication failed for user "mystery_engine_app"` (backend log) | `DB_PASSWORD` doesn't match. Re-run the setup script to set a new password, then update `.env`. |
| `database "mystery_engine" does not exist` | Run the database setup script (step 2). |
| **Port 8000 or 5173 already in use** | Find the process: `Get-NetTCPConnection -LocalPort 8000 \| Select OwningProcess`, then stop it, or use another port. For the backend, `--port 8001` together with `API_PROXY_TARGET=http://127.0.0.1:8001` in `frontend/.env.local`. Vite's port is fixed (`strictPort`) so the proxy and CORS settings stay predictable. |
| `http://127.0.0.1:5173` doesn't load | Vite listens on `localhost`, which may resolve to IPv6 (`::1`). Use **http://localhost:5173**. |
| `py` runs Python 3.7 / `No module named ...` | Use `python` or `.\.venv\Scripts\python`, never `py`. If `.venv` is broken, delete `backend/.venv` and repeat step 1. It only holds installed packages. |
| `Activate.ps1 cannot be loaded` | PowerShell's execution policy. Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, or call `.\.venv\Scripts\python` directly as shown above. |
| `npm ci` fails with EPERM / file locks | OneDrive may be syncing `node_modules`. Pause OneDrive syncing and retry. Consider marking `node_modules` and `.venv` as "free up space" / excluded in OneDrive. |
| Integration tests **skipped** | Expected when neither `TEST_DB_NAME` (in `backend/.env`) nor `TEST_DATABASE_URL` is set. |
| Integration tests **error** with `OperationalError` | `TEST_DB_NAME` is set but the test database is missing or the password is wrong. Run the setup script (step 2) and check `DB_PASSWORD`, or use `pytest -m "not integration"` meanwhile. |
| "Refusing to run integration tests on database ..." | The configured test database name doesn't end in `_test`. This guard stops tests from emptying real data. |

## Roadmap

Planned but **not yet implemented**:

- **Optional AI assistance** (deferred from Phase 6). The solver's results would always take priority.
- **Email-based features:** password reset and email verification, once an email provider is chosen.
- **Going live:** needs a hosting account, a production PostgreSQL database, and the public origin. The steps are in [`docs/deployment.md`](docs/deployment.md#what-is-needed-to-go-live).

Phases 1–7 (foundation, solver, Logic Puzzle Arena, Detective Cases, Mystery Lab, accounts and saved progress, end-to-end tests and security review) are done. The application is **not deployed**, and AI features do not exist.
