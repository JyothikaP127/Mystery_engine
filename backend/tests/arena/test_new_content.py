"""The ten Arena puzzles and five detective cases added after Phase 7.

Every one is checked here with the real solver *and* with the independent
brute-force reference (tests/solver/reference.py), which shares no code with
the solver: exactly one solution, equal to the expected answer written out
below; every clue is needed (removing any one makes it ambiguous); and the
stored solution passes independent verification. Seeding re-solves them all
again before publishing (tests/arena/test_seed_and_publishing.py).
"""

import pytest

from app.content.arena_puzzles import ARENA_PUZZLES
from app.content.detective_cases import DETECTIVE_CASES
from app.services.case_publishing import CaseContent, validate_case
from app.services.publishing import PuzzleContent, prepare
from solver import Status, parse_puzzle, solve, verify_solution
from tests.solver.reference import brute_force_solutions

# Expected answers: anchor entity -> the entities in its row.
NEW_PUZZLES = {'bakery-rush': {'hana': ['scone', 'right'], 'omar': ['eclair', 'left'], 'pia': ['croissant', 'middle']},
 'spice-market': {'farid': ['stall-3', 'saffron'],
                  'gisela': ['stall-4', 'paprika'],
                  'ines': ['stall-2', 'cardamom'],
                  'joao': ['stall-1', 'cumin']},
 'missing-trophy': {'faye': ['hider'], 'gil': ['innocent'], 'hugo': ['taker']},
 'museum-night-rounds': {'ada': ['r23', 'maps'],
                         'bram': ['r21', 'coins'],
                         'cleo': ['r01', 'egypt'],
                         'dev': ['r22', 'glass'],
                         'esme': ['r00', 'armoury']},
 'platform-departures': {'kestrel': ['d0725', 'dunmore'],
                         'lark': ['d0755', 'brill'],
                         'merlin': ['d0710', 'corfe'],
                         'nightjar': ['d0740', 'ashby']},
 'rooftop-observatory': {'imogen': ['dobsonian', 'andromeda'],
                         'jasper': ['binoculars', 'moon'],
                         'kalani': ['refractor', 'saturn'],
                         'leto': ['reflector', 'orion']},
 'tea-room-rumours': {'maud': ['carrot'], 'nico': ['sponge'], 'opal': ['lemon'], 'percy': ['battenberg']},
 'harbour-regatta': {'albatross': ['p3', 'black'],
                     'bluefin': ['p5', 'green'],
                     'cormorant': ['p1', 'yellow'],
                     'driftwood': ['p4', 'red'],
                     'eddy': ['p2', 'white']},
 'cartographers-guild': {'rowan': ['archipelago', 'sextant', 'indigo'],
                         'sabine': ['highlands', 'theodolite', 'black'],
                         'teodor': ['desert', 'astrolabe', 'vermilion'],
                         'una': ['fjords', 'compass', 'sepia']},
 'ferrow-isle-ferry': {'ilsa': ['trickster', 'kayak'],
                       'jory': ['truthful', 'rowboat'],
                       'kerr': ['liar', 'ferry']}}

NEW_CASES = {'clockmakers-commission': {'ansel': ['polishing', 'oiler'],
                            'bettina': ['assembly', 'screwdriver'],
                            'cyrus': ['repair', 'tweezers'],
                            'delia': ['engraving', 'loupe']},
 'lake-ondine-lanterns': {'emeric': ['fourth', 'crane'],
                          'fenna': ['first', 'lotus'],
                          'gideon': ['third', 'moon'],
                          'hester': ['second', 'star']},
 'forged-folio': {'iris': ['north', 'herbal'],
                  'jonas': ['east', 'bestiary'],
                  'kasimir': ['south', 'chronicle'],
                  'leonie': ['west', 'psalter']},
 'night-train-vellmar': {'magnus': ['c3', 'trunk'],
                         'noor': ['c1', 'hatbox'],
                         'oswin': ['c4', 'valise'],
                         'petra': ['c2', 'cello']},
 'glasshouse-sabotage': {'rosalind': ['palm', 'lantern'],
                         'silas': ['orchid', 'head'],
                         'thea': ['cactus', 'red'],
                         'umar': ['fern', 'white']}}
CULPRIT = {'clockmakers-commission': 'bettina',
 'lake-ondine-lanterns': 'gideon',
 'forged-folio': 'jonas',
 'night-train-vellmar': 'oswin',
 'glasshouse-sabotage': 'silas'}

# Content hashes of what was already published. Changing an existing puzzle or
# case publishes a new version, so it must never happen by accident.
EXISTING_PUZZLE_HASHES = {'garden-party': '3393c0d8e94f00c66795eb82aa3d14be5b24373cd1f8397454c13c769adf0372',
 'midnight-race': 'a12e3dba350412740bbcb65d72ba16ee25ab26492976047a8c57ef7cb23e4169',
 'stolen-locket': '8f497f5efc7eea3f952e991552178bc1f37ac25e51e3f66c7f757022bd5af15f',
 'lighthouse-watch': '9b7f7a1a92d31ddcf5a3038bd97a1bd5b899999bf0d7c5d7c4b2710fb39b2bad'}
