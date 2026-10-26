# Security review (Phase 7)

This is an **engineering review with tests**, not a formal security audit or a
penetration test. It records what was examined, which defects were found and
fixed (each with a regression test), and what remains unverified.

## Findings and fixes

| # | Area | Finding | Severity | Fix | Regression test |
|---|---|---|---|---|---|
| 1 | Rate limiting | The limit was **checked before** and **counted after** the ~40 ms password check. Simultaneous requests all passed the check. Reproduced: 8 of 8 parallel wrong "current password" attempts were checked against a limit of 3, and a burst of sign-ins also exceeded its limit. | High (brute-force speed-up) | A slot is reserved with one atomic `INSERT … ON CONFLICT … RETURNING` and committed **before** the password check. A success gives the slot back (client bucket) or resets it (account bucket). | `tests/accounts/test_limits_and_deletion.py::test_parallel_wrong_passwords_cannot_exceed_the_account_limit`, `…::test_parallel_wrong_current_passwords_are_limited_too` (both failed before the fix) |
| 2 | Production config | In production, `CORS_ORIGINS` silently fell back to the development value `http://localhost:5173`. That origin was also trusted by the cross-site write check. | Medium | Production now refuses to start unless `CORS_ORIGINS` is set explicitly and lists only `https://` origins. | `tests/test_config.py::test_production_requires_explicit_https_origins` |
| 3 | Resource use | Each Argon2id check needs ~19 MiB. With 40 worker threads, a burst of sign-ins from many addresses (which per-client limits do not stop) could need ~760 MiB and exhaust a small instance. | Medium (denial of service) | At most 4 password hashes run at once; the rest wait. | `tests/test_config.py::test_password_hashing_is_capped_in_parallel` |
| 4 | Static files | Found by the end-to-end tests. When FastAPI served the built frontend on Windows, `.js` came back as `text/plain` (from the Windows registry). Together with the new `nosniff` header, the browser refused to run the app. | Deployment defect | Content types for web assets are set explicitly and no longer depend on the OS. | `tests/api/test_deployment.py::test_serves_the_built_frontend_on_one_origin` |
| 5 | Browser hardening | API and page responses had no Content-Security-Policy, framing protection, or HSTS. | Low (defence in depth) | Every response now carries a strict CSP (`default-src 'self'`, no inline scripts or styles, `frame-ancestors 'none'`), `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: same-origin`, and COOP. Production also sends HSTS. | `tests/api/test_deployment.py`, `e2e/layout.spec.ts` |
| 6 | Dev tooling | The Playwright version first added in this phase (1.49.1) downloads browsers without verifying TLS certificates (GHSA-7mvr-c777-76hp). | High for CI supply chain, not runtime | Upgraded `@playwright/test` before committing. | `npm audit` |
| 7 | Lab publishing (public Lab) | Any visitor, even anonymous, could open any published Arena puzzle (including built-in ones and other people's) with "Edit a published puzzle" and publish a **new live version** of it: the slug check accepted the draft's `base_puzzle_id`. | Critical if the Lab is public | In production (`Settings.lab_public`) publishing needs an account, and a puzzle can be copied or given a new version only by the account whose draft published it. Anything else gets a "did not publish" blocker. | `tests/accounts/test_lab_public.py::test_nobody_can_publish_over_a_built_in_puzzle`, `…::test_only_the_publishing_account_can_copy_or_update_its_puzzle`, `…::test_anonymous_visitors_cannot_publish_but_can_claim_then_publish` |
| 8 | Solution leakage (public Lab) | "Edit a published puzzle" copied the **formal constraints**, which the public Arena API never returns, into a draft, and validating that draft returned the full **solution**. The Lab was a solution oracle for every Arena puzzle. | High if the Lab is public | In production, copying is limited to your own puzzles (others get 404, as if unknown). `GET /api/lab/editable-puzzles` lists only those. | Same tests as #7 |
| 9 | Resource use (Lab) | Validation (up to 5 s), publishing, and generation (up to 25 s) ran the solver with no limit on concurrency or frequency, and drafts had no per-account cap. | Medium (denial of service, storage and Arena spam) | At most 2 solver runs at once per process (others get 503 at once). In production: hourly quotas per account, and per client address plus a shared total for anonymous visitors (drafts, validations, generations); 10 publications per account per day (refused ones do not count); 100 drafts per account. Counters are atomic, as in #1. | `tests/accounts/test_lab_public.py` (quota, parallel-burst, draft-cap, and busy-solver tests) |

## Reviewed, no defect found

| Area | What was checked |
|---|---|
| Password storage | Argon2id (19 MiB, t=2, p=1), salted, upgraded on sign-in if parameters change. Unknown accounts cost the same work as wrong passwords. Plaintext is never stored or logged (log-capture test). |
| Sessions | 256-bit random ids; only SHA-256 hashes are stored. Absolute expiry, revocation on sign-out, rotation on sign-in, registration, and password change. Malformed, expired, and revoked cookies are treated as anonymous. Disabled accounts lose access at once. |
| Cookies | `HttpOnly`, `SameSite=Lax`, `Path=/api`, and `Secure` in production (refusal to start otherwise). Verified in a real browser by the e2e suite: in production mode the cookie is Secure and invisible to page scripts. |
| CSRF | An HMAC-derived per-session token is required on signed-in writes. Writes with a foreign `Origin` header are refused before routing. Public game endpoints without the token act anonymously and never write to the account. |
| CORS | Exact origins only, credentials allowed only for them, and `*` refused in every environment. |
| Authorization | Every progress query filters by the session's user id; no endpoint accepts an owner or record id. Lab drafts check the owner or the key on read, save, validate, preview, publish, and delete, and failures are indistinguishable from "not found". Covered by API tests and by e2e journey 5 (a second account gets 404 on every draft operation). |
| Draft claiming | Row lock, key check against the stored hash, key erased, already-owned drafts refused. Simultaneous claims have one winner, and a copied key cannot take a claimed draft (API tests and e2e journey 6). |
| Input validation | Pydantic models with `extra="forbid"`, size caps, a 64 KiB body limit, and id patterns. Progress state is checked against the exact version without consulting the solution. |
| SQL | All queries use SQLAlchemy expressions with bound parameters. The only raw SQL is two constant statements in the health check. |
| Code execution | No `eval`, `exec`, `pickle`, `subprocess`, or YAML loading in `backend/app` or `backend/solver`. Puzzle definitions are data validated against the solver's models, never code. |
| Solution leakage | Public Arena and case responses and their OpenAPI schemas contain no solution, validation report, or account data (existing contract tests, plus e2e checks of the published Lab puzzle and of the case API after solving). A case's culprit and epilogue are returned only after the player's own server-verified correct accusation. |
| Solver limits | Lab validation is capped at 200k nodes / 5 s, generation at 400 solver calls / 25 s, and hints at 500k nodes / 20 s, cached per published version. Publishing requires an exhaustive UNIQUE result and independent verification (existing tests, and e2e journey 4: a MULTIPLE draft is refused by the server). |
| Account deletion | One statement; `ON DELETE CASCADE` removes sessions, progress, and owned drafts. Published puzzles and anonymous attempt records are kept (API test and e2e journey 4/8). |
| Secrets | No secret in the repository. `.env` is ignored by Git and by Docker. No signing key exists to leak. Logs carry no passwords, session ids, or CSRF tokens. |
| Dependencies | `npm audit --omit=dev`: 0 vulnerabilities. `pip-audit -r backend/requirements.lock.txt`: no known vulnerabilities (run on 2026-10-23). |

## Remaining risks and unverified areas

- **Client addresses behind a proxy.** With `FORWARDED_ALLOW_IPS="*"` (needed on hosts that do not document their proxy addresses), a client can forge `X-Forwarded-For` and dodge the **per-client** limits. Per-account limits and the hash cap still apply. See [deployment.md](deployment.md#proxy-caveat).
- **Account lockout as nuisance.** Anyone can lock an account's sign-in for 15 minutes by failing 5 times with its email address. This is inherent to per-account limits; there is no CAPTCHA.
- **Account enumeration at registration.** A duplicate email returns 409. Hiding it needs email verification, which needs an email service (none is configured).
- **Not implemented:** two-factor authentication, password reset, email verification, a session list, admin tooling, or audit logs.
- **The Lab, if enabled publicly** (`LAB_ENABLED=true`):
  - **No moderation.** Published titles and clue text are shown in the Arena as written. There is no review queue, report button, or unpublish action; an operator can only unpublish with SQL. Quotas slow spam but do not stop offensive content.
  - **Many accounts multiply the quotas.** Registration is limited per client address, which can be spoofed behind a proxy (above). The solver-slot cap still bounds CPU use whatever the number of accounts.
  - **Signed-in only.** Every Lab endpoint needs a session in production, and edit keys can only claim a legacy draft into an account (`tests/accounts/test_lab_public.py::test_anonymous_visitors_get_401_from_every_lab_endpoint`, `…::test_edit_keys_only_let_an_account_claim_a_legacy_draft`). The remaining exposure is what any account can do within its quotas.
  - **Slug squatting.** A user can take any free slug, including one a future built-in puzzle might want.
  - **Ownership lives in drafts.** Deleting the draft that published a puzzle (or the account) means nobody can update that puzzle through the Lab again; it stays published.
- **Not verified here:** a real HTTPS deployment, TLS settings, the container build (Docker is not installed on the development machine), GitHub Actions results (the repository is private and there is no API access from this machine), and behaviour under real traffic or load.
- **No penetration test or formal audit** has been performed.
