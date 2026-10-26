# Accounts, sessions, and saved progress (Phase 6)

This document describes how accounts work, how sessions are protected, what is
saved for signed-in players, and what is still missing. Everything here is
enforced by the backend. The frontend only reflects what the server says.

- [Accounts](#accounts)
- [Sessions and cookies](#sessions-and-cookies)
- [CSRF and cross-site protection](#csrf-and-cross-site-protection)
- [Rate limiting](#rate-limiting)
- [Saved progress](#saved-progress)
- [Anonymous play](#anonymous-play)
- [Mystery Lab ownership](#mystery-lab-ownership)
- [Account settings](#account-settings)
- [Configuration](#configuration)
- [Local HTTP versus production HTTPS](#local-http-versus-production-https)
- [Database tables (migration 0005)](#database-tables-migration-0005)
- [API reference](#api-reference)
- [Tests](#tests)
- [Limitations](#limitations)

## Accounts

**Registering** (`/register` in the app, `POST /api/auth/register`) needs:

| Field | Rules |
|---|---|
| Email address | Trimmed and lower-cased before it is stored or looked up, so `Ada@Example.test ` and `ada@example.test` are the same account. At most 254 characters, in the usual `name@domain.tld` form. |
| Display name | 1–60 characters. Runs of spaces are collapsed; control characters are refused. |
| Password | 10–128 characters, not only spaces, at least 4 different characters, not on a short list of very common passwords, and not the email address. |

- **Field-level errors:** problems come back as a standard `validation_error` with one entry per field (`details[].loc` ends with the field name), and the forms show them next to the field.
- **Password storage:** passwords are hashed with **Argon2id** (`argon2-cffi`) using OWASP's recommended minimum parameters (19 MiB memory, 2 iterations, 1 lane). Only the hash is stored, never the password or any reversible form of it. If the parameters are raised later, existing hashes are upgraded the next time the user signs in.
- **Stored personal data:** email address, display name, password hash, and timestamps. Nothing else (no IP addresses, no user agents).
- **Duplicate email addresses:** registering an address that is already used returns `409 email_unavailable` and creates nothing. This does reveal that the address has an account. Hiding that properly needs email verification, which does not exist yet (see [Limitations](#limitations)). Registration is rate-limited to slow down probing.

**Signing in** (`/signin`, `POST /api/auth/login`):

- **Generic failure:** a wrong password and an unknown email address get the **same** `401 invalid_credentials` response. An unknown address also costs the same Argon2 work as a wrong password, so response times do not tell them apart.
- **Disabled accounts:** an account whose status is `disabled` cannot sign in (same 401), and its existing sessions stop working at once. There is no admin interface for disabling accounts yet; the status exists for future use.

## Sessions and cookies

- **Session id:** a successful sign-in, registration, or password change creates a fresh session. Its id is 32 random bytes (`secrets.token_urlsafe(32)`). The browser gets the id in a cookie; the database stores only its **SHA-256 hash** (`user_sessions.token_hash`). Someone who reads the database cannot use the hashes as cookies.
- **Session rotation:** if the browser already had a session cookie (for example someone else's, on a shared computer), that session is revoked when the new one is issued. This prevents session fixation.
- **Cookie attributes** (`mystery_session` by default):

  | Attribute | Value | Why |
  |---|---|---|
  | `HttpOnly` | always | JavaScript (including any injected script) cannot read the session id. |
  | `Secure` | always in production; off by default for local HTTP | The cookie is only sent over HTTPS. |
  | `SameSite` | `Lax` by default | Other sites cannot make the browser send it with their POST requests. |
  | `Path` | `/api` | Sent only to the API. |
  | `Max-Age` | `SESSION_TTL_HOURS` (default 336 = 14 days) | |

- **Lifetime:** sessions have an **absolute** lifetime of `SESSION_TTL_HOURS` from sign-in; the server rejects them after `expires_at` whatever the cookie says. There is no idle timeout.
- **Invalid sessions:** expired, revoked, malformed, and unknown session cookies are all treated as "not signed in". `GET /api/auth/session` also clears such a cookie.
- **Signing out** (`POST /api/auth/logout`) marks the session revoked in the database and clears the cookie. A copied cookie value stops working immediately, on every endpoint. Expired and revoked sessions of the same user are deleted the next time that user signs in.
- **In the frontend:** the app calls `GET /api/auth/session` on start and treats only that answer as proof of identity. Nothing about identity is read from `localStorage`. The CSRF token is held in memory only.

## CSRF and cross-site protection

Cookies are sent automatically, so the API also has to check that state-changing requests come from this app:

1. **CSRF token.** For a signed-in session, every `POST`, `PUT`, `PATCH`, and `DELETE` must carry the header `X-CSRF-Token`.
   - **Its value:** an HMAC-SHA256 of the session id. It is returned by `/api/auth/session`, `/login`, `/register`, and `/account/password`. It is different for every session and changes whenever the session changes.
   - **Why other sites cannot forge it:** they cannot read it (CORS blocks reading the response), and they cannot compute it (they never see the session id).
   - **How each kind of endpoint handles a missing token:**
     - **Account, progress, and sign-out endpoints:** `403 csrf_failed`.
     - **Mystery Lab** (when signed in): `403 csrf_failed`.
     - **Public game endpoints** (Arena check and hint, case accusation and hint): the request is still answered, but **anonymously**. Nothing is recorded to the account, so a forged request cannot change a player's progress.
2. **Origin check.** Every state-changing `/api/*` request that has an `Origin` header must come from an origin in `CORS_ORIGINS` or from the API's own origin, or it is refused with `403 origin_not_allowed` before any route runs. Browsers send `Origin` on such requests. Requests without one (curl, scripts) are not browser CSRF, and still need the CSRF token to act for a user.
3. **CORS.** Credentials are allowed only for the exact origins in `CORS_ORIGINS`. A `*` entry is rejected at startup in every environment, because a wildcard would let any site read authenticated responses.
4. **No caching.** Every account, session, progress, and Lab response is sent with `Cache-Control: no-store`.

## Rate limiting

The counters are rows in PostgreSQL (`auth_rate_limits`), updated with a single atomic `INSERT … ON CONFLICT` statement. Each attempt **reserves** a slot before the password is checked (committed first), and a successful sign-in gives the slot back. Simultaneous guesses therefore cannot slip past the limit; this was a defect found and fixed in Phase 7 ([security.md](security.md)). Every worker and process shares them, and they survive restarts; there is no in-memory counter. Bucket names are SHA-256 hashes, so no email address or IP address is stored in clear.

| What | Limit (defaults) | Result when exceeded |
|---|---|---|
| Failed sign-ins for one email address | 5 per 15 minutes (`AUTH_MAX_FAILURES_PER_ACCOUNT`, `AUTH_WINDOW_MINUTES`) | `429 too_many_attempts` with `Retry-After`. Blocks even the correct password until the window ends; a successful sign-in resets this counter. |
| Failed sign-ins from one client address | 30 per 15 minutes (`AUTH_MAX_FAILURES_PER_CLIENT`) | Same; slows password spraying across many accounts. |
| Registrations from one client address | 10 per hour (`AUTH_MAX_REGISTRATIONS_PER_CLIENT`) | Same; every attempt counts, including rejected ones. |
| Registrations from all clients together | 100 per hour (`AUTH_MAX_REGISTRATIONS_TOTAL`) | Same. Does not use the client address, so forged `X-Forwarded-For` headers cannot get around it. |
| Wrong current password (change password, delete account) | Same as per-account sign-in | Same. |

The "client address" is what uvicorn reports. Behind a reverse proxy, run uvicorn with `--proxy-headers --forwarded-allow-ips=<proxy address>`. Otherwise every request appears to come from the proxy and shares one bucket.

## Saved progress

Signed-in players' progress is stored in the database and follows them to any device where they sign in.

**What is saved, per exact published version:**

| | Arena (`arena_progress`) | Cases (`case_progress`) |
|---|---|---|
| The player's work (`state`) | grid marks (`"entity\|row"` → yes/no, player/hint) and notes (≤ 2000 characters) | notes (≤ 4000), working theory (entity → suspect), evidence links (≤ 200), facts accepted from hints (≤ 150) |
| Written only by the server | status, attempts, hints used, first solved time, history of the last 50 checks | the same, for accusations |

**Rules:**

- **Server-verified completion.** A puzzle or case becomes `solved` only when the server's own answer check or accusation finds it correct. The save endpoint rejects any `status`, `solved`, or `attempts` field (`422`). Checks and hints made while signed in, with the CSRF token, are recorded in the same database transaction as the anonymous attempt record.
- **Version-bound.** A row belongs to one published version (`puzzle_version_id` / `case_version_id`). When a puzzle or case is updated, the player starts the new version fresh. The old row is kept and shown on the dashboard as "updated since you played", but it can't be loaded or saved as the new version (`409 version_mismatch`). Progress is never reinterpreted against a different version.
- **Validated.** Every id in a saved state must exist in that exact version: items, rows, suspects, evidence, and events. Validation never looks at the solution, so a refused save cannot reveal it.
- **No solutions are stored.** Neither the culprit nor the epilogue is stored in the progress record. `GET …/progress` for a case includes them only when the status is `solved`, which means the player's own correct accusation was verified by the server.
- **Own records only.** Every query filters by the user id from the session. No endpoint accepts a user id or record id, so changing a URL or body cannot reach another player's notes or attempts.

**Conflicts.** Every save sends the `revision` it was based on, and the server bumps the revision on each save.

- **Stale saves are refused.** If another tab or device saved first, the save is refused with `409 stale_revision` and the current revision. Nothing is overwritten.
- **The player decides.** The page keeps the player's work and offers **Load the saved version** or **Keep this page's version**. "Keep" re-reads the revision and saves on top of it.
- **Concurrent saves.** Each save locks the row (`SELECT … FOR UPDATE`), so when several devices save on the same revision at once, exactly one succeeds. Tests check this.

**Save states in the interface:**

- **The states:** *Saved to your account*, *Unsaved changes*, *Saving…*, *Not saved* (with the reason and a retry button; the work stays on the page), *Saved elsewhere* (the conflict choice), and *Saved progress could not be loaded*.
- **Batched saves:** edits are saved about 1.2 seconds after the last change, so a burst of edits makes one request.
- **Leaving the page:**
  - Closing or reloading the tab with unsaved work asks for confirmation.
  - Leaving within the app, or hiding the tab, sends a last save (`keepalive`).
- **Restart** asks for confirmation. It saves pending work, then calls `POST …/progress/restart`, which:
  - clears marks (or the working theory) and the current counters;
  - keeps notes;
  - keeps the record that the version was completed once (`completed`, `solved_at`, `history`).

**The dashboard** (`/account`, `GET /api/me/progress`) shows real data only:

- counts of completed and unfinished items;
- *Continue where you left off*;
- every Arena puzzle and case played, with placed/total, attempts, last activity, and a Resume or Open link.

Rows for outdated versions are labelled as such and offer no Resume link.

## Anonymous play

- **No account needed:** anyone can browse, play, check answers, ask for hints, and make accusations without an account, exactly as before. Progress then stays in this browser's `localStorage`, and the pages say so: "Progress is saved in this browser only. Sign in to keep it on every device."
- **Importing earlier progress:** when a signed-in player opens a puzzle or case that has no saved progress in their account, but this browser has anonymous progress for that exact version, the page offers **Import from this browser**. Nothing is copied unless the player clicks it. Only marks and notes (or the case notebook) are sent, and the server validates them like any save. Local counters and "solved" flags are not imported, because they cannot be trusted.
- **Shared computers:** signed-in progress is never written to `localStorage`. When a different user signs in, every open page that holds private work is reset, so nothing of the previous user remains.

## Mystery Lab ownership

| Draft | Who can open it | How |
|---|---|---|
| Created while signed in | only its owner | the session cookie (writes also need the CSRF token); no edit key exists |
| Created anonymously, or before Phase 6 | whoever holds its edit key | `X-Lab-Token` header, unchanged from Phase 5 |
| Claimed | only the account that claimed it | the session; **the old edit key no longer opens it** |

- **Same 404 for every refusal.** An unknown id, someone else's draft, and a wrong key all return the same `404 draft_not_found`, for reading, saving, validating, previewing, publishing, and deleting.
- **Private data stays with the owner.** Validation reports, which include the solution of a UNIQUE puzzle, are therefore only ever returned to the owner or key holder.
- **Claiming** (`POST /api/lab/drafts/{id}/claim`, signed in, with the draft's key in `X-Lab-Token`). The app's Lab page lists keyed drafts this browser still holds, with a **Claim to my account** button. The claim:
  1. locks the draft row;
  2. checks the key against the stored hash;
  3. refuses the claim if the draft already has an owner;
  4. sets the owner and **erases the key hash**, in one transaction.

  So a key cannot be used to take over a claimed draft, and two simultaneous claims have exactly one winner (both tested).
- **The migration changes no drafts.** Migration 0005 adds the owner column as nullable. Existing Phase 5 drafts keep working with their keys exactly as before, and nothing is transferred, published, or deleted.
- **Production:** the Lab is still **off in production** unless `LAB_ENABLED=true`, whether or not someone is signed in. Accounts do not change this rule.

## Account settings

`/account/settings`:

- **Profile:** shows the email address and member-since date, and changes the display name. The email address, account id, and status cannot be changed through the API (extra fields are refused).
- **Password change:** needs the current password, and the new one must pass the same rules as at registration.
  - **Every** session of the account is revoked, and this browser gets a new session with a new CSRF token. Other devices are signed out.
  - Wrong current passwords are rate-limited.
- **Sign out other devices:** revokes every session except this one.
- **Delete account:** needs the password and the typed phrase `delete my account`.
  - **Deleted (ON DELETE CASCADE):** the user row, every session, all saved Arena and case progress, and all Lab drafts the account owns.
  - **Kept:** published puzzles and their immutable versions, which are shared content and never referenced the account. Anonymous answer-check records are also kept; they never held a user id.
  - The email address can be registered again afterwards.
- **Password recovery is not available.** No email service is configured, so there is no "forgot password" email. The app says so on the sign-in page rather than pretending. No recovery tokens exist or are logged.

## Configuration

New settings (all optional; see `backend/.env.example`):

| Variable | Default | Notes |
|---|---|---|
| `SESSION_TTL_HOURS` | `336` | Absolute session lifetime (1–2160). |
| `SESSION_COOKIE_SECURE` | on in production, off otherwise | Setting it to `false` in production is refused at startup. |
| `SESSION_COOKIE_SAMESITE` | `lax` | `lax`, `strict`, or `none`. `none` requires a Secure cookie (HTTPS). |
| `SESSION_COOKIE_NAME` | `mystery_session` | |
| `AUTH_WINDOW_MINUTES` | `15` | Rate-limit window for sign-in and password checks. |
| `AUTH_MAX_FAILURES_PER_ACCOUNT` | `5` | |
| `AUTH_MAX_FAILURES_PER_CLIENT` | `30` | |
| `AUTH_MAX_REGISTRATIONS_PER_CLIENT` | `10` | Per hour. |
| `AUTH_MAX_REGISTRATIONS_TOTAL` | `100` | Per hour, all clients together. |
| `CORS_ORIGINS` | `http://localhost:5173` | Exact origins only; `*` is refused. Also used by the origin check. |

There is no session-signing secret to configure: session ids are random and looked up by hash, and CSRF tokens are derived from the session id itself.

## Local HTTP versus production HTTPS

**Local development** (`APP_ENV=development`):
- **Same origin through Vite.** The browser talks to `http://localhost:5173`, and Vite proxies `/api` to FastAPI. Cookies are therefore same-origin; no CORS is involved.
- **Cookie not Secure.** The session cookie is not `Secure`, because the local server is plain HTTP. `SameSite=Lax` and `HttpOnly` still apply.

**Production** (`APP_ENV=production`):
- **HTTPS is required.** The cookie is always `Secure`, so sessions do not work over plain HTTP.
- **Recommended: same site.** Serve the frontend and the API from the same site, for example the app at `https://example.org` and the API at `https://example.org/api` behind one reverse proxy. Keep `SameSite=Lax` and put the site's origin in `CORS_ORIGINS`.
- **API on another site.** If the API must be on a different site (a different registrable domain), the cookie needs `SESSION_COOKIE_SAMESITE=none`, which is allowed only together with Secure. Then:
  - set `VITE_API_BASE_URL` to the API origin;
  - list the frontend origin in `CORS_ORIGINS`;
  - expect browsers that block third-party cookies to refuse the session. The same-site setup avoids this.
- **Behind a reverse proxy:**
  - run uvicorn with `--proxy-headers --forwarded-allow-ips=…` so rate limits see real client addresses;
  - make sure the proxy forwards the original `Host`.
- **Things to keep:**
  - Keep `/api/docs` disabled (the default in production).
  - Keep the Lab disabled unless you intend to run it.

## Database tables (migration 0005)

`alembic upgrade head` applies `0005_accounts_and_progress` on top of 0004. It only adds tables and one nullable column. Existing data, including Phase 5 drafts, is untouched.

| Table | Purpose | Key constraints |
|---|---|---|
| `users` | id (UUID), email (unique, stored normalized; a check constraint enforces lower case), Argon2id password hash, display name, status (`active`/`disabled`), timestamps | `uq_users_email`, `ck_users_email_normalized`, `ck_users_status` |
| `user_sessions` | user, SHA-256 of the session id, created / expires / revoked times | FK to users ON DELETE CASCADE; unique `token_hash`; indexes on user and expiry |
| `auth_rate_limits` | hashed bucket, window start, count | primary key on bucket |
| `arena_progress` | user, puzzle, exact puzzle version, revision, state, server-written status/counters/history | unique (user, puzzle version); FKs ON DELETE CASCADE |
| `case_progress` | user, case, exact case version, … (same shape) | unique (user, case version) |
| `lab_drafts` (changed) | new nullable `owner_id` (FK users, ON DELETE CASCADE) and `claimed_at`; `token_hash` becomes nullable | check: `owner_id IS NOT NULL OR token_hash IS NOT NULL` (every draft stays reachable) |

**Downgrading 0005** removes the new tables and the owner columns. Account-owned drafts are deleted, because without accounts no key could ever open them again. Keyed drafts are kept. As always, avoid downgrades on data you care about.

## API reference

All paths are under `/api`. State-changing requests made while signed in need `X-CSRF-Token`.

| Method and path | Auth | Purpose |
|---|---|---|
| `GET /auth/session` | any | `{authenticated, user, csrf_token, expires_at}`; always 200 |
| `GET /auth/me` | signed in | the current user (401 otherwise) |
| `POST /auth/register` | any | create an account and sign in (201) |
| `POST /auth/login` | any | sign in |
| `POST /auth/logout` | any | revoke this session and clear the cookie (204) |
| `GET /account` / `PATCH /account` | signed in | profile / change display name |
| `POST /account/password` | signed in | change password (returns the new session state) |
| `POST /account/sessions/revoke-others` | signed in | sign out every other session |
| `POST /account/delete` | signed in | delete the account (`{password, confirm: "delete my account"}`) |
| `GET /me/progress` | signed in | dashboard |
| `GET /me/arena/{slug}/progress?version=N` | signed in | Arena progress for version N (revision 0 when nothing is saved) |
| `PUT /me/arena/{slug}/progress` | signed in | save `{version, revision, state}` |
| `POST /me/arena/{slug}/progress/restart` | signed in | restart `{version, revision}` |
| `GET` / `PUT /me/cases/{slug}/progress`, `POST …/restart` | signed in | the same for cases |
| `GET /lab/drafts` | signed in | your Lab drafts |
| `POST /lab/drafts/{id}/claim` | signed in + `X-Lab-Token` | claim a keyed draft |

Unchanged public endpoints (`/arena/…`, `/cases/…`) keep their exact response formats. They gained only the optional, CSRF-protected recording of results for signed-in players.

## Tests

From `backend/` (needs the disposable test database):

```powershell
.\.venv\Scripts\python -m pytest tests/accounts      # auth, sessions, CSRF, limits, deletion, progress, Lab ownership
.\.venv\Scripts\python -m pytest tests/db            # includes the 0005 upgrade/downgrade test with Phase 5 data
```

**What they cover:**

- **Accounts:** registration rules and malformed input, duplicate emails, Argon2id hashing.
- **Sessions:** identical failures for wrong password and unknown account, session creation and cookie attributes, rotation, expiry, revocation, malformed cookies, disabled accounts.
- **Request protection:** CSRF on every kind of endpoint, the origin check, CORS.
- **Rate limits:** shared across two app instances standing in for two workers.
- **Account settings:** password changes that sign out other devices, sign-out of other devices, account deletion.
- **Saved progress:** cross-device resume, stale and concurrent saves, validation, server-recorded completion, version association, the dashboard.
- **Privacy:** no other user's data, no solution leaks.
- **Lab ownership:** owned drafts, legacy keys, claiming (including simultaneous claims), production gating.

**Frontend** (`npm test` in `frontend/`): tests for:

- sign-in, registration, start-up session check, session expiry, sign-out, and a shared browser;
- the dashboard and settings;
- Arena and case progress (saving, failure, conflict, import, restart);
- Lab ownership and claiming.

## Limitations

- **Production readiness:** the tests check the rules described here. They are not a security audit, and nothing has been deployed or penetration-tested.
- **No email at all:**
  - **Registration can reveal an account:** registering an existing address returns 409.
  - **No password reset by email.** A user who forgets their password cannot recover the account.
  - **No email verification.** Anyone can register with an address they do not own.
  - **The address cannot be changed.**
- **No multi-factor authentication** and no list of active sessions (only "sign out other devices").
- **Lifetimes and limits:**
  - **Fixed session lifetime:** sessions last a fixed time from sign-in; there is no idle timeout or sliding renewal.
  - **Rough rate limits:** they use fixed windows. They stop brute force and spraying but are not a full abuse-prevention system, and behind a proxy they depend on the proxy being configured correctly.
- **Progress sync:**
  - **Last save wins only after a choice:** progress synchronisation is optimistic, not real-time. Two devices open at once will see a conflict and must choose; edits are not merged.
  - **Notebook facts are not checked against the solution:** "facts" in a case notebook are the player's record of accepted hints. Their ids are validated, but whether they are true is deliberately not checked, since checking would reveal the solution.
- **Anonymous progress** stays in one browser and is never uploaded unless the player imports it.
