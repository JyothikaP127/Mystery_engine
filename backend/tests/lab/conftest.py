"""Lab tests reuse the Arena database fixtures (disposable *_test database only)."""

import copy

from tests.arena.conftest import client, db_url, engine, fresh, seeded  # noqa: F401  (pytest fixtures)


def lab_content(definition: dict, *, slug: str, summary: str = "A test puzzle.",
                instructions: str = "Solve it.", puzzle_type: str = "grid") -> dict:
    """Turn a solver definition (constraints may carry text) into Lab draft content: one clue per constraint."""
    d = copy.deepcopy(definition)
    clues = []
    for c in d.get("constraints", []):
        text = c.pop("text", None) or f"Clue {c['id']}."
        if c.get("type") == "truth_count":
            for st in c["statements"]:
                st.setdefault("text", f"Statement {st['id']}.")
        clues.append({"id": f"clue-{c['id']}", "text": text, "constraints": [c]})
    return {
        "title": d.get("title") or slug, "slug": slug, "summary": summary, "instructions": instructions,
        "difficulty": "easy", "puzzle_type": puzzle_type, "categories": d["categories"], "clues": clues,
        **({"anchor": d["anchor"]} if d.get("anchor") else {}),
    }


def create(client, content: dict | None = None):
    r = client.post("/api/lab/drafts", json={"content": content} if content else {})
    assert r.status_code == 201, r.text
    body = r.json()
    return body["draft"], {"X-Lab-Token": body["token"]}
