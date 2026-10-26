# Logic Puzzle Arena: puzzles, API, and verification

The Arena serves solver-verified logic puzzles from PostgreSQL, checks answers on the server, and gives hints taken from the solver's own deductions. This page covers the data model, the API, how to add a puzzle, and the security rules.

## 1. Data model

Migration **`0002`** adds three tables. Migration `0001` (the `app_metadata` marker) is unchanged.

| Table | Purpose | Notes |
|---|---|---|
| `puzzles` | Stable identity and player-facing metadata: `slug` (unique, `a-z0-9-`), `title`, `summary`, `instructions`, `difficulty` (`easy`/`medium`/`hard`), `puzzle_type` (`grid`/`ordering`/`truth`), `status` (`draft`/`published`), `published_version`. | A `published` puzzle must have a `published_version` (CHECK). A composite foreign key ensures that version belongs to this puzzle. |
| `puzzle_versions` | Immutable snapshots: `definition` (formal solver JSON), `clues` (display text), `solution` (**private**), `content_hash`, `validation_status`, `validation_stats`, `validated_at`, `schema_version`. | Unique `(puzzle_id, version)` and `(puzzle_id, content_hash)`. `validation_status` ∈ UNIQUE/MULTIPLE/INCONSISTENT/UNVERIFIED. |
| `puzzle_attempts` | One row per answer check: `puzzle_version_id`, `is_correct`, `created_at`. | **Anonymous**: no user, session, IP, or submitted grid is stored. |

**Why JSONB for definitions.**
- A version is an exact, immutable snapshot of what the solver verified, and it parses back to the identical `solver.model.Puzzle`. Tests check this.
- The trade-off is that the database can't enforce rules *inside* the JSON. The solver's validation runs on every publish instead, and the server parses the definition again whenever it loads a puzzle.

### Visible clues vs. formal constraints

Authors write a solver definition where each constraint carries display `text`. When publishing, `split_definition` separates them:

- **`definition`**: the formal constraints (types, entity ids, ordering). Used only by the server. Never sent to browsers.
- **`clues`**: `[{id, text, constraint_ids, statements?}]`. What players read. A clue's `constraint_ids` link it to its formal constraints, so hints and answer checks can refer to "clue 3". Truth-and-lie clues also carry their statements and speakers.

The solver never reads clue text. It is the author's job to make the text say exactly what the constraint means.

## 2. Publishing and seeding

```powershell
cd backend
.\.venv\Scripts\alembic upgrade head        # creates the Arena tables (0002)
.\.venv\Scripts\python -m app.seed          # validates, solves, and publishes the seed puzzles
```

What publishing does (`app/services/publishing.py`):
1. Split the definition into formal constraints and clues. Every constraint must have clue text.
2. Validate the formal definition with the solver (`parse_puzzle`). Invalid content is refused.
3. Solve it **exhaustively**, within generous limits (2 million search nodes, 60 seconds).
4. Store the version with its status, statistics, and (if unique) the solution.
5. **Publish only if the status is `UNIQUE`.** `publish_version` is the single gate. `MULTIPLE`, `INCONSISTENT`, and `UNVERIFIED` puzzles raise `PublishError`, and the seed run writes nothing.

**Re-running the seed is safe:**
- Unchanged content is matched by its hash and reported as `unchanged`.
- Changed content becomes a new version (`new_version`). Earlier versions and their attempts are kept.
- Attempts are never touched.
- The whole run is one transaction.

**Seed puzzles** (every outcome re-proven by the solver at seed time):

| Slug | Source | Type | Size | Outcome |
|---|---|---|---|---|
| `garden-party` | `solver.examples.GARDEN_PARTY` | grid | 3 × 3 | UNIQUE, no search needed |
| `midnight-race` | `solver.examples.MIDNIGHT_RACE` | ordering | 4 × 2 | UNIQUE (needs case analysis) |
| `stolen-locket` | `solver.examples.STOLEN_LOCKET` | truth & lies | 3 × 2 | UNIQUE (needs case analysis) |
| `lighthouse-watch` | new, `app/content/arena_puzzles.py` | ordering | 4 × 3 | UNIQUE, no search needed |
| `bakery-rush` (easy) | `app/content/arena_puzzles.py` | grid | 3 × 3 | UNIQUE, no search needed |
| `spice-market` (easy) | 〃 | ordering | 4 × 3 | UNIQUE, no search needed |
| `missing-trophy` (easy) | 〃 | truth & lies (one true statement) | 3 × 2 | UNIQUE, no search needed |
| `museum-night-rounds` (medium) | 〃 | ordering | 5 × 3 | UNIQUE, no search needed |
| `platform-departures` (medium) | 〃 | ordering, with an "either … or" clue | 4 × 3 | UNIQUE (2 search nodes) |
| `rooftop-observatory` (medium) | 〃 | grid, with an "either … or" clue | 4 × 3 | UNIQUE, no search needed |
| `tea-room-rumours` (medium) | 〃 | truth & lies (two true statements) | 4 × 2 | UNIQUE (10 search nodes) |
| `harbour-regatta` (hard) | 〃 | ordering | 5 × 3 | UNIQUE (2 search nodes) |
| `cartographers-guild` (hard) | 〃 | grid, four categories, "if and only if" | 4 × 4 | UNIQUE (4 search nodes) |
| `ferrow-isle-ferry` (hard) | 〃 | truth-teller, liar, and trickster | 3 × 3 | UNIQUE (3 search nodes) |

