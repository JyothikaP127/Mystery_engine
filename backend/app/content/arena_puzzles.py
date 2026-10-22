"""Seed content for the Logic Puzzle Arena.

Three puzzles reuse the verified Phase 2 examples from ``solver.examples``;
"The Lighthouse Watch" is new. Every puzzle is solved again when seeded and
is published only if the solver proves it UNIQUE.
"""

from solver.examples import GARDEN_PARTY, MIDNIGHT_RACE, STOLEN_LOCKET

from app.services.publishing import PuzzleContent


def _cat(cid: str, name: str, names: list[str], ordered: bool = False) -> dict:
    return {"id": cid, "name": name, "ordered": ordered,
            "entities": [{"id": n.lower(), "name": n} for n in names]}


LIGHTHOUSE_WATCH = {
    "id": "lighthouse-watch",
    "title": "The Lighthouse Watch",
    "categories": [
        _cat("keeper", "Keeper", ["Ines", "Jonah", "Kit", "Lena"]),
        _cat("night", "Night", ["Monday", "Tuesday", "Wednesday", "Thursday"], ordered=True),
        _cat("lamp", "Lamp", ["Amber", "Blue", "Green", "White"]),
    ],
    "constraints": [
        {"id": "c1", "type": "offset", "a": "jonah", "b": "lena", "by": "night", "offset": 1,
         "text": "Lena kept watch the night after Jonah."},
        {"id": "c2", "type": "offset", "a": "blue", "b": "green", "by": "night", "offset": 1,
         "text": "The green lamp was lit the night after the blue lamp."},
        {"id": "c3", "type": "different", "a": "ines", "b": "white",
         "text": "Ines did not use the white lamp."},
        {"id": "c4", "type": "same", "a": "amber", "b": "thursday",
         "text": "The amber lamp burned on Thursday."},
        {"id": "c5", "type": "before", "a": "lena", "b": "ines", "by": "night",
         "text": "Lena's watch came before Ines's."},
        {"id": "c6", "type": "different", "a": "ines", "b": "thursday",
         "text": "Ines did not take the last watch."},
    ],
}

ARENA_PUZZLES: tuple[PuzzleContent, ...] = (
    PuzzleContent(
        slug="garden-party",
        title="The Garden Party",
        summary="Three guests, three pets, three drinks. Who brought what?",
        instructions=(
            "Each guest owns exactly one pet and is drinking exactly one drink, and no two guests share either. "
            "Use the clues to place every pet and drink with its guest."
        ),
        difficulty="easy",
        puzzle_type="grid",
        definition=GARDEN_PARTY,
    ),
    PuzzleContent(
        slug="midnight-race",
        title="The Midnight Race",
        summary="Four runners crossed the line. Work out the finishing order.",
        instructions=(
            "Each runner finished in exactly one place, first to fourth, with no ties. "
            "Place every runner using the clues."
        ),
        difficulty="medium",
        puzzle_type="ordering",
        definition=MIDNIGHT_RACE,
    ),
    PuzzleContent(
        slug="stolen-locket",
        title="The Stolen Locket",
        summary="A thief, a lookout, and a bystander. Only one of them is telling the truth.",
        instructions=(
            "Each suspect has exactly one role. Exactly one of the three statements is true; the other two are lies. "
            "Combine that with the remaining clue to assign every role."
        ),
        difficulty="medium",
        puzzle_type="truth",
        definition=STOLEN_LOCKET,
    ),
    PuzzleContent(
        slug="lighthouse-watch",
        title="The Lighthouse Watch",
        summary="Four keepers, four nights, four lamps. Reconstruct the watch rota.",
        instructions=(
            "Each keeper took exactly one night, Monday to Thursday, and lit exactly one lamp. "
            "No two keepers share a night or a lamp."
        ),
        difficulty="hard",
        puzzle_type="ordering",
        definition=LIGHTHOUSE_WATCH,
    ),
)
