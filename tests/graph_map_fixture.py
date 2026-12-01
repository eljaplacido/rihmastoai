"""Projects for the organic map's tests (FR-GRV2): a game-shaped project that holds more than Rihmasto's own records.

``rich(case)``: a project with an intake and a plan (questions, requirements and their criteria), whose own records
were read as a repository would give them: its areas (``areas.json``: a data area holding the game's rules, a busy
scripts area with nothing captured, docs, tests and the CI folder), its own rules and findings (``native_read.json``:
three rules in two files, two of them naming one test file; one open finding and one fixed), and its latest
assessment (``assessments/AS-1.json``: one failed check with evidence in the CI folder, one passed). Generic names,
written here: nothing is copied from any real project.

``stub(case)``: a project with nothing of Rihmasto's own but its request, whose code has three areas: only the
starter records.
"""

from __future__ import annotations

from typing import Any

from factory_fakes import model

from kernel.canon import Canon
from kernel.intake import intake
from kernel.spec import make_spec

IDEA = "Our team keeps losing track of who borrowed the drills and laptops."

AREAS = {
    "measured": True, "revision": "a" * 40, "by": "rule (kernel/areas.py), no model", "split": ["apps", "apps/game"],
    "areas": [
        {"area": "apps/game/data", "files": 12, "bytes": 4000, "types": [], "assets": {}},
        {"area": "apps/game/scripts", "files": 30, "bytes": 9000, "types": [], "assets": {}},
        {"area": "docs", "files": 5, "bytes": 2000, "types": [], "assets": {}},
        {"area": "tests", "files": 4, "bytes": 1000, "types": [], "assets": {}},
        {"area": ".github", "files": 2, "bytes": 500, "types": [], "assets": {}},
    ],
    "activity": {"measured": True, "commits": 40, "basis": "the git history (40 commits)",
                 "windows": {"7": [], "30": [
                     {"area": "apps/game/scripts", "commits": 23, "files": 40, "added": 900, "removed": 100},
                     {"area": "apps/game/data", "commits": 4, "files": 6, "added": 120, "removed": 3},
                     {"area": "docs", "commits": 2, "files": 2, "added": 30, "removed": 1}]},
                 "recent": [], "authors": {"7": [], "30": []}},
    "documents": [{"path": "docs/design.md", "area": "docs", "title": "Game design"}],
    "at": "2026-11-20T10:00:00Z",
}
FORD_TEST = "res://tests/laws/ford_test.gd (the ford's own test; headless)"
NATIVE = {
    "at": "2026-11-20T10:00:00Z", "revision": "a" * 40, "why": "asked", "sources": {}, "tasks": [], "results": [],
    "by": {"rule": "kernel/native_sources.py"},
    "requirements": [
        {"ref": "ford.cross", "title": "A traveller crosses the ford only at low water", "statement": "",
         "criteria": [], "tests": [FORD_TEST], "status": None, "path": "apps/game/data/laws/ford.json", "line": 3,
         "source": "SRC-1"},
        {"ref": "ford.wade", "title": "Wading slows the traveller by half", "statement": "", "criteria": [],
         "tests": [FORD_TEST], "status": None, "path": "apps/game/data/laws/ford.json", "line": 9, "source": "SRC-1"},
        {"ref": "bow.draw", "title": "A bow is drawn before it is loosed", "statement": "", "criteria": [],
         "tests": [], "status": None, "path": "apps/game/data/laws/bow.json", "line": 2, "source": "SRC-1"},
    ],
    "findings": [
        {"id": "bug.ford.splash", "title": "The splash plays twice at the ford", "status": "open", "severity": "not said",
         "where": None, "path": "docs/issues.jsonl", "line": 4, "source": "SRC-2"},
        {"id": "bug.bow.string", "title": "The bow string clipped", "status": "fixed", "severity": "not said",
         "where": None, "path": "docs/issues.jsonl", "line": 5, "source": "SRC-2"},
    ],
}
ASSESSMENT = {
    "schema": 1, "id": "AS-1", "at": "2026-11-21T09:00:00Z", "checks": [
        {"key": "cicd.pinned_actions", "perspective": "cicd", "title": "Every action is pinned to a commit",
         "verdict": "failed", "severity": "medium", "summary": "2 of 2 actions by a tag",
         "evidence": [{"file": ".github/workflows/ci.yml", "line": 12, "text": "uses: actions/checkout@v4"}]},
        {"key": "secrets.none", "perspective": "it_security", "title": "No secrets in the files",
         "verdict": "passed", "severity": "high", "summary": "nothing found", "evidence": []},
    ],
}


def rich(case: Any, title: str = "Trail game") -> Any:
    """A project with Rihmasto's records and the context a repository gives (module docstring)."""
    p = case.new(mode="mixed", title=title)
    intake(p, IDEA, model=model(), requested_by="Aino")
    Canon(p).answer("Q-001", "the team lead approves", person="Aino", persona="business_owner")
    make_spec(p, model=model())
    p.write("areas.json", AREAS)
    p.write("native_read.json", NATIVE)
    p.write("assessments/AS-1.json", ASSESSMENT)
    return p


def stub(case: Any, title: str = "Stock levels service") -> Any:
    """A project whose code has three areas and whose records are only its starter ones."""
    p = case.new(mode="mixed", title=title)
    p.write("areas.json", {**AREAS, "areas": AREAS["areas"][:3],
                           "activity": {**AREAS["activity"], "windows": {"7": [], "30": []}}})
    return p
