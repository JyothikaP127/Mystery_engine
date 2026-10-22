# Mystery Engine solver

`backend/solver/` is a standalone Python package. It validates logic puzzles, solves them with constraint propagation and backtracking, counts solutions up to a limit, verifies every solution independently, and records a deduction trace that hints can use.

It imports nothing from FastAPI, SQLAlchemy, the web app (`app/`), or any AI service. A test (`tests/solver/test_isolation.py`) enforces this. Its only third-party dependency is Pydantic, which it uses to validate puzzle definitions.

```python
from solver import solve, SolverLimits, Status, find_hint, validate_puzzle

issues = validate_puzzle(puzzle_dict)          # [] when valid; never raises
result = solve(puzzle_dict, SolverLimits(max_time_ms=2000))
if result.status is Status.UNIQUE:
    print(result.solution.rows)                # {"alice": {"person": "alice", "pet": "dog"}, ...}
hint = find_hint(result)                       # next forced deduction, or None
```

Run the examples: `.\.venv\Scripts\python -m solver.examples` (from `backend/`).

---

## 1. The puzzle model

A puzzle is **pure JSON-style data**. Nothing in it is ever executed, and it contains no `eval`, no expressions, and no code.

```jsonc
{
  "schema_version": 1,
  "id": "garden-party",
  "anchor": "person",                      // optional; defaults to the first category
  "categories": [
    {"id": "person", "name": "Person", "entities": [{"id": "alice", "name": "Alice"}, ...]},
    {"id": "place", "name": "Place", "ordered": true, "entities": [{"id": "first", "name": "First"}, ...]}
  ],
  "constraints": [
    {"id": "c1", "type": "different", "a": "alice", "b": "cat", "text": "Alice is allergic to cats."}
  ]
}
```

**The grid.**
- Every category has the same number of entities, *n*.
- The **anchor** category's entities name the *n* **rows**.
- Solving places every other entity in exactly one row, so that each row holds exactly one entity from every category.
- "Alice owns the dog" means the dog is in Alice's row.

**Variables and domains.**
- Every entity is a variable whose value is a row. Anchor entities are fixed to their own rows.
- A domain is the set of rows an entity can still occupy, stored as a bitmask.

**Ordered categories.**
- An ordered category (`"ordered": true`) lists its entities first to last.
- An entity's **position** in an ordered category O is the rank (0 = first) of the O entity in the same row.
- So "the cat owner finished before the dog owner" compares the places in the cat's row and the dog's row.

**Clue text** (`text`) is display-only. The solver never interprets natural language. It only reads the structured fields.

**Immutability.** Parsed puzzles are frozen Pydantic models. The solver never modifies a caller's dict or `Puzzle`, and search works on private copies of the domains.

## 2. Constraint types

| `type` | Fields | Meaning (holds when…) |
|---|---|---|
| `same` | `a`, `b` | `a` and `b` are in the same row. Must be from different categories. |
| `different` | `a`, `b` | `a` and `b` are in different rows. |
| `fixed` | `entity`, `row` | `entity` is in row `row` (an anchor entity id). |
| `excluded` | `entity`, `row` | `entity` is not in row `row`. |
| `all_different` | `entities` (2+) | All listed entities are in pairwise different rows. Within one category this is automatic. |
| `before` | `a`, `b`, `by` | pos(a) < pos(b) in ordered category `by`. |
| `after` | `a`, `b`, `by` | pos(a) > pos(b). |
| `adjacent` | `a`, `b`, `by` | \|pos(a) − pos(b)\| = 1. |
| `offset` | `a`, `b`, `by`, `offset` | pos(b) − pos(a) = `offset`. `offset` ≠ 0 and \|`offset`\| < n. "Immediately after" is `offset: 1`. |
| `claim` | `claim` | The structured claim below is true. |
| `truth_count` | `statements`, `min_true`, `max_true` | Between `min_true` and `max_true` statements are true. Use `min = max` for "exactly". |

If `a` and `b` share a row, they share a position, so **no ordering relation holds** between them.

### Claims (truth-and-lie)

Claims are structured logical formulas, never parsed from text:

| Claim `type` | Fields |
|---|---|
| `same`, `different` | `a`, `b` |
| `before`, `after`, `adjacent`, `offset` | as above |
| `not` | `claim` |
| `and`, `or` | `claims` (2–8) |
| `iff` | `left`, `right` |

A `statement` is `{id, speaker?, text?, claim}`. `speaker` is informational. Rules that tie truthfulness to the speaker are written explicitly.

For example, "a suspect tells the truth exactly when they are not the thief" is:

```json
{"id": "k_ava", "type": "claim", "claim": {"type": "iff",
  "left": {"type": "different", "a": "ava", "b": "thief"},
  "right": <ava's statement>}}
```

Inside a claim, an impossible atom such as `same` within one category is allowed, because a lie may state something that can never be true. As a top-level constraint it is rejected as a definition error.

### Validation

`validate_puzzle(data)` returns `ValidationIssue(path, code, message)` objects, for example:

`constraints[2].b: unknown_entity: Unknown entity 'unicorn'.`

