"""Generic fixtures for what is connected and what is needed (FR-CNX1): a project whose code comes from a machine
over ssh, a project folder with Rihmasto's hooks beside the person's own, and the signed writes for the write-route
inventories (tests/test_brief_ln.py). Everything lives in a temp folder; nothing reads the person's own home, runs
the real ``claude`` or ``gh``, or connects anywhere."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any
from unittest import mock

from kernel import connect_items, connect_needs, ide_connect


def origin_on_machine(project: Any, host: str = "build-box", path: str = "repos/tools") -> None:
    """Record the project's origin as an ssh address on a machine that is not in the list yet."""
    adopted = project.read("adopted.json", {}) or {}
    project.write("adopted.json", {**adopted, "origin": f"{host}:{path}"})


def connected_folder(project: Any, root: Path, *, person: str = "Aino") -> Path:
    """A project folder with the person's own hook and Rihmasto's live hooks, and the connect recorded, signed."""
    folder = root / f"{project.pid}-work"
    settings = folder / ".claude" / "settings.local.json"
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command",
                                                                             "command": "node mine.mjs"}]}]}}),
                        encoding="utf-8")
    ide_connect.add_live_hooks(folder, project)
    project.log("ide_connected", {"tool": "claude", "folder": str(folder), "mcp": "connected", "hook": "added",
                                  "live": list(ide_connect.LIVE_EVENTS), "level": "live", "person": person,
                                  "persona": "developer"})
    return folder


class FakeRun:
    """`claude mcp get/remove rihma`, recorded: the server is set until it is removed."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.there = True

    def __call__(self, argv, cwd=None, **_):
        self.calls.append(list(argv))
        if argv[1:3] == ["mcp", "remove"]:
            was, self.there = self.there, False
            return subprocess.CompletedProcess(argv, 0 if was else 1, "", "")
        return subprocess.CompletedProcess(argv, 0 if self.there else 1, "", "")


def quiet(case: Any, user_home: Path) -> None:
    """No real Cursor settings, gh or claude: the person's own home and tools stay out of the test."""
    case.enterContext(mock.patch.object(connect_items, "cursor_file",
                                        lambda home=None: user_home / ".cursor" / "mcp.json"))
    case.enterContext(mock.patch("kernel.connect_items.shutil.which", return_value=None))
    case.enterContext(mock.patch("kernel.connect_actions.shutil.which", return_value=None))
    case.enterContext(mock.patch.dict("os.environ", {"GITHUB_TOKEN": "", "GH_TOKEN": ""}))
    connect_needs.forget()
    case.addCleanup(connect_needs.forget)


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """The connect block's signed writes: register a machine for the built project (this computer's CI runner, by
    hand), test it, choose audit only for the project, and take the machine out of the list again."""
    b = w["built"].pid
    quiet(case, case.tmp / "person-home")
    return [("post_connect_machine", "POST", "/api/connect/machine",
             lambda who, got: {"project": b, "name": "build-box", "reach": "hand", "labels": "build-box-runner",
                               "person": who, "persona": "developer"}),
            ("post_connect_test", "POST", "/api/connect/test",
             lambda who, got: {"item": "machine:build-box", "person": who, "persona": "operations"}),
            ("put_connect_mode", "PUT", "/api/connect/mode",
             lambda who, got: {"project": b, "mode": "audit", "person": who, "persona": "it"}),
            ("post_connect_disconnect", "POST", "/api/connect/disconnect",
             lambda who, got: {"item": "machine:build-box", "reason": "moved", "person": who, "persona": "it"})]


__all__ = ["FakeRun", "connected_folder", "origin_on_machine", "quiet", "write_rows"]
