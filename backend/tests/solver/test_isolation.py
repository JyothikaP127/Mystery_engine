"""The solver must stay independent of the web app, database, and AI code."""

import ast
import subprocess
import sys
from pathlib import Path

SOLVER_DIR = Path(__file__).resolve().parents[2] / "solver"
FORBIDDEN = {"fastapi", "starlette", "sqlalchemy", "alembic", "psycopg", "app", "anthropic", "openai", "uvicorn"}


def test_importing_solver_loads_no_web_or_database_modules():
    code = (
        "import sys, solver\n"
        "from solver.examples import GARDEN_PARTY\n"
        "solver.solve(GARDEN_PARTY)\n"
        f"bad = sorted(m for m in sys.modules if m.split('.')[0] in {sorted(FORBIDDEN)!r})\n"
        "print(','.join(bad))\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], cwd=SOLVER_DIR.parent, capture_output=True, text=True, check=True
    )
    assert out.stdout.strip() == ""


def test_solver_source_never_imports_forbidden_packages_or_runs_code():
    for path in SOLVER_DIR.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots = {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                roots = {(node.module or "").split(".")[0]}
            else:
                roots = set()
            assert not roots & FORBIDDEN, f"{path.name} imports {roots & FORBIDDEN}"
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"eval", "exec", "compile", "__import__"}, path.name
