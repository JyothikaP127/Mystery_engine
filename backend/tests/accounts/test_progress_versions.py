"""Progress stays tied to the exact published version it was made on.

Separate module: it publishes a new version of a seeded puzzle.
"""

import copy
import dataclasses

import pytest
from sqlalchemy.orm import Session

from app.content.arena_puzzles import ARENA_PUZZLES
from app.services.arena import clear_hint_cache
from app.services.publishing import upsert_and_publish
from tests.accounts.conftest import register

pytestmark = pytest.mark.integration

ORIGINAL = next(p for p in ARENA_PUZZLES if p.slug == "garden-party")


def test_a_new_version_starts_fresh_and_old_progress_is_kept_not_reinterpreted(browser, engine):
    acct = register(browser())
    url = "/api/me/arena/garden-party/progress"
    state = {"marks": {"cat|alice": {"value": "no", "source": "player"}}, "notes": "v1 notes"}
    assert acct.client.put(url, json={"version": 1, "revision": 0, "state": state}, headers=acct.h).status_code == 200

    changed = copy.deepcopy(ORIGINAL.definition)
    changed["constraints"][0]["text"] = "Alice sneezes near cats (reworded)."
    try:
        with Session(engine) as s:
            assert upsert_and_publish(s, dataclasses.replace(ORIGINAL, definition=changed)) == "new_version"
            s.commit()
        clear_hint_cache()
        assert acct.client.get("/api/arena/puzzles/garden-party").json()["version"] == 2

        # Version 1 progress cannot be loaded or saved as if it were version 2.
        old = acct.client.get(url, params={"version": 1})
        assert old.status_code == 409 and old.json()["error"]["details"] == {"current_version": 2}
        assert acct.client.put(url, json={"version": 1, "revision": 1, "state": state},
                               headers=acct.h).status_code == 409
        fresh = acct.client.get(url, params={"version": 2}).json()
        assert fresh["revision"] == 0 and fresh["state"] == {"marks": {}, "notes": ""}

        # The dashboard keeps the old row and says it is out of date.
        (item,) = acct.client.get("/api/me/progress").json()["arena"]
        assert item["version"] == 1 and item["current_version"] == 2 and item["is_current"] is False
    finally:
        with Session(engine) as s:
            upsert_and_publish(s, ORIGINAL)  # republish version 1 for any later module
            s.commit()
        clear_hint_cache()
