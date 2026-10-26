# Detective Cases

Detective Cases (called Detective Mysteries before the EnigmaVerse rebrand; the file name and code keep that name) are original fictional cases. Players study suspects, evidence, a timeline, and relationships, then accuse. Like the Arena, every case is decided by the existing constraint solver: a case is published only if its formal logic has exactly one solution, accusations are checked on the server, and hints are the solver's own forced deductions.

## 1. How a case is modelled

A case has two parts that are stored and versioned together:

| Part | What it is | Who reads it |
|---|---|---|
| **Formal definition** | A normal solver puzzle (`solver.model.Puzzle`). The anchor category is the suspects; the other categories are what must be worked out (rooms, times, keycards…). Every constraint carries display text. | The solver, the checker, the hint engine. Never sent to browsers. |
| **Dossier** | Narrative and investigative structure, validated by `app/schemas/case_dossier.py`: `premise`, `objectives`, `setting`, `locations`, `suspects` (profiles, attributes, alibis, statements), `evidence`, `timeline`, `relationships`, `questions`, `culprit`, and a private `epilogue`. | Players (everything except `epilogue`). |

### How narrative maps to logic

- **Evidence → constraints.**
  - Each evidence item lists `constraint_ids`: the formal facts it stands for. Example: the "Coat-check tickets" evidence is constraint `c4`, `before(rufus, priya, by=arrival)`.
  - Evidence with no constraint ids is **background**. It can't change the answer, and the UI labels it that way.
  - Publishing refuses a case if any formal constraint has no evidence behind it, or if evidence points at a constraint that doesn't exist.
- **Alibis and statements are claims.** A suspect's alibi or statement is what *they say*, shown as "Their claim, unverified". It may be a lie. Only the formal constraints are facts.
  - Truth-and-lie cases put the statements into a `truth_count` constraint ("exactly one of these is false").
- **The question asked.** `questions` covers each non-suspect category once and becomes the accusation form. `culprit` names the entity whose pairing identifies the culprit, e.g. "whoever was in the library at 22:00", and explains why (`rule`). So the accusation is a complete account of who did what, and the culprit follows from it.
- **Timeline.** Events have an optional `time` (HH:MM), an optional `sequence`, and `certainty` (`confirmed`/`estimated`/`unknown`).
  - Events with no `sequence` are shown under **Order not established** instead of being placed by guesswork.
  - Who was involved in an event is often what the player must work out, so events don't name people unless that's a case fact.

## 2. Database (migration `0003`)