EXISTING_CASE_HASHES = {'wexcombe-sapphire': 'e9147840e307b7c3a76a5fd809906bb1e84b87311a0c319185cde3db33514998',
 'marlow-ledger': '1769dc799017446452247827d18d75cfe5981c1db000b002c49266e23e10a66b',
 'halvard-station': 'fcf38c73592b3a38d78b33ad09d8bff5d4eb869d02edd169ee9da2a0453a2534'}

PUZZLES = {p.slug: p for p in ARENA_PUZZLES}
CASES = {c.slug: c for c in DETECTIVE_CASES}


def _expected(rows: dict[str, list[str]]) -> dict[str, str]:
    answer = {row: row for row in rows}
    for row, members in rows.items():
        answer.update({m: row for m in members})
    return answer


def _case_formal(case: CaseContent) -> dict:
    return prepare(PuzzleContent(slug=case.puzzle_slug, title=case.title, summary=case.summary,
                                 instructions="Formal logic for a detective case.", difficulty=case.difficulty,
                                 puzzle_type=case.puzzle_type, definition=case.definition, kind="case")).formal


def _check_unique_and_minimal(formal: dict, expected: dict[str, str]) -> None:
    result = solve(formal)
    assert result.status is Status.UNIQUE and result.stats.exhaustive
    assert dict(result.solution.assignment) == expected
    assert verify_solution(parse_puzzle(formal), expected).valid
    assert brute_force_solutions(formal) == [expected]  # independent check
    for constraint in formal["constraints"]:
        reduced = {**formal, "constraints": [c for c in formal["constraints"] if c is not constraint]}
        assert solve(reduced).status is not Status.UNIQUE, f"clue {constraint['id']} is redundant"


# ------------------------------------------------------------------ puzzles


def test_existing_content_is_kept_unchanged():
    assert [p.slug for p in ARENA_PUZZLES[:4]] == list(EXISTING_PUZZLE_HASHES)
    assert {p.slug: prepare(p).content_hash for p in ARENA_PUZZLES[:4]} == EXISTING_PUZZLE_HASHES
    assert [c.slug for c in DETECTIVE_CASES[:3]] == list(EXISTING_CASE_HASHES)
    assert {c.slug: prepare(PuzzleContent(slug=c.puzzle_slug, title=c.title, summary=c.summary,
                                         instructions="Formal logic for a detective case.", difficulty=c.difficulty,
                                         puzzle_type=c.puzzle_type, definition=c.definition, kind="case")).content_hash
            for c in DETECTIVE_CASES[:3]} == EXISTING_CASE_HASHES


def test_ten_new_puzzles_with_unique_slugs_and_a_mix_of_formats():
    assert [p.slug for p in ARENA_PUZZLES[4:]] == list(NEW_PUZZLES)
    slugs = [p.slug for p in ARENA_PUZZLES] + [c.puzzle_slug for c in DETECTIVE_CASES]
    assert len(slugs) == len(set(slugs))
    new = [PUZZLES[s] for s in NEW_PUZZLES]
    assert {p.puzzle_type for p in new} == {"grid", "ordering", "truth"}
    assert all(sum(p.puzzle_type == t for p in new) >= 3 for t in ("grid", "ordering", "truth"))
    assert {p.difficulty for p in new} == {"easy", "medium", "hard"}
    assert len({p.title for p in ARENA_PUZZLES}) == len(ARENA_PUZZLES)


@pytest.mark.parametrize("slug", list(NEW_PUZZLES))
def test_new_puzzle_has_exactly_the_expected_solution(slug):
    content = PUZZLES[slug]
    formal = prepare(content).formal
    _check_unique_and_minimal(formal, _expected(NEW_PUZZLES[slug]))
    assert all(c.get("text") for c in content.definition["constraints"])  # every clue has player wording
    assert content.summary and content.instructions


# -------------------------------------------------------------------- cases


def test_five_new_cases_with_unique_slugs():
    assert [c.slug for c in DETECTIVE_CASES[3:]] == list(NEW_CASES)
    assert len({c.slug for c in DETECTIVE_CASES}) == len(DETECTIVE_CASES)
    assert {c.difficulty for c in DETECTIVE_CASES[3:]} == {"easy", "medium", "hard"}


@pytest.mark.parametrize("slug", list(NEW_CASES))
def test_new_case_is_consistent_and_names_the_expected_culprit(slug):
    case = CASES[slug]
    formal = _case_formal(case)
    validate_case(case, parse_puzzle(formal))  # schema, references, evidence for every fact
    expected = _expected(NEW_CASES[slug])
    _check_unique_and_minimal(formal, expected)

    culprit_rule = case.dossier["culprit"]
    culprit = expected[culprit_rule["entity"]]
    assert culprit == CULPRIT[slug]
    name = next(e["name"] for e in case.definition["categories"][0]["entities"] if e["id"] == culprit)
    assert case.dossier["epilogue"].startswith(name)
    # Nothing a player sees before accusing names the culprit as such.
    for public in (case.summary, case.dossier["premise"], culprit_rule["question"], culprit_rule["rule"]):
        assert name not in public and name.split()[0] not in public
    # Each suspect's statement (truth puzzles) matches the formal statement text.
    statements = {s["speaker"]: s["text"] for c in case.definition["constraints"] if c["type"] == "truth_count"
                  for s in c["statements"]}
    for suspect in case.dossier["suspects"]:
        if suspect["id"] in statements:
            assert suspect["statement"] == f'"{statements[suspect["id"]]}"'
