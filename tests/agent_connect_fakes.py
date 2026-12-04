"""The swarm's controls in the completeness tables (FR-SWM2): tests/test_brief_ln.py's signed writes and
tests/test_access.py's signed commands. Generic projects and invented sessions only.

- ``write_rows(case, w)``: pause a Claude Code session and let it carry on, resume an ended one headless (a stand-in
  ``claude`` on the PATH, the console's quiet runner: nothing runs), re-run a check's record on the built project. An
  adopted project "Agents" is made for the session, its folder under the test's own; the person's home is a stand-in
  (``RIHMA_AGENTS_HOME``);
- ``cli_writes(pid, tmp)``: each signed ``rihmasto swarm`` command, refused for a person not granted the persona.
"""

from __future__ import annotations

import datetime as dt
import os
from pathlib import Path
from typing import Any
from unittest import mock

SID = "5e55100a-0000-4000-8000-00000000000a"
LANE = "claude-code:" + SID[:8]


def _stand_ins(case: Any) -> tuple[Path, Path]:
    """The person's stand-in home and a folder with a stand-in ``claude`` (never run: the console's runner is
    quiet), both on the environment for the rest of the test."""
    home, bin_dir = case.tmp / "agents-home", case.tmp / "agents-bin"
    (home / ".claude" / "projects").mkdir(parents=True, exist_ok=True)
    bin_dir.mkdir(parents=True, exist_ok=True)
    (bin_dir / "claude.cmd").write_text("@echo off\r\n", encoding="utf-8")
    (bin_dir / "claude").write_text("#!/bin/sh\n", encoding="utf-8")
    os.chmod(bin_dir / "claude", 0o755)
    patcher = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(home),
                                           "PATH": str(bin_dir) + os.pathsep + os.environ.get("PATH", "")})
    patcher.start()
    case.addCleanup(patcher.stop)
    return home, bin_dir


def _agents_project(case: Any, home: Path) -> Any:
    """An adopted project whose folder had a Claude Code session two hours ago (ended)."""
    from swarm_fixture import claude_session

    from kernel import agent_sessions, project_origin

    folder = case.tmp / "agents-work"
    folder.mkdir(parents=True, exist_ok=True)
    p = case.factory.new_project("Agents")
    p.update_meta(source_kind="adopted", upstream=str(folder))
    p.write("adopted.json", {"source": str(folder), "source_kind": "path"})
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    claude_session(home, folder, SID, started=now - dt.timedelta(hours=3), last=now - dt.timedelta(hours=2))
    agent_sessions.clear_cache()
    project_origin.clear_cache()
    return p


def _check_record(b: Any) -> str:
    """A check enabled on the built project (``sbom``) and one run of it recorded: its record's id."""
    from kernel import run_events
    from kernel.checks import store as cstore

    cstore.enable(b, "sbom", person="Aino Example", persona="developer", every="1d")
    b.log("check_ran", {"check": "sbom", "outcome": "passed", "person": "Aino Example", "persona": "developer"})
    return str(run_events.events(b, kinds=("check_ran",))[-1]["id"])


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    home, bin_dir = _stand_ins(case)
    p = _agents_project(case, home).pid
    b = w["built"].pid
    mark = _check_record(w["built"])

    def dev(who: str, got: dict[str, Any]) -> dict[str, Any]:
        return {"lane": LANE, "person": who, "persona": "developer"}

    def resume(who: str, got: dict[str, Any]) -> dict[str, Any]:
        # another area's environment patch may have ended since (it restores what it saw), and the connect rows
        # say no tool is installed (tests/connect_fakes.py): the stand-ins again, the stand-in claude found
        from kernel import session_resume

        os.environ["RIHMA_AGENTS_HOME"] = str(home)
        if session_resume.FIND is not _found:
            patcher = mock.patch.object(session_resume, "FIND", _found)
            patcher.start()
            case.addCleanup(patcher.stop)
        return dev(who, got) | {"text": "run the tests again"}

    def _found(name: str) -> str | None:
        stand_in = bin_dir / ("claude.cmd" if os.name == "nt" else "claude")
        return str(stand_in) if name == "claude" else None

    return [("post_swarm_pause", "POST", f"/api/projects/{p}/swarm/pause",
             lambda who, got: dev(who, got) | {"reason": "wait for the review"}),
            ("post_swarm_unpause", "POST", f"/api/projects/{p}/swarm/unpause", dev),
            ("post_swarm_resume", "POST", f"/api/projects/{p}/swarm/resume", resume),
            ("post_swarm_rerun", "POST", f"/api/projects/{b}/swarm/rerun",
             lambda who, got: {"lane": "checks", "mark": mark, "person": who, "persona": "developer"})]


def cli_writes(pid: str, tmp: Path) -> dict[str, list[str]]:
    """Each signed ``rihmasto swarm`` command; the access test refuses every one before it acts."""
    who = ["--person", "Mallory Example", "--persona", "developer"]
    return {"swarm pause": ["swarm", "pause", pid, LANE, "--reason", "wait", *who],
            "swarm unpause": ["swarm", "unpause", pid, LANE, *who],
            "swarm resume": ["swarm", "resume", pid, LANE, "--text", "carry on", *who],
            "swarm rerun": ["swarm", "rerun", pid, "checks", *who]}


__all__ = ["LANE", "SID", "cli_writes", "write_rows"]
