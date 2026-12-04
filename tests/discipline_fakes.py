"""A small game project kept in disciplines, for the discipline board's tests (FR-STA2).

Everything is invented in a temp folder: a git repository with Art/ (its HANDBOOK.md), Audio/, Scripts/, Design/GDD.md
and a Story/ folder last changed weeks ago; a tasks.json whose items say their discipline (discipline, team,
department) and what they need (needs, due); a NEEDS.md with an open and a met need; and an UPDATES.md feed with an
old Narrative line that asks a question waiting on Design. Nothing reads the person's own home or connects anywhere.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

from kernel.lanes import GIT_ID

TASKS = {"items": [
    {"code": "GAME-1", "title": "Rig v2 for the hero", "status": "doing", "discipline": "Engineering",
     "owner": "Eli"},
    {"code": "GAME-2", "title": "Hero walk cycle", "status": "todo", "discipline": "Art", "owner": "Aino",
     "needs": ["GAME-1"], "due": "2026-01-10"},
    {"code": "GAME-3", "title": "Jump sound", "status": "done", "team": "audio", "owner": "Sam"},
    {"code": "GAME-4", "title": "Level 1 blockout", "status": "review", "department": "Level design",
     "owner": "Dee"},
    {"code": "GAME-5", "title": "Pause menu layout", "status": "todo", "owner": "Uma"},
]}
NEEDS_MD = ("# Needs\n\n- [ ] Audio needs the footstep list from Design by 2099-01-10 (since 2026-11-20)\n"
            "- [x] Art needs the colour palette from Design\n- Nobody needs anything from nowhere\n")
UPDATES_MD = "# Updates\n\n- 2026-10-02 Narrative: is the villain's name final? waiting on Design\n"
HANDBOOK = "# Art handbook\n\nHow the art team works, its tools and what it hands to Animation.\n"
OLD = "2026-10-01T10:00:00+00:00"


def git(cwd: Path, *args: str, env: dict[str, str] | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          env={**os.environ, **(env or {})}).stdout.decode().strip()


def write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


def game_repo(path: Path) -> Path:
    """The game's repository: Story/ committed weeks ago, everything else now."""
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    write(path, {"Story/outline.md": "# Outline\n"})
    git(path, "add", "-A")
    git(path, *GIT_ID, "commit", "-q", "-m", "story", env={"GIT_AUTHOR_DATE": OLD, "GIT_COMMITTER_DATE": OLD})
    write(path, {"README.md": "# Lantern Keeper\n", "tasks.json": json.dumps(TASKS, indent=1),
                 "Art/HANDBOOK.md": HANDBOOK, "Art/characters/hero.txt": "hero\n", "Audio/sfx/jump.txt": "jump\n",
                 "Scripts/player.cs": "class Player {}\n", "Design/GDD.md": "# Game design\n",
                 "NEEDS.md": NEEDS_MD, "UPDATES.md": UPDATES_MD})
    git(path, "add", "-A")
    git(path, *GIT_ID, "commit", "-q", "-m", "the game")
    return path


def project(factory: Any, root: Path, title: str = "Lantern Keeper") -> tuple[Any, Path]:
    """The project adopted from the game's folder."""
    main = game_repo(root / "lantern")
    p = factory.new_project(title, mode="mixed", maturity="demo")
    p.update_meta(source_kind="adopted", upstream=str(main))
    p.write("adopted.json", {"source": str(main), "source_kind": "path", "default_branch": "main"})
    return p, main


__all__ = ["TASKS", "game_repo", "project"]
