# Mystery Lab

The Mystery Lab is the authoring workspace. Authors build a logic puzzle from categories, items, and clues, check it with the real solver on the server, preview it as players will see it, and publish it to the Arena only when the solver proves it has exactly one solution. It reuses the Phase 2 solver and the Phase 3 publishing pipeline. There is no second solver, and client-side checks are never trusted.

## 1. Access model

Since Phase 6 there are two kinds of drafts (details in [`accounts.md`](accounts.md#mystery-lab-ownership)):

- **Account drafts.** A draft created while signed in (blank, generated, or copied from a published puzzle) belongs to that account (`owner_id`).
  - Only the owner can open, save, validate, preview, publish, or delete it, through their session; state-changing requests also need the CSRF token.
  - There is no edit key.
  - Any other account, or an anonymous visitor, gets the same 404 as for a draft that does not exist, whatever id or key they send.
  - `GET /api/lab/drafts` lists the account's drafts.
- **Keyed drafts** (anonymous, and every draft from Phase 5) work exactly as before:
- **Edit keys.** Each keyed draft has a random **edit key**.
  - The key is returned once, when the draft is created, and kept in that browser's `localStorage` (`mystery-engine:lab:drafts`).
  - The server stores only its SHA-256 hash.
  - Every draft request must send it as the `X-Lab-Token` header.
  - A wrong or missing key looks exactly like a missing draft (404).
- **Your drafts list.** Signed out, the Lab landing page lists the drafts whose keys this browser holds. Clearing site data forgets the keys; the drafts stay on the server, but this browser can't reopen them.
- **Claiming.** A signed-in author can move a keyed draft into their account with `POST /api/lab/drafts/{id}/claim` and its key. The landing page offers **Claim to my account** for keys this browser holds.
  - The claim is atomic.
  - It erases the key hash, so the key never opens the draft again.
  - A draft that already has an owner cannot be claimed.
- **Publishing.** In development and test, anonymous visitors can still create keyed drafts and publish puzzles, and any Arena puzzle can be opened and republished (trusted, local use). Production uses the [signed-in rules](#public-lab-in-production) instead.
  - It's controlled by `LAB_ENABLED`. When unset, the Lab is on in development and test and **off in production**; set `LAB_ENABLED=true` or `false` to decide explicitly.
  - When off, every `/api/lab` route returns 404.
  - `GET /api/health` reports `features.lab` and `features.lab_requires_account`. The frontend reads them once on start:
    - when `lab` is not `true` (off, missing, or the check failed), the Lab is hidden from the navigation, home page, and account page, and `/lab` and `/lab/:id` show "The Mystery Lab isn't available on this site";
    - when it is on and `lab_requires_account` is anything but `false`, signed-out visitors see "Sign in to use the Mystery Lab" with sign-in and registration links.

    Either way, no Lab request is sent until the visitor may use it. The server enforces the same rules on every request.

### Public Lab in production

When `APP_ENV=production` and `LAB_ENABLED=true` (`Settings.lab_public`), the Lab is for **signed-in authors only**:

- **Every Lab endpoint needs a valid session** (401 `not_authenticated` otherwise): listing, creating, generating, opening, saving, deleting, validating, previewing, publishing, the editable-puzzle list, key lookup, and claiming. There is no anonymous way to create or publish anything.
- **Edit keys only claim.** A keyed draft left over from Phase 5 (or made on a development server) can be claimed into the signed-in account with its key (`POST /drafts/{id}/claim`, plus the CSRF token). Until then its key opens nothing, not even for a signed-in user, and once claimed the key stops working entirely. The Lab page lists such keys for claiming only.
- **Ownership** is unchanged: every draft operation checks that the session's account owns the draft, and anything else looks like an unknown draft (404).
- **Only your own puzzles** can be opened with "Edit a published puzzle", given a new version, or [unpublished](#11-unpublishing-moderation-and-recovery). A puzzle belongs to the account whose draft first published it (`puzzles.owner_id`, migration `0006`); deleting that draft does not change this. Copying anyone else's puzzle returns 404, as for an unknown slug; it would reveal the formal constraints and, through validation, the solution. Reusing someone else's slug is a publish blocker. `GET /api/lab/editable-puzzles` lists the puzzles you may open.
- **Quotas** per account and for all accounts together (`app/services/lab_limits.py`). The site-wide column bounds what many accounts can add up to on a small server, at the price that one abuser can use it up for everyone (the rest of the site is unaffected). Exceeding either returns 429 `lab_limit_reached` with `Retry-After`:

  | Action | Per account | All accounts | Window |
  |---|---|---|---|
  | New drafts (blank, copied, generated) | 60 | 600 | 1 hour |
  | Validations and publish attempts | 120 | 600 | 1 hour |
  | Generations | 10 | 60 | 1 hour |
  | Successful publications | 10 | 100 | 1 day |

- **At most 100 drafts per account** (422 `draft_limit_reached`, also on claim). Deleting drafts frees space.
- **In every environment**, at most 2 solver runs (validate, publish, generate) at once per process; another request gets 503 `lab_busy` with `Retry-After: 5` instead of waiting.

## 2. Data model

A draft (`lab_drafts`, migration **`0004`**) holds editable work separate from the immutable `puzzle_versions`:

| Column | Meaning |
|---|---|
| `id` | Random UUID |
| `token_hash` | SHA-256 of the edit key (null for account drafts and claimed drafts) |
| `owner_id`, `claimed_at` | The owning account, and when a keyed draft was claimed (migration `0005`) |
| `revision` | Increments on every save; edits must name the revision they started from |
| `content` | Validated draft content (below) |
| `validation` | Author-only summary of the latest check (status, revision, eligibility) |
| `origin` | `blank`, `generated`, or `published` (opened from a published puzzle) |
| `base_puzzle_id` | The published puzzle this draft edits, if any |
| `published_puzzle_id`, `published_version` | Where this draft was last published |

Draft content (`app/schemas/lab.py`, `LabDraftContent`):

```jsonc
{
  "title": "The Garden Party", "slug": "garden-party", "summary": "…", "instructions": "…",
  "difficulty": "easy", "puzzle_type": "grid", "anchor": "person",       // anchor optional (first category)
  "categories": [{"id": "person", "name": "Person", "ordered": false, "entities": [{"id": "alice", "name": "Alice"}, …]}, …],
  "clues": [
    {"id": "clue-1", "text": "Alice is allergic to cats.",                // shown to players
     "constraints": [{"id": "k1", "type": "different", "a": "alice", "b": "cat"}]}   // checked by the solver
  ]
}
```

- **Exact solver models.** Categories and constraints use the solver's own models (`solver.model.Category` and the `Constraint` union), so the Lab can only express constraint types the solver implements.
- **Clues and constraints.** A clue can stand for 1–4 constraints. On publish, each clue becomes one Arena clue whose `constraint_ids` list those constraints.
- **Ids are stable.** The editor creates ids from names once, and renaming never changes them.

**Saving vs. validating.** Saving checks the *structure*:
- types, field formats, unknown fields, and unsupported constraint types (422 `validation_error`, with field paths);
- size limits.

*Logical* problems don't block saving, so authors can save work in progress. These include dangling references (e.g. after removing an item), unequal category sizes, contradictions, and multiple solutions. Validation reports them, and they block publishing.

### Supported constraints

| Type | Fields | Meaning |
|---|---|---|
| `same` / `different` | `a`, `b` | the two items share / don't share a row |
| `fixed` / `excluded` | `entity`, `row` | an item is / isn't in a given row |
| `all_different` | `entities` (2+) | all in different rows |
| `before` / `after` / `adjacent` | `a`, `b`, `by` (ordered category) | position comparison |
| `offset` | `a`, `b`, `by`, `offset` | pos(b) − pos(a) = offset |
| `claim` | `claim` | a structured statement built from the forms above plus `not`, `and`, `or`, `iff` (nested up to 4 levels in the editor) |
| `truth_count` | `statements` (speaker, text, claim), `min_true`, `max_true` | how many statements are true |

Exact semantics are in [`backend/solver/README.md`](../backend/solver/README.md).

The editor uses dropdowns, checkboxes, and number fields populated from the draft's own categories and items. Authors never type expressions or code. The solver never reads clue text, so **the author is responsible for wording that says exactly what the constraints say**.

### Lab limits

| Limit | Value |
|---|---|
| Categories | 2–5 |
| Items per category | ≤ 8 |
| Clues | ≤ 60 |
| Constraints per clue | ≤ 4 |
| Claim depth in the editor | ≤ 4 |
| Request body | ≤ 64 KiB |

## 3. Draft lifecycle and versioning

```
create / generate / open published ──► draft (revision 1)
      edit + save (revision must match: else 409 stale_revision) ──► revision n+1
      validate (server solver) ──► report for revision n   (any later edit needs revalidation)
      publish (server re-validates everything) ──► new immutable puzzle version
```

- **Published versions are never modified.** Publishing a draft again, including a draft opened from a published puzzle, creates a **new version** through the existing `upsert_and_publish`. Earlier versions and the attempts recorded against them are untouched; tests compare the old rows before and after.
- **Opening a published puzzle.** "Edit a published puzzle" copies an **Arena** puzzle's current version into a new draft. Case puzzles can't be opened in the Lab.
- **Deleting.** Deleting a draft removes only the draft.

## 4. Validation (`POST /api/lab/drafts/{id}/validate`)

1. Check the definition: references, category sizes, duplicate ids, and parameter rules. Problems are mapped back to `clues[i].constraints[j]…` paths and clue ids. If there are any, the report says **definition invalid** and doesn't run the solver.
2. Solve with **bounded** limits: `max_solutions` 2, `max_nodes` 200 000, `max_time_ms` 5 000.
3. Report:

| Status | Meaning | `proven` |
|---|---|---|
| `UNIQUE` | Exhaustive search found exactly one solution. The report includes it (author-only) and confirms it with the **independent checker** (`solution_verified`). | yes |
| `INCONSISTENT` | Exhaustive search found none. The report includes the contradiction and the clues behind the eliminations that led to it, or says that it took a full search. | yes |
| `MULTIPLE` | Two distinct solutions were found. The report lists the items placed differently between them (`ambiguities`), **not** the solutions. | yes |
| `UNVERIFIED` | A node or time limit stopped the search first. **Nothing is proven**, and uniqueness is never claimed. | no |

The report also includes:
- `exhaustive`, `solutions_found`, `proven_solution_count`, `stop_reason`, `nodes`, `elapsed_ms`, `forced_deductions`, and the `limits` used;
- `publish_blockers`, which list every reason publishing would be refused:
  - definition problems;
  - a non-UNIQUE status;
  - missing clue, statement, summary, or instruction text;
  - the slug already being used by another puzzle or a detective case.

## 5. Publishing (`POST /api/lab/drafts/{id}/publish`)

The request contains only `{"revision": n}`. Client-sent status, eligibility, or solution fields are rejected (422). In one transaction the server:

1. Locks the draft and checks the revision (409 if stale).
2. Re-runs the full validation above, ignoring any earlier client-side or server-side result.
3. Calls the existing `upsert_and_publish`. It validates again, solves with the publishing limits, **refuses anything not proven UNIQUE**, and stores the version plus its private solution.
4. Checks the stored solution with the independent checker.
5. Records the publication on the draft and commits.

If any step fails, the whole transaction is rolled back: no puzzle, version, or partial row survives, and the draft is unchanged. The response is 422 `publish_refused` with `details.blockers`. Published Lab puzzles are ordinary Arena puzzles (`kind = 'arena'`).

## 6. Generation (`POST /api/lab/generate`)

Request: `{"size": 3-5, "categories": 2-4, "ordered": false, "seed": 0…2^31-1 (optional)}`.

1. Build a grid from fixed vocabulary (guests, pets, drinks, hats, and optionally a "Finish" order).
2. **Plant an answer:** a random permutation per category from a seeded RNG.
3. **Candidate clues** that are *true of that answer*: `same` and `different` for every cross-category pair, plus `before`, `adjacent`, and `offset` with an ordered category. They're worded through the rows ("The guest with the Fish came immediately after the guest with the Dog in the finish.").
4. Add candidates until the solver proves the set **UNIQUE**.
5. Try removing each clue once, in random order. **After every removal, the solver checks again.** The removal is kept only when the result is still a proven UNIQUE.
   - A MULTIPLE result means the clue is needed.
   - An UNVERIFIED result (limit hit) also keeps the clue, and the report then sets `minimal: false`.
6. Check the final set once more, and check the planted answer against every clue with the independent checker.

Removing a clue can only add solutions, so a clue proven necessary stays necessary. A single pass with conclusive checks therefore yields a **minimal** clue set, and the report says `minimal: true` only in that case.

**Budgets:** each check is limited to 50 000 nodes and 3 s; a run allows 3 attempts, 400 solver calls, and 25 s overall. If no proven-unique puzzle results, the endpoint returns 422 `generation_failed` with the seed and notes. The same seed always gives the same puzzle.

**A generated puzzle is a draft, not a published puzzle.** Its summary is left empty, so it can't be published until the author has reviewed it, written a summary, validated, and published.

## 7. API summary

All endpoints are under `/api/lab`. Operations on a keyed draft need `X-Lab-Token`; operations on an account draft use the session (writes also need `X-CSRF-Token`).

| Method & path | Purpose |
|---|---|
| `GET /drafts` | Your account's drafts (signed in) |
| `POST /drafts` | Create (`{"content": …}` or `{}` for the template). Returns `{draft, token}`; `token` is null when signed in. Every draft has `access`: `account` or `edit_key`. |
| `POST /drafts/{id}/claim` | Signed in, with `X-Lab-Token`: move a keyed draft into your account |
| `POST /drafts/lookup` | `{"drafts": [{"id", "token"}]}` → summaries (wrong keys are skipped) |
| `GET /drafts/{id}` | Open |
| `PUT /drafts/{id}` | Save `{"revision", "content"}` |
| `DELETE /drafts/{id}` | Discard the draft (published versions unaffected) |
| `POST /drafts/{id}/validate` | Server validation report (author-only) |
| `GET /drafts/{id}/preview` | The **public Arena model** (`PuzzleDetail`) built from the draft. Nothing is published, and there is no solution field. |
| `POST /drafts/{id}/publish` | `{"revision"}` → `{slug, version, outcome, message}` or 422 with blockers |
| `GET /editable-puzzles` | Published Arena puzzles you may open as a draft (in production: only your own) |
| `POST /drafts/from-puzzle/{slug}` | New draft from a published Arena puzzle (in production: only your own) |
| `POST /generate` | Generate a candidate puzzle as a new draft, with a generation report |
| `POST /published/{slug}/unpublish` | Signed in, with the CSRF token: take your own published puzzle out of the Arena ([section 11](#11-unpublishing-moderation-and-recovery)) |

**Privacy.**
- Lab responses exist only under `/api/lab`.
- Drafts never appear in `/api/arena` or `/api/cases` until published, and validation reports and solutions never appear there at all.
- Tests check public responses and OpenAPI schemas for draft data, tokens, and solutions.

## 8. Frontend

| Route | Page |
|---|---|
| `/lab` | Your drafts (with status labels), a new blank puzzle, "Edit a published puzzle", and the generator |
| `/lab/:id` | The editor |

The editor's tabs:
- **Details**
- **Categories & items:** rename, add, remove, choose the rows category, mark ordered, reorder.
  - Removing something that clues use asks first, then marks those clues; it never rewrites them.
  - Unequal category sizes are flagged.
- **Clues:** text plus constraint editors, including a statement builder for claims and truth counts.
- **Validation:** the server report, with text and symbol status labels so colour is never the only cue.
- **Player preview:** the Arena grid and clue layout, built from the last saved revision.
- **Publish**

Editor behaviour:
- **Unsaved changes** are tracked. A confirmation appears before discarding them, before leaving the editor, and before closing the tab.
- **Saving:**
  - It's blocked until required fields are filled in.
  - "Save & validate" saves first.
  - A stale-revision conflict keeps your local edits and offers a reload.
- **Publish button:** enabled only when the latest validation is for the saved revision and found it eligible. The server re-checks regardless.

## 9. Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest tests/lab       # drafts, validation, publishing, generator, contract (needs the test DB)
cd ..\frontend
npm test                                         # includes the Lab landing page, editor, and draft-model tests
```

The frontend Lab fixtures (`frontend/src/test/fixtures/lab/`) were captured from the real API on the disposable test database. `tests/lab/test_contract.py` checks they still match the response models. To refresh them after an API change, re-run the same requests against the test database and save the responses.

## 10. Limitations

- **Access:** outside production, anyone can publish through a keyed draft and republish any Arena puzzle (trusted use). In production the [signed-in rules](#public-lab-in-production) apply. Owners can unpublish their own puzzles and operators any Arena puzzle ([section 11](#11-unpublishing-moderation-and-recovery)), but there is no review queue or report button, and no roles (such as "editor"). See [`security.md`](security.md#remaining-risks-and-unverified-areas).
- **Puzzle model:** only the solver's grid model is supported (equal category sizes, one item per row per category). Cases (Phase 4) are authored in code, not in the Lab.
- **Text vs. logic:** clue text isn't checked against the formal constraints. The author must make them match.
- **Generator scope:** the generator uses fixed vocabulary and only `same`, `different`, `before`, `adjacent`, and `offset` clues. It does not produce claims or truth-count puzzles.
- **No collaboration:** there's no draft history beyond the current revision, and no collaborative editing.

## 11. Unpublishing, moderation, and recovery

**What "unpublished" means.** The puzzle's `status` becomes `unpublished` (migration `0006`). Every public API stops serving it at once: the Arena list, the puzzle page, answer checks, and hints all answer 404, and Arena responses carry `Cache-Control: no-cache`, so browsers and proxies revalidate instead of serving a stale copy. **Nothing is deleted**: its versions, recorded attempts, players' saved progress, and the draft stay. The puzzle records who unpublished it (`unpublished_by_id`; empty for an operator), when, and why. Only Arena puzzles can be unpublished; detective cases are content in code.

**Owner.** In the Lab editor's Publish tab, **Unpublish** (with a confirmation) calls `POST /api/lab/published/{slug}/unpublish`.
- It needs a signed-in session and the CSRF token, and is refused cross-site (origin check).
- Only the puzzle's owner can do it. Anyone else, and any built-in, case, ownerless, or unknown slug, gets the same 404.
- Repeating it is safe: `already_unpublished`, nothing changes.
- To restore it, publish the draft again. It goes through the normal UNIQUE-only gate and comes back as `republished`.

**Drafts and accounts.**
- **Deleting the draft** that published a puzzle leaves the puzzle published and still owned; the owner can still unpublish it, or copy it into a new draft.
- **Deleting the account** leaves its published puzzles published and ownerless (`owner_id` becomes empty). Only an operator can then unpublish them.

**Operator (no SQL needed).** From `backend/`, with the target database configured (`DATABASE_URL`):

```powershell
python -m app.moderation show <slug>
python -m app.moderation list-unpublished
python -m app.moderation unpublish <slug> --reason "Why" --yes   # without --yes it only describes the change
python -m app.moderation restore <slug> --yes                     # republishes the same version through the UNIQUE gate
```

Seeding (which runs on every start) never republishes an unpublished puzzle, so an operator's decision survives restarts and deploys, including for built-in puzzles.

**Recovery procedure.**
1. **Accidental or malicious publication:** ask the owner to unpublish it, or unpublish it yourself with `python -m app.moderation unpublish <slug> --reason "…" --yes`. Check with `show`, and that `/api/arena/puzzles/<slug>` returns 404.
2. **Abuse from one account:** unpublish its puzzles as above. There is no account suspension command yet; setting `LAB_ENABLED=false` (it restarts the service) turns the whole Lab off without touching published content.
3. **Generation or validation misbehaving** (slow or stuck solver runs): the per-process solver cap (2 runs) and the quotas limit the damage; `LAB_ENABLED=false` stops it entirely.
4. **Restoring something unpublished by mistake:** `python -m app.moderation restore <slug> --yes`, or the owner publishes the draft again.
5. **Rolling the code back past migration `0006`:** older code's seed republishes any built-in puzzle that is not `published`. If an operator has unpublished a built-in puzzle, start the older code with `SKIP_SEED=1`, or restore that puzzle first. Downgrading the schema (`alembic downgrade 0005`) keeps unpublished puzzles hidden (as `draft`) and drops the ownership and audit columns. Do not do this without a backup.
