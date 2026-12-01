"""A small game adopted from a local repository, for the Square's tests (FR-SIG1): its users already talk in several
places, as real games do, with nothing in Rihmasto yet.

The repository, committed on main:

- ``docs/evidence/reports.jsonl``: reports kept with every revision (a record's id repeats with a higher ``rev``);
  each says who found it (a player, a tester, or the build's own agent), its area, kind, date, status and the commit
  that fixed it: 4 records, 3 people found (2 open), 1 found by an agent;
- ``docs/playtests/2026-10-07-playtest-1.md``: a playtest note whose table has an Area and a Feedback column (2 rows);
- ``website/feedback.html``: a form a host keeps (``data-netlify``), which needs IT to reach Rihmasto;
- ``README.md``: a link to the game's Telegram group (IT names it) and its Discord server (no reader yet).

Generic names only: nothing here is a real project.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any
from unittest import mock

TITLE = "Lakeside Village"
NOT_RUN = {"verdict": "not measured", "reason": "not run in this test", "meaning": "", "runs": []}


def git(root: Path, *args: str, when: str = "2026-11-20T10:00:00+00:00") -> str:
    env = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when, "GIT_AUTHOR_NAME": "A Dev",
           "GIT_AUTHOR_EMAIL": "dev@example.invalid", "GIT_COMMITTER_NAME": "A Dev",
           "GIT_COMMITTER_EMAIL": "dev@example.invalid"}
    import os

    out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True,
                         env={**os.environ, **env})
    return out.stdout.strip()


def write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")


def reports(fix: str) -> str:
    rows = [
        {"id": "r1.boat-sinks", "rev": 1, "summary": "The boat sinks at the dock", "kind": "bug", "area": "boats",
         "found_at": "2026-11-18", "found_by": "player", "status": "open"},
        {"id": "r1.boat-sinks", "rev": 2, "summary": "The boat sinks at the dock when loaded", "kind": "bug",
         "area": "boats", "found_at": "2026-11-18", "found_by": "player", "status": "fixed", "fixed_commit": fix},
        {"id": "r2.map-too-dark", "rev": 1, "summary": "The map is too dark at night", "kind": "look",
         "area": "map", "found_at": "2026-11-19", "found_by": "tester", "status": "open"},
        {"id": "r3.dock-rope", "rev": 1, "summary": "The dock rope floats in the air", "kind": "look",
         "area": "boats", "found_at": "2026-11-21", "found_by": "player", "status": "open"},
        {"id": "r4.test-flaky", "rev": 1, "summary": "A test of the dock was flaky", "kind": "bug", "area": "boats",
         "found_at": "2026-11-21", "found_by": "agent", "status": "open"},
    ]
    return "\n".join(json.dumps(r) for r in rows) + "\n"


PLAYTEST = """# Playtest 1

| Area | Feedback | Notes |
|---|---|---|
| Navigation | "Could not find the old mill" | needs a compass |
| Fishing | "The rod feels slow" | |
"""
FORM = """<html><body><form name="game-feedback" method="POST" data-netlify="true">
<textarea name="report"></textarea></form></body></html>
"""
README = "# Lakeside Village\n\nTalk to us: https://t.me/lakeside_village_game and https://discord.gg/lakeside1\n"


def make_repo(root: Path) -> str:
    """The game's repository; returns the commit that fixed the sinking boat."""
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q", "-b", "main")
    write(root, {"game/boat.py": "SPEED = 2\n", "README.md": README})
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "The game", when="2026-11-17T10:00:00+00:00")
    write(root, {"game/boat.py": "SPEED = 2\nFLOATS = True\n"})
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "fix: the boat floats when loaded", when="2026-11-19T10:00:00+00:00")
    fix = git(root, "rev-parse", "HEAD")[:9]
    write(root, {"docs/evidence/reports.jsonl": reports(fix), "docs/playtests/2026-10-07-playtest-1.md": PLAYTEST,
                 "website/feedback.html": FORM})
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "Reports and playtest notes", when="2026-11-22T10:00:00+00:00")
    return fix


def adopted(case: Any, title: str = TITLE) -> Any:
    """The game, adopted once into the case's factory from a repository under case.tmp (a game profile)."""
    from kernel.adopt import adopt

    found = [p for p in case.factory.projects() if p.meta.get("title") == title]
    if found:
        return found[0]
    repo = case.tmp / ("sig-repo-" + title.lower().replace(" ", "-"))
    if not (repo / ".git").exists():
        case.fix_commit = make_repo(repo)
    with mock.patch("kernel.adopt.characterise", return_value=NOT_RUN):
        return adopt(case.factory, title, source=str(repo), intent="maintain", person="Aino Example",
                     persona="developer", profile="game")
