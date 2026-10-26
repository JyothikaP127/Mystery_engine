# Deployment (Phase 7)

**Status:** EnigmaVerse (formerly Mystery Engine) runs on Render, deployed by
the project owner from this configuration; the service keeps its original
name, `mystery-engine`. This page was first written before anything was live,
so [What is needed to go live](#what-is-needed-to-go-live) still lists the
pieces that had to be supplied (hosting account, production database, and
public origin).

## Production shape

One service serves both the API and the built frontend from **one origin**:

```
Browser ──HTTPS──► reverse proxy (host) ──► uvicorn: FastAPI
                                               /api/*   → API
                                               /*       → frontend/dist (index.html for client routes)
                                               │
                                               ▼
                                            PostgreSQL (hosted, e.g. Neon)
```

**Why one origin:**
- **The cookie stays same-site.** The session cookie can stay `SameSite=Lax` and `Secure`.
- **Few cross-origin requests.** In this setup the browser makes no cross-origin requests at all, so CORS is not exercised.
- **Avoids a common hosting pitfall.** Hosts that put the frontend and the API on two subdomains of a shared domain (for example `*.onrender.com`, which is on the Public Suffix List) make them *different sites*. That would require `SameSite=None` cookies, which many browsers block as third-party cookies.

How it is built:
- **`Dockerfile`** (repository root) builds the frontend with Node 24, then a Python 3.12 runtime image that runs as a non-root user.
- **`FRONTEND_DIST=/app/frontend-dist`** turns on frontend serving (`app/core/spa.py`):
  - hashed assets are cached for a year;
  - `index.html` is never cached;
  - unknown `/api/*` paths stay JSON 404s;
  - path traversal out of the build directory is refused (tested).
- **Start command** `python scripts/start.py`:
  1. Load and **validate settings**. Unsafe production settings stop the start (see below).
  2. `alembic upgrade head`: forward only, never downgrades.
  3. Seed the built-in puzzles and cases. This is idempotent, and content is published only if the solver proves it UNIQUE.
  4. Start uvicorn, trusting `X-Forwarded-*` only from `FORWARDED_ALLOW_IPS`, with no `Server` header.
- **Health check:** `GET /api/health` returns 200 when the database is reachable (check `database.migration_revision` for the schema version; it is `null` before migrations), and 503 when it is not. It also reports `features.lab`, which the frontend uses to hide the Lab when it is off.

## Environment variables

Set these on the host. **Never** commit values; `.env` files are excluded from Git and from the image.

| Variable | Required | Production value / notes |
|---|---|---|
| `DATABASE_URL` | **yes** (secret) | `postgresql://USER:PASSWORD@HOST/DB?sslmode=require`. `postgres://` is accepted. |
| `CORS_ORIGINS` | **yes** | The site's own origin, e.g. `https://mystery-engine.example`. Production refuses to start without it, with any `http://` origin, or with `*`. The same list is used to refuse writes from other sites. |
| `APP_ENV` | set by the image | `production`. Disables `/api/docs`, forces `Secure` cookies, sends HSTS, and keeps the Lab off unless `LAB_ENABLED=true`. |
| `FRONTEND_DIST` | set by the image | `/app/frontend-dist`. |
| `PORT` | host-provided | Default 8000. |
| `FORWARDED_ALLOW_IPS` | recommended | Addresses of the reverse proxy whose `X-Forwarded-For`/`-Proto` are trusted. Default `127.0.0.1`. See [Proxy caveat](#proxy-caveat). |
| `LAB_ENABLED` | optional | Leave unset or `false` (the Lab is then off and hidden). Set `true` to open the Mystery Lab to **signed-in accounts**: in production it runs under the [signed-in rules](mystery-lab.md#public-lab-in-production) (session required for every Lab call, only your own puzzles, quotas). `GET /api/health` reports it as `features.lab` and `features.lab_requires_account`; the frontend follows those at run time, so no rebuild is needed. There is still no moderation (see [`security.md`](security.md#remaining-risks-and-unverified-areas)). |
| `WEB_CONCURRENCY` | optional | uvicorn worker processes (default 1). Rate limits and sessions are in PostgreSQL, so several workers are safe. |
| `SESSION_TTL_HOURS`, `SESSION_COOKIE_SAMESITE` | optional | Defaults 336 and `lax`. `SESSION_COOKIE_SECURE=false` is refused in production. |
| `AUTH_*` | optional | Rate limits; see [`accounts.md`](accounts.md#configuration). `AUTH_MAX_REGISTRATIONS_TOTAL` (default 100 per hour, all clients together) is the cap that client-address spoofing cannot get around. |
| `LOG_LEVEL` | optional | `INFO` by default. |
| `VITE_API_BASE_URL` | build time | Leave **empty** for the one-origin setup (the image does). |

**Never in production:**
- **Debug options:** uvicorn `--reload`, `APP_ENV=development`, `LAB_ENABLED=true` without intent, and `SESSION_COOKIE_SECURE=false` (refused anyway).
- **Development origins:** `CORS_ORIGINS=http://localhost:5173` (refused anyway).

No other secret exists. Session ids are random and stored hashed, and CSRF tokens derive from them, so there is no signing key to configure.

## Deploying with the Render Blueprint (one option)

`render.yaml` describes one free-plan Docker web service. It defines **no database** and **no secret values**. Steps for whoever owns the hosting accounts:

1. **Create a PostgreSQL database** (Neon's free tier works) and copy its connection string.
2. **Create the service:** in Render, choose **New → Blueprint**, select this repository, and apply.
3. **Enter the settings:**
   - `DATABASE_URL`: the connection string.
   - `CORS_ORIGINS`: the service URL, e.g. `https://mystery-engine.onrender.com`.
4. **Deploy and check:**
   - Deploy, and wait for the health check `/api/health` to pass.
   - Open the URL, register an account, play a puzzle, and confirm **Saved to your account**.
   - Check that `https://…/api/docs` returns 404.

Any host that runs a container works the same way: Fly.io, Railway, a VM with Docker. It needs:
- the variables above;
- HTTPS termination in front of the container;
- a forwarded `X-Forwarded-Proto` header.

### Proxy caveat

uvicorn uses `X-Forwarded-For` for the client address only from addresses in `FORWARDED_ALLOW_IPS`. Rate limits per client address depend on this.

- **Unknown proxy addresses** (as on many platforms, including Render): `FORWARDED_ALLOW_IPS="*"` is the practical setting, but then a client can put a fake address in the header and dodge the **per-client** limits.
- **What still holds:**
  - **Per-account limits** do not depend on the address: 5 failed sign-ins per 15 minutes per email.
  - **Password checks are capped** at 4 at a time, so bursts cannot exhaust memory.
- **Better:** where the host documents its proxy address range, set it instead of `*`.
- **How uvicorn picks the address** (0.54): with `*` it uses the **leftmost** `X-Forwarded-For` entry, which a client can write itself. With a list of trusted proxies it walks the header from the right and uses the first address that is not a trusted proxy, which is the one a trusted proxy appended.
- **Recommendation for Render (not applied; it is a service setting):** first observe the `X-Forwarded-For` and peer addresses Render actually delivers, for example with a temporary log line on a test deploy. Then, if Render's proxies connect from private addresses, set `FORWARDED_ALLOW_IPS` to those ranges (for example `10.0.0.0/8,172.16.0.0/12,192.168.0.0/16`) instead of `*`. Until then, the site-wide caps (`AUTH_MAX_REGISTRATIONS_TOTAL`, the Lab's all-accounts quotas) are what limit abuse from forged addresses.

### Schema migrations on deploy

`scripts/start.py` runs `alembic upgrade head` on every start, so **deploying a commit that adds a migration applies it to the production database**. Migration `0006` (puzzle ownership and unpublishing) is additive: four nullable columns, an extra allowed status, an index, and an owner backfill from Lab drafts. No row is deleted, and existing puzzles stay exactly as they are. Before deploying it:

1. Take a database backup (or confirm the provider's point-in-time recovery).
2. Deploy. The log shows the upgrade from `0005` to `0006`, then the seed (all outcomes `unchanged` or `created`).
3. Check `/api/health`: `database.migration_revision` should be `0006`.

**Rolling back the code** to a commit before `0006` is safe for the schema (the older code ignores the new columns), with one caveat: the older seed republishes any built-in puzzle that is not `published`. If an operator has unpublished one, set `SKIP_SEED=1` for the older code. See [mystery-lab.md, section 11](mystery-lab.md#11-unpublishing-moderation-and-recovery) for moderation and recovery.

## What is needed to go live

**Done and verified locally:** the production configuration and start path. The whole application runs in production mode, with the built frontend on one origin, `Secure` cookies, HSTS, CSP, the Lab enabled deliberately for the test, and the real start path. The end-to-end suite does this against a disposable database (`npm run e2e`).

**Not done:**

1. **A hosting account.** None was available, and creating one or incurring costs needs the owner's approval. No host CLI is logged in. (The Vercel CLI is installed, but no project is linked, and Vercel alone does not run this kind of long-lived Python + PostgreSQL server.)
2. **A production PostgreSQL database** and its `DATABASE_URL`.
3. **The final public origin** (for `CORS_ORIGINS`), plus optionally a custom domain.
4. **A Docker build.** Docker is not installed on the development machine, so `docker build` has not been run locally. CI does not build the image either. The image's steps are the same commands the e2e suite runs (`npm run build`, `pip install -r requirements.lock.txt`, `python scripts/start.py`), but the first real build should be watched.

## Running the production configuration locally

From `frontend/` (needs the disposable test database, as for the backend tests):

```powershell
npm run e2e          # builds the frontend, starts the app in production mode on http://127.0.0.1:8123, runs the journeys
```

Do not run it at the same time as the backend `pytest` suite: both use the `*_test` database, and the e2e server empties it first.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Start fails with `Set CORS_ORIGINS explicitly in production` | Set `CORS_ORIGINS` to the site's `https://` origin. |
| Start fails with `CORS_ORIGINS must list only https:// origins` | An `http://` origin is listed. Production must be HTTPS. |
| Start fails with `FRONTEND_DIST has no index.html` | The frontend was not built into the image (build stage failed). |
| Health check 503, `database_unavailable` | `DATABASE_URL` is wrong, or the database blocks the host. Hosted databases usually need `?sslmode=require`. |
| Sign-in "works" but you are immediately signed out | The site is served over plain HTTP. `Secure` cookies are only stored over HTTPS. |
| `403 origin_not_allowed` on every form | `CORS_ORIGINS` does not match the address in the browser bar (scheme, host, and port must match exactly). |
| Everyone shares one rate-limit bucket | `FORWARDED_ALLOW_IPS` does not include the proxy, so all requests appear to come from it. |