It checks:
- **Schema:** missing or unknown fields, and unsupported types (the message lists the supported ones).
- **Ids:** duplicate ids (categories, entities, constraints, statements). Entity ids are unique across the whole puzzle.
- **References:** unknown entities, rows, and categories; ordering by an unordered category.
- **Parameters:** self-references, impossible top-level `same`, invalid offsets, `truth_count` bounds, unequal category sizes, and anchor-entity misuse.
- **Size limits:** ≤ 8 categories, ≤ 12 entities per category, ≤ 500 constraints, ≤ 20 statements per `truth_count`, claims ≤ 6 levels deep and ≤ 64 parts.

Schema problems are reported first. Reference checks run once the structure is valid.

`parse_puzzle(data)` raises `PuzzleValidationError` (carrying `.issues`). `solve()` calls it first.

## 3. Algorithm

```
validate → compile (integer indexes, bitmask domains)
        → propagate to a fixpoint at level 0      (contradiction ⇒ INCONSISTENT, proven)
        → backtracking search:
              pick variable by MRV → for each row in ascending order:
                  copy domains, guess, propagate
                  contradiction ⇒ backtrack; otherwise recurse
              all variables resolved ⇒ independent verification ⇒ record solution
```

### Initialization

- Every non-anchor entity starts with all *n* rows. Anchor entities start with only their own row.
- Every category gets an implicit "each row has exactly one entity of this category" rule. Its trace id is `category:<id>`.

### Propagation

The engine keeps a queue of propagators. When an entity's domain changes, every propagator watching that entity is queued again, until nothing changes.

Each propagator removes only rows that **cannot** appear in any solution, so propagation is sound. An empty domain is a contradiction.

| Constraint | Propagation |
|---|---|
| fixed / excluded | Keeps or removes one row (applied at initialization). |
| same | Both domains become their intersection. |
| different | Once one side has a single row, the other side loses it. |
| all_different / category rule | 1. A placed entity's row is removed from the others. 2. Pigeonhole: fewer rows than entities is a contradiction. 3. If exactly *k* rows remain for *k* entities, a row with only one candidate is assigned to it. |
| ordering | For each row of `a`, keep it only if some position available in that row has a partner position for `b` satisfying the relation (and vice versa). Once `a`'s row is known, ordered entities whose position would break the relation are removed from that row. |
| claim | Three-valued (true / false / undecided) evaluation. A decided-wrong claim is a contradiction. Forced parts are enforced: AND-true and OR-false force every part; OR-true or AND-false with one undecided part forces that part; IFF with one side decided forces the other. Negated ordering atoms are only checked, not propagated. |
| truth_count | Counts true, false, and undecided statements. Too many true, or too few possible, is a contradiction. If the maximum is reached, the undecided statements must be false. If every undecided statement is needed, they must be true. |

Once every row is decided, every claim and ordering is fully evaluated, so a violating complete assignment is always rejected.

### Search: minimum remaining values (MRV)

- `select_variable` picks the unresolved entity with the **fewest** possible rows. Ties go to the lowest variable index (definition order).
- Rows are tried in ascending order. Each guess works on a **copy** of the domain list, so sibling branches never share or corrupt state. Undoing a guess just drops the copy.
- Recursion depth is at most the number of entities (≤ 96).

### Independent verification

`verify_solution(puzzle, assignment)` (in `verify.py`) checks a complete assignment directly against the definition:
- every entity has a valid row;
- anchors sit in their own rows;
- each row holds exactly one entity per category;
- every constraint holds.

It shares no code with propagation or search. **Every** solution the search finds goes through it. If one ever failed, `solve` would raise `SolverInternalError` rather than return it.

## 4. Counting, statuses, and limits

`SolverLimits` (invalid values are rejected):

| Field | Default | Range |
|---|---|---|
| `max_solutions` | 2 | 2–10 000 |
| `max_nodes` (search guesses) | 100 000 | ≥ 1 |
| `max_time_ms` (monotonic clock) | 5 000 | ≥ 1 |
| `max_trace_entries` | 10 000 | ≥ 0 |

The time limit is checked before **every propagator run and every search node**, not only at the end. When the trace cap is hit, later entries are dropped, `trace_truncated` is set, and results are unaffected.

| Status | Meaning | Requires |
|---|---|---|
| `INCONSISTENT` | Zero solutions, **proven**. | Exhaustive search. |
| `UNIQUE` | Exactly one solution, **proven**. | Exhaustive search. |
| `MULTIPLE` | At least two distinct, verified solutions found. | Two solutions (the search may stop early). |
| `UNVERIFIED` | A limit stopped the search before the answer was proven. | Not exhaustive and fewer than 2 found. |

What this means in practice:
- One solution found followed by a timeout is **`UNVERIFIED`, never `UNIQUE`**.
- `result.solution` returns a solution only when the status is `UNIQUE`.
- `proven_solution_count` is set only when the search was exhaustive. Otherwise the true count is "at least `len(solutions)`".
- `stats` reports `nodes`, `propagations`, `eliminations`, `backtracks` (every undone guess), `solutions_found`, `elapsed_ms`, `exhaustive`, and `stop_reason` (`node_limit`, `time_limit`, `solution_limit`, or `None`).