**How the ten newer puzzles were verified.** Each clue set was built from clues that are all true of an intended answer, then checked two ways: the real solver proves exactly one solution, equal to that answer, and the independent brute-force reference (`tests/solver/reference.py`, which shares no code with the solver) finds the same single solution. Clues that were not needed were removed, so removing any remaining clue makes the puzzle ambiguous. `tests/arena/test_new_content.py` repeats all of this, with the expected answers written out, and pins the content hashes of the four older puzzles so they cannot change by accident (that would publish new versions).

### Adding a verified puzzle

1. Add a `PuzzleContent` to `ARENA_PUZZLES` in `backend/app/content/arena_puzzles.py`. Give it a slug, title, summary, instructions, difficulty, type, and a solver definition whose every constraint (and every `truth_count` statement) has `text`. See [`backend/solver/README.md`](../backend/solver/README.md) for the constraint format.
2. Check it before seeding:
   ```powershell
   .\.venv\Scripts\python -c "from app.content.arena_puzzles import ARENA_PUZZLES as P; from app.services.publishing import prepare; from solver import solve; print(solve(prepare(P[-1]).formal).status)"
   ```
   It must print `Status.UNIQUE`.
3. Run `python -m app.seed`. If the puzzle is not unique, the seed refuses it and writes nothing.

## 3. API

All endpoints are under `/api/arena`. Interactive docs are at `http://localhost:8000/api/docs` (disabled in production). Errors always have the shape `{"error": {"code", "message", "details"?}}`. Request bodies are limited to 64 KiB (413 `payload_too_large`), and request models reject unknown fields.

### `GET /api/arena/puzzles?limit=20&offset=0`

`limit` is 1–50 and `offset` is 0–10 000. Published puzzles only, easiest first.

```json
{"items": [{"slug": "garden-party", "title": "The Garden Party", "summary": "Three guests, ...",
            "difficulty": "easy", "puzzle_type": "grid", "version": 1, "size_label": "3 x 3",
            "clue_count": 4, "verified": "UNIQUE"}],
 "total": 4, "limit": 20, "offset": 0}
```

### `GET /api/arena/puzzles/{slug}`

Everything needed to draw the puzzle:
- `instructions`
- `grid.anchor`: the category whose entities are the rows
- `grid.categories[]`, each with `entities` and `ordered`
- `clues[]`, numbered, with any statements

Unknown or unpublished slugs return 404 (`puzzle_not_found`). A malformed slug returns 422.

### `POST /api/arena/puzzles/{slug}/check`

```json
{"version": 1, "assignment": {"dog": "alice", "fish": "bob", "cat": "cara",
                              "coffee": "alice", "juice": "bob", "tea": "cara"}}
```

`assignment` maps **every non-anchor entity** to its row (an anchor entity id).

| Result | Status | Body |
|---|---|---|
| Correct | 200 | `{"correct": true, "message": "Solved! ...", "broken_clue_count": 0}` |
| Wrong but well-formed | 200 | `{"correct": false, "message": "Not quite: 1 clue is not satisfied ...", "broken_clue_count": 1}` |
| Malformed (missing or extra fields, bad ids) | 422 | `validation_error` or `invalid_reference` |
| Incomplete | 422 | `incomplete_assignment`, with `details.missing_count` |
| Two items in one row | 422 | `duplicate_row` |
| Grid built from an older version | 409 | `version_mismatch` (reload) |

How the server judges an answer:
- It validates the structure, adds the fixed anchor rows, and evaluates **every constraint** with the solver's independent checker (`solver.verify.check_assignment`).
- Published puzzles are proven unique, so an assignment that satisfies every constraint *is* the solution. The stored solution is never needed at request time, and it is never loaded by these queries.
- For a wrong answer, only the number of broken clues is revealed, never which clues or cells.
- Every well-formed check is recorded anonymously. Malformed ones aren't recorded.
- A client cannot claim a puzzle is solved: unknown fields such as `"solved": true` are rejected.

### `POST /api/arena/puzzles/{slug}/hint`

```json
{"version": 1, "placed": {"dog": "alice"}, "ruled_out": [["cat", "bob"]]}
```

