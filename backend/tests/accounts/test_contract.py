"""Keep the frontend's account fixtures in sync with the real response models."""

import json
from pathlib import Path

import pytest

from app.schemas.auth import SessionState
from app.schemas.progress import ArenaProgressOut, CaseProgressOut, Dashboard

FIXTURES = Path(__file__).resolve().parents[3] / "frontend" / "src" / "test" / "fixtures" / "account"


def load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name, model", [
    ("session.json", SessionState),
    ("arena-progress.json", ArenaProgressOut),
    ("case-progress-solved.json", CaseProgressOut),
    ("dashboard.json", Dashboard),
])
def test_fixture_matches_response_model(name, model):
    model.model_validate(load(name))


def test_fixtures_hold_no_secrets():
    for path in FIXTURES.glob("*.json"):
        text = path.read_text(encoding="utf-8")
        for marker in ("password", "argon2", "token_hash", "mystery_session"):
            assert marker not in text, (path.name, marker)
    assert load("session.json")["csrf_token"] == "c" * 64  # placeholder, not a real token