## 5. Deduction trace and hints

Each `TraceEntry` has `step`, `kind`, `source`, `level`, `entity`, `row`, `constraint_ids`, and `explanation`.

| kind | source | Meaning |
|---|---|---|
| `elimination` | propagation | `entity` cannot be in `row`, by the propagator of `constraint_ids[0]`. |
| `assignment` | propagation | Only `row` remains for `entity`. `constraint_ids` is empty because it combines the earlier eliminations. |
| `contradiction` | propagation | A constraint cannot be satisfied in the current state. |
| `decision` | **search** | A guess. Never a deduction. |
| `backtrack` | **search** | A guess undone, after a contradiction or after its subtree was explored. |

**Level** is the number of active guesses:
- Level-0 propagation entries (`entry.is_forced`) follow from the puzzle alone.
- Entries at higher levels hold only under the guesses above them.

**What a deduction cites.**
- An elimination names the one constraint whose propagator made it.
- The deduction is valid given that constraint **plus the possibilities left by the earlier entries** on the same search path; the explanation text says which fact it used.
- The solver doesn't claim a single clue explains a step that combines several. That is why assignments cite no constraint.
- Tests check that every cited constraint mentions the entity, and that every forced deduction holds in every brute-force solution.

**Hints.**
- `find_hint(result, KnownFacts(placed=..., ruled_out=...))` returns the first forced (level-0) elimination or assignment the player hasn't recorded yet.
- It returns `None` when none remain: for example, when the rest of the solution needs case analysis that only search performed, or when the puzzle is inconsistent.
- It never offers a guess as a hint.

## 6. Limitations

- **Grid model only.** Categories must be the same size, and every entity must take exactly one row. Puzzles with unmatched items, multiple entities per row, or numeric arithmetic beyond ordering positions aren't supported yet.
- **Propagation strength.** Propagation is sound but deliberately simple. Negated ordering atoms, and parts of claims that aren't yet forced, are checked rather than propagated, so some puzzles need search where a human would reason directly. Results are still exact; only speed and the length of the forced trace (and therefore the hints) are affected.
- **Hints come from the solver's propagation order**, not from a model of "easiest next step". If a puzzle needs search, hints stop at the last forced deduction.
- **Performance.** Search is single-threaded pure Python. The size limits keep puzzles small, but a maximally sized puzzle with weak clues can reach the node or time limit. It then reports `UNVERIFIED` instead of a wrong answer.
- **Natural language.** Clue `text` and statement `text` aren't checked against the formal constraints. Authors are responsible for making them say the same thing.

## 7. Extending

To add a constraint type:
1. Add a model to `model.py` (and to the `Constraint` union and `CONSTRAINT_TYPES`).
2. Add reference checks to `validation.py`.
3. Add its meaning to `verify.py` (used for independent checking).
4. Add a propagator and register it in `propagators.BUILDERS`.
5. Add it to the test reference (`tests/solver/reference.py`) and the random generator.

**API integration.** Later phases will call the solver from FastAPI routes:
1. Load the stored JSON definition and call `validate_puzzle` or `solve`.
2. Store `result.to_dict(include_trace=...)`.
3. Return only what the player may see. Solutions stay server-side until an answer check or reveal.

The solver itself stays free of web and database imports.

## 8. Tests

From `backend/`:

```powershell
.\.venv\Scripts\python -m pytest tests/solver       # solver only
.\.venv\Scripts\python -m pytest                    # everything, including Phase 1 tests
```

| File | Covers |
|---|---|
| `test_validation.py` | Every validation rule, schema errors, invalid limits, immutability. |
| `test_correctness.py` | Each constraint type and the examples, each compared with brute force. |
| `test_search.py` | Backtracking, MRV, every status/limit combination, time checks inside propagation, determinism, state isolation, mandatory verification. |
| `test_trace_and_hints.py` | Trace honesty (citations, replayed assignments, forced deductions true in all solutions), guesses vs. deductions, hints. |
| `test_reference_comparison.py` | 250 seeded random puzzles: exact solution sets vs. brute force. |
| `test_isolation.py` | No web, DB, or AI imports; no `eval`/`exec`. |

`tests/solver/reference.py` is an independent brute-force solver. It works on the raw dicts and imports nothing from `solver`.

## Verified examples (`solver/examples.py`)

| Example | Kind | Outcome |
|---|---|---|
| `garden-party` | 3×3 grid | UNIQUE (propagation alone, 0 search nodes) |
| `broken-alibi` | contradiction | INCONSISTENT (found at level 0) |
| `loose-ends` | underspecified | MULTIPLE (4 solutions in total) |
| `midnight-race` | ordering (offset, before, adjacent) | UNIQUE: Dee, Ana, Ben, Cy |
| `stolen-locket` | truth-and-lie (`truth_count`) | UNIQUE: Ava thief, Ben lookout, Cal bystander |

These outcomes are asserted by `test_correctness.py` against both this solver and the brute-force reference.