```json
{"status": "hint", "message": "Here is a step the clues prove (rules out one cell).",
 "hint": {"kind": "elimination", "entity": "cat", "entity_name": "Cat", "category": "pet",
          "row": "alice", "row_name": "Alice",
          "explanation": "Cat is not with Alice: clue 1: Alice and Cat are apart.",
          "clue_ids": ["c1"], "rule": null}}
```

How a hint is chosen:
- The server solves the published version once and caches the result per version.
- If one of the player's marks contradicts a deduction the clues prove, that deduction is returned with `status: "conflict"`.
- Otherwise it calls `solver.find_hint`, which returns the first **forced** (no-guess) deduction the player hasn't already marked.
- `clue_ids` lists the clue the solver attributed the step to. `rule` is set when the general "one per row" rule was used instead. Both are empty for a placement that combines earlier steps.
- `status: "none"` means no justified hint remains. The message says whether the player already has everything the clues prove, or whether the rest needs reasoning by cases.
- A search guess is never presented as a hint, and a hint reveals one cell at most.

## 4. Frontend

| Route | Page |
|---|---|
| `/arena` | Puzzle list from `GET /api/arena/puzzles`. Loading, error with retry, and empty states. |
| `/arena/:slug` | Clues, a grid (one table per category against the rows), notes, Hint, Check answer, Restart. |

**Grid behavior:**
- **Marking:** click cycles unknown → ✕ → ● → unknown. Keyboard: arrow keys move, `X`/`N` rules out, `Y`/`O` marks together, `Delete` clears.
- **Duplicates:** a second ● in the same row of a category, or a second row for the same item, is refused with an explanation.
- **Mark colors:** gold marks are the player's own (tentative). Green marks came from hints (proven).
- **Checking:** **Check answer** is enabled only when every item is placed. The server's verdict decides "Solved", and a solved grid becomes read-only.
- **Narrow screens:** each table scrolls horizontally inside its own box, so cells never shrink below a readable size.

**Signed-in players' progress is saved to their account** (Phase 6; see [`accounts.md`](accounts.md#saved-progress)). **For anonymous players, progress is stored in the browser only.**
- What's stored: marks, notes, check count, hint count, and the solved flag, in `localStorage` under `mystery-engine:arena:<slug>:v<version>`.
- Notes never leave the browser.
- Restart clears marks, hints, and the result, but keeps notes.
- **Why:** there are no accounts until Phase 6, and an anonymous server-side session would add tracking and complexity without making anything more trustworthy. The server stays authoritative for every answer and hint either way.

**API contract.** The frontend tests mock the API with fixtures in `frontend/src/test/fixtures/arena/`. The backend test `tests/arena/test_contract.py` asserts those files equal the real API's responses. After an intentional API change, refresh a fixture by saving the endpoint's JSON over it. For example, with both servers running:

```powershell
Invoke-WebRequest http://localhost:5173/api/arena/puzzles/garden-party -OutFile frontend/src/test/fixtures/arena/garden-party.json -UseBasicParsing
```

## 5. Security and privacy

- Public responses are built only from dedicated response models (`app/schemas/arena.py`), none of which has a field for the solution, formal constraints, or validation internals.
- Arena queries select specific columns and never read `puzzle_versions.solution`.
- Tests walk every public response (list, details, check, hint) and the OpenAPI schemas for private keys or solution data.
- Answers and hints are computed on the server. Client-supplied "solved" flags are rejected.
- Ids are validated by pattern and checked against the puzzle. Payload sizes and list lengths are capped.
- **Errors:**
  - Database outages return 503 `database_unavailable`.
  - A corrupt stored puzzle returns 503 `puzzle_unavailable`.
  - Other failures return a generic 500.
  - None of them includes driver messages or stack traces; details go only to the server log.
- Request bodies, notes, and solutions are never logged.

## 6. Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest tests/arena       # Arena API, seeding, publishing, failures, contract (needs the test DB)
cd ..\frontend
npm test                                            # includes the Arena list, puzzle page, and grid model tests
```

Backend Arena tests use only the disposable `mystery_engine_test` database. They migrate it, truncate and reseed the Arena tables per module, and downgrade it afterwards.

## 7. Limitations

- **Supported puzzles:** grid puzzles whose categories all have the same size (the solver's model). The Arena draws one table per category against the rows. It doesn't draw category-vs-category blocks (e.g. pet × drink), so cross-category clues have to be reasoned through the rows.
- **Hints:** hints follow the solver's propagation order. Puzzles that need case analysis (`midnight-race`, `stolen-locket`) run out of hints before the end, and the hint says so instead of guessing.
- **Progress:** progress isn't synced across devices or browsers.
- **Feedback on wrong answers:** checking a wrong answer reports how many clues are broken. With repeated checks this leaks a little information, which is accepted as useful feedback.
