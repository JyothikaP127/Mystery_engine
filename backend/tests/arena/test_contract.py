"""The frontend's test fixtures must match what the real API returns.

frontend/src/test/fixtures/arena/*.json are used as mocked API responses in
the Vitest suite. This test fails if the backend's responses drift from them,
so mocked frontend tests always reflect the real contract. To refresh a
fixture after an intentional API change, save the endpoint's JSON response
over the file (see docs/arena.md).
"""

import json
from pathlib import Path

import pytest

from app.schemas.arena import PuzzleDetail, PuzzleList

pytestmark = pytest.mark.integration

FIXTURES = Path(__file__).resolve().parents[3] / "frontend" / "src" / "test" / "fixtures" / "arena"


def load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_list_fixture_matches_the_api(client):
    fixture = load("list.json")
    PuzzleList.model_validate(fixture)
    assert client.get("/api/arena/puzzles?limit=50").json() == fixture


@pytest.mark.parametrize("slug", ["garden-party", "stolen-locket"])
def test_detail_fixtures_match_the_api(client, slug):
    fixture = load(f"{slug}.json")
    PuzzleDetail.model_validate(fixture)
    assert client.get(f"/api/arena/puzzles/{slug}").json() == fixture
