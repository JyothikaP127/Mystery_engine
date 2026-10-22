"""frontend/src/test/fixtures/lab/*.json were captured from the real Lab API
(on the disposable test database) and must still match its response models.
Ids and timestamps differ per run, so shapes are checked rather than values.
"""

import json
from pathlib import Path

import pytest

from app.schemas.arena import PuzzleDetail
from app.schemas.lab import DraftOut, GenerateResponse, LookupResponse, ValidationReport

FIXTURES = Path(__file__).resolve().parents[3] / "frontend" / "src" / "test" / "fixtures" / "lab"


def load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name, model", [
    ("draft.json", DraftOut),
    ("lookup.json", LookupResponse),
    ("preview.json", PuzzleDetail),
    ("generate.json", GenerateResponse),
    ("report-unique.json", ValidationReport),
    ("report-multiple.json", ValidationReport),
    ("report-inconsistent.json", ValidationReport),
    ("report-unverified.json", ValidationReport),
    ("report-invalid.json", ValidationReport),
])
def test_fixture_matches_response_model(name, model):
    model.model_validate(load(name))


def test_fixtures_cover_every_status():
    statuses = {load(f"report-{s}.json")["solver"]["status"] if load(f"report-{s}.json")["solver"] else "INVALID"
                for s in ("unique", "multiple", "inconsistent", "unverified", "invalid")}
    assert statuses == {"UNIQUE", "MULTIPLE", "INCONSISTENT", "UNVERIFIED", "INVALID"}