| Change | Purpose |
|---|---|
| `puzzles.kind` (`arena` or `case`, default `arena`) | Case logic is stored as ordinary puzzles, so it reuses versioning, the UNIQUE-only publishing gate, the checker, hints, and `puzzle_attempts`. Arena queries only see `kind = 'arena'`. |
| `cases` | Slug, title, summary, setting label, difficulty, status, `published_version`. A CHECK means published cases must have a version. A composite foreign key means that version belongs to the case. |
| `case_versions` | Immutable dossier snapshots (JSONB), content hash, and `puzzle_version_id` → `puzzle_versions.id` (**RESTRICT**: a puzzle version a case relies on can't be deleted). Unique `(case_id, version)` and `(case_id, content_hash)`. |

Accusations are recorded as anonymous rows in the existing `puzzle_attempts` table, on the case's puzzle version. The verified solution stays in `puzzle_versions.solution` and is never selected by the case endpoints.

**Why JSONB for the dossier?** It is an exact, immutable snapshot that is validated as a whole, with every cross-reference checked, before it's stored. Individual suspects or evidence items are never queried on their own. Separate tables would add joins without adding safety.

## 3. Creating and validating a case

1. Add a `CaseContent` to `DETECTIVE_CASES` in `backend/app/content/detective_cases.py`.
   - The formal `definition`: the anchor category is the suspects, and every constraint has `text`.
   - The `dossier`.
   - `puzzle_type` (`grid`/`ordering`/`truth`), a `difficulty`, and a short `setting` label.
2. Check it before seeding (from `backend/`):
   ```powershell
   .\.venv\Scripts\python -c "from app.content.detective_cases import DETECTIVE_CASES as C; from app.services.publishing import split_definition; from app.services.case_publishing import validate_case; from solver import parse_puzzle, solve; c=C[-1]; f=parse_puzzle(split_definition(c.definition)[0]); validate_case(c, f); print(solve(f).status)"
   ```
   It must print `Status.UNIQUE`. `validate_case` raises `PublishError` for any dangling reference or uncovered constraint.
3. Read the story against the logic.
   - Make sure the narrative doesn't contradict any constraint.
   - Make sure it doesn't silently imply a fact the constraints don't contain.
   - Make sure the epilogue follows the real deduction chain.
4. Seed:
   ```powershell
   .\.venv\Scripts\alembic upgrade head
   .\.venv\Scripts\python -m app.seed
   ```
   - The formal puzzle is solved exhaustively and published only if **UNIQUE**. `MULTIPLE`, `INCONSISTENT`, and `UNVERIFIED` results are refused, and the whole seed writes nothing.
   - Re-running is safe. Unchanged cases report `unchanged`. A dossier edit creates a new case version on the same puzzle version. A formal edit creates new versions of both. Nothing is deleted, and attempts are untouched.

### The shipped cases

All solver results below were re-checked by the brute-force reference while the cases were designed, and are re-proven at seed time.

| Case | Setting | Deduction pattern | Solver result |
|---|---|---|---|
| **The Wexcombe Sapphire** (easy) | Country-house dinner party | Locations at 22:00 plus arrival order (`same`, `offset`, `before`, `different`) | UNIQUE; solved entirely by forced deductions (0 search nodes) |
| **The Marlow Ledger** (medium) | Auction-house vault | A tightly ordered timeline of 15-minute slots (`offset`, `before`, `adjacent`) plus items carried | UNIQUE; solved entirely by forced deductions |
| **Silence at Halvard Station** (hard) | Polar research station | Four statements, **exactly one false** (`truth_count`), plus keycard logs | UNIQUE; 11 forced steps, then case analysis (2 search nodes) |
| **The Clockmaker's Commission** (easy) | Watchmaker's workshop | Benches and tools (`same`, `different`) | UNIQUE; forced deductions only |
| **Lanterns over Lake Ondine** (medium) | Lakeside festival | A strict launch order (`offset`, `before`) plus lanterns | UNIQUE; forced deductions only |
| **The Night Train to Vellmar** (medium) | Sleeper train | Compartments in a row (`before`, `adjacent`) plus luggage | UNIQUE; forced deductions only |
| **The Forged Folio** (hard) | University library | Four statements, **exactly one false**, plus request records | UNIQUE; case analysis (2 search nodes) |
| **The Glasshouse Sabotage** (hard) | Botanic garden | Four statements, **exactly two true**, plus an "either … or" key rule | UNIQUE; forced deductions only |

The five newer cases (slugs `clockmakers-commission`, `lake-ondine-lanterns`, `night-train-vellmar`, `forged-folio`, `glasshouse-sabotage`) were designed the same way: the formal facts were checked with the solver and the brute-force reference before the dossier was written around them, every fact has a piece of evidence, and the epilogue walks through the deduction. `tests/arena/test_new_content.py` checks each case's dossier, its single solution against both solvers, the expected culprit, that no fact is redundant, and that the summary, premise, and culprit rule never name the culprit. The API tests (`tests/cases/test_cases_api.py`) cover every shipped case for privacy and accusation.

No evidence item is redundant: removing any constraint from any case leaves more than one solution.

## 4. API

All endpoints are under `/api/cases`. They follow the Arena's conventions:
- Errors have the shape `{"error": {"code", "message", "details"?}}`.
- Request bodies are limited to 64 KiB, and unknown request fields are rejected.
- Interactive docs are at `/api/docs`.

### `GET /api/cases?limit=20&offset=0`

```json
{"items": [{"slug": "wexcombe-sapphire", "title": "The Wexcombe Sapphire", "summary": "...",
            "setting": "Country house", "difficulty": "easy", "version": 1, "suspect_count": 4,
            "evidence_count": 8, "key_evidence_count": 6, "event_count": 6, "question_count": 2,
            "verified": "UNIQUE"}],
 "total": 3, "limit": 20, "offset": 0}
```

### `GET /api/cases/{slug}`

The case file contains:
- the premise, objectives, and setting;
- locations and suspects, where `alibi` and `statement` are marked as unverified claims;
- evidence, with `constraint_ids` and `affects_solution`;
- the timeline, with events in known order first;
- relationships;
- `questions`, each with its options, which build the accusation form;
- `culprit` (the question and its rule).

The epilogue and the solution are never included. Unknown or unpublished cases return 404 (`case_not_found`).

### `POST /api/cases/{slug}/accuse`

```json
{"version": 1, "assignment": {"library": "priya", "conservatory": "delphine", "kitchen": "tobias",
                              "terrace": "rufus", "first": "tobias", "second": "rufus",
                              "third": "priya", "fourth": "delphine"}}
```

`assignment` maps every non-suspect entity to a suspect. Checking uses the same validation and the solver's independent checker as the Arena.

| Result | Status | Body |
|---|---|---|
| Correct | 200 | `{"correct": true, "message": "Case closed. ...", "contradicted_evidence_count": 0, "culprit_name": "Priya Nandakumar", "epilogue": "..."}` |
| Wrong but complete | 200 | `{"correct": false, "message": "Your account doesn't hold up: 1 piece of evidence contradicts it. ...", "contradicted_evidence_count": 1, "culprit_name": null, "epilogue": null}` |
| Malformed or unknown ids | 422 | `validation_error` or `invalid_reference` |
| Incomplete | 422 | `incomplete_assignment` |
| Two entities paired with one suspect in a category | 422 | `duplicate_row` |
| The case changed since loading | 409 | `version_mismatch` |

- A wrong accusation never names the culprit or hints at which evidence is contradicted.
- A `"solved": true` field from the client is rejected.
- Every well-formed accusation is recorded anonymously.

### `POST /api/cases/{slug}/hint`

```json
{"version": 1, "placed": {"library": "priya"}, "ruled_out": [["terrace", "priya"]]}
```

- `placed` is the player's working theory plus any proven placements. `ruled_out` lists proven eliminations.
- The response has `status` `hint`, `conflict` (part of the theory contradicts a proven fact), or `none`. A hint has:
  - `kind`, `entity`, `suspect`, and their names;
  - `explanation`, where evidence titles replace constraint ids;
  - `evidence_ids`: the evidence that stands for the solver's constraint;
  - `rule`: the general "one per suspect" rule, when that was used.
- Hints use the same `compute_hint` as the Arena:
  - Only level-0 (forced) solver deductions are returned, never a search guess.
  - When none remain, the message says either that the player already has everything the evidence proves, or that the rest needs case analysis (as in Halvard Station).

## 5. Frontend

| Route | Page |
|---|---|
| `/cases` | Case files from `GET /api/cases`, with loading, error/retry, and empty states. |
| `/cases/:slug` | The investigation workspace. |

The workspace has tabs (arrow keys move between them):
- **Briefing:** premise, objectives, culprit question, locations.
- **Suspects:** expandable profiles. Alibis and statements are tagged "Their claim, unverified". Profiles also show relationships, the evidence that mentions the suspect, and the player's connections.
- **Evidence:** expandable items tagged "Case fact" (bears on the solution) or "Background". You can connect evidence to a suspect or event as *points to*, *speaks for*, or *relates to*, and remove connections.
- **Timeline:** the known sequence, then "Order not established".
- **Board:** three sections, kept visibly separate:
  - **Your working theory**, a draft;
  - **Your evidence connections**, your hypotheses;
  - **Proven by the evidence**, solver facts.
- **Accusation:** one dropdown per suspect per question, kept one-to-one. It shows whom your account names. You can accuse once every item is placed.

The sidebar has the status (Open/Solved, accusation count, hint count), **Hint**, **Restart** (with confirmation; notes are kept), proven facts, and notes.

- **Adding a hint to proven facts** also corrects the working theory to agree with it.
- **After a correct accusation:** the server's culprit and epilogue are shown, and the form becomes read-only.

**Signed-in players' progress is saved to their account** (Phase 6; see [`accounts.md`](accounts.md#saved-progress)). **For anonymous players, progress is stored in the browser only**, under `mystery-engine:case:<slug>:v<version>`, following the Arena's convention:
- What's stored: notes, theory, connections, proven facts, counters, and the solved state with its epilogue.
- Notes and connections never leave the browser.
- Nothing is synced across devices, and there are no accounts yet.

**API contract.** The mocked frontend tests use `frontend/src/test/fixtures/cases/*.json`. `backend/tests/cases/test_contract.py` asserts those files equal the real responses. To refresh one after an intentional change, with both servers running:

```powershell
Invoke-WebRequest http://localhost:5173/api/cases/wexcombe-sapphire -OutFile frontend/src/test/fixtures/cases/wexcombe-sapphire.json -UseBasicParsing
```

## 6. Security

- **No answers in public data.**
  - Public responses come only from `app/schemas/cases.py`. No model there has a solution, definition, dossier, or epilogue field, except the accusation response, which carries the epilogue only when the account is correct.
  - Case queries never select `puzzle_versions.solution`.
  - Tests walk the list, every detail, hints, and wrong accusations looking for private keys, for any mapping that holds two or more answer pairs, and for the culprit's name. They also check the OpenAPI schemas.
- **The server decides.** Accusations and hints are computed on the server, and client "solved" flags are rejected.
- **Input is checked.** Inputs are pattern-checked and resolved against the case, and their sizes are capped.
- **Errors are generic.**
  - Database outages return 503 `database_unavailable`.
  - A corrupt stored dossier or definition returns 503 `case_unavailable`.
  - A failed commit writes nothing.
  - None of these responses includes driver messages or stack traces.

## 7. Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest tests/cases      # case API, publishing, integrity, failures, contract (needs the test DB)
cd ..\frontend
npm test                                           # includes the case list, workspace, and model tests
```

## 8. Limitations

- **Case structure:** cases use the grid model, so every non-suspect category pairs exactly one item with each suspect. Cases with unmatched items, accomplices, or several entities per suspect aren't supported yet.
- **Accusations:** the player must give a complete account, not only the culprit. This is what lets the independent checker verify it without trusting a stored answer.
- **Connections:** evidence connections are personal notes. They're never checked or scored.
- **Hints:** in Halvard Station, hints run out after the forced steps, and the hint says that case analysis is needed.
- **Progress:** progress is per browser.
