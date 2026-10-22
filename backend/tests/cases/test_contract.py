"""frontend/src/test/fixtures/cases/*.json must equal the real API responses.

Refresh a fixture after an intentional API change by saving the endpoint's
JSON over the file (see docs/detective-mysteries.md).
"""

import json
from pathlib import Path

import pytest

from app.schemas.cases import CaseDetail, CaseList

pytestmark = pytest.mark.integration

FIXTURES = Path(__file__).resolve().parents[3] / "frontend" / "src" / "test" / "fixtures" / "cases"


def load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_list_fixture_matches_the_api(client):
    fixture = load("list.json")
    CaseList.model_validate(fixture)
    assert client.get("/api/cases?limit=50").json() == fixture


@pytest.mark.parametrize("slug", ["wexcombe-sapphire", "halvard-station"])
def test_detail_fixtures_match_the_api(client, slug):
    fixture = load(f"{slug}.json")
    CaseDetail.model_validate(fixture)
    assert client.get(f"/api/cases/{slug}").json() == fixture
    assert "epilogue" not in json.dumps(fixture)
