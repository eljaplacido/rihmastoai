"""Generic fixtures for development as it happens on every machine (FR-DEV3, FR-DEV4): registered machines, another
machine's home with a coding agent's sessions in a temp folder, an ssh that runs the probe right here against that
home (or does not answer), and the signed writes for the write-route and command inventories (tests/test_brief_ln.py,
tests/test_access.py). Nothing connects anywhere, reads the person's own home or runs a real ``ssh``.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))

from swarm_fixture import claude_session, now_utc  # noqa: E402

from kernel import devlive, machines  # noqa: E402

REMOTE_CWD = "/home/dev/src/shop"


def machine(factory: Any, name: str = "build-server", *, reach: str = "ssh", os_name: str = "linux",
            person: str = "Aino", persona: str = "it") -> dict[str, Any]:
    """A machine on the list (ssh machines get a generic address)."""
    fields = {"name": name, "reach": reach, "os": os_name}
    if reach == "ssh":
        fields["address"] = f"dev@{name}.example.com"
    elif reach == "https":
        fields["address"] = f"https://{name}.example.com"
    machines.add(factory, fields, person=person, persona=persona)
    devlive.clear_cache()
    return machines.get(factory, name)


def remote_home(root: Path, *, cwd: str = REMOTE_CWD, sid: str = "aaaa1111-2222-3333-4444-555566667777",
                minutes_ago: int = 2, pending_tool: bool = False, title: str = "Add the cart page",
                touched: str = "app/cart.py") -> Path:
    """Another machine's home: one Claude Code session working in ``cwd`` (a path of that machine) that edited
    ``touched`` (a path under ``cwd``)."""
    last = now_utc() - dt.timedelta(minutes=minutes_ago)
    folder = PurePosixPath(cwd)       # a path of that machine, as it writes it
    claude_session(root, folder, sid, started=last - dt.timedelta(minutes=30), last=last,  # type: ignore[arg-type]
                   touched=[folder / touched], title=title, pending_tool=pending_tool)  # type: ignore[list-item]
    return root


class ProbeHere:
    """An ssh runner that runs what Rihmasto sends (the probe on stdin) with this Python, in ``home`` as the other
    machine's home, and records each call."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.calls: list[dict[str, Any]] = []

    def __call__(self, cmd: list[str], stdin: bytes | None, timeout: float) -> tuple[int, bytes, bytes]:
        self.calls.append({"cmd": list(cmd), "stdin": stdin or b""})
        env = {k: v for k, v in os.environ.items() if k not in ("HOME", "USERPROFILE", "APPDATA")}
        env.update(HOME=str(self.home), USERPROFILE=str(self.home), APPDATA=str(self.home / "AppData"))
        got = subprocess.run([sys.executable, "-I", "-"], input=stdin or b"", capture_output=True, env=env,
                             timeout=timeout, cwd=str(self.home), check=False)
        return got.returncode, got.stdout, got.stderr


class Down:
    """An ssh runner for a machine that does not answer."""

    def __init__(self, err: bytes = b"ssh: connect to host build-server.example.com port 22: Connection refused",
                 code: int = 255) -> None:
        self.err, self.code, self.calls = err, code, 0

    def __call__(self, cmd: list[str], stdin: bytes | None, timeout: float) -> tuple[int, bytes, bytes]:
        self.calls += 1
        return self.code, b"", self.err


def event(at: str, kind: str = "session.started", *, session: str = "s-1", harness: str = "opencode",
          cwd: str | None = REMOTE_CWD, project: str | None = None, **what: Any) -> dict[str, Any]:
    """One dev-event/1 event as a relay or a tool sends it."""
    where = {k: v for k, v in (("cwd", cwd), ("project", project)) if v}
    eid = what.pop("eid", None) or f"{session}-{kind}-{at}".replace(" ", "")
    return {"v": 1, "id": eid, "at": at, "event": kind, "agent": {"harness": harness, "session": session}, "where": where,
            "what": what}


def lines(events: list[dict[str, Any]]) -> bytes:
    return b"".join(json.dumps(e).encode() + b"\n" for e in events)


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """The dev block's signed writes: turn reading on for an ssh machine, issue and revoke a relay token, import a
    reading, map a folder on the machine to the built project, forget the machine's reading, and an agent's own step
    reported for the project (rihma_dev_report's route)."""
    b = w["built"].pid
    machine(case.factory, "build-server", person="Aino", persona="it")
    at = now_utc().strftime("%Y-%m-%dT%H:%M:%SZ")      # development events are on the wall clock
    one = lines([event(at)]).decode()
    return [("post_devlive_reading", "POST", "/api/devlive/reading",
             lambda who, got: {"machine": "build-server", "on": True, "person": who, "persona": "it"}),
            ("post_devlive_token", "POST", "/api/devlive/tokens",
             lambda who, got: {"machine": "build-server", "projects": [b], "days": 30, "person": who,
                               "persona": "it"}),
            ("post_devlive_token_revoke", "POST", "/api/devlive/tokens/revoke",
             lambda who, got: {"id": (got.get("post_devlive_token") or {}).get("id", "DR-000000"), "person": who,
                               "persona": "it"}),
            ("post_devlive_import", "POST", "/api/devlive/import",
             lambda who, got: {"machine": "build-server", "lines": one, "person": who, "persona": "it"}),
            ("post_devlive_folder", "POST", f"/api/projects/{b}/devlive/folder",
             lambda who, got: {"machine": "build-server", "path": REMOTE_CWD, "person": who, "persona": "it"}),
            ("post_devlive_forget", "POST", "/api/devlive/forget",
             lambda who, got: {"machine": "build-server", "person": who, "persona": "it"}),
            ("post_devlive_report", "POST", f"/api/projects/{b}/devlive/report",      # into the buffer, no ledger
             lambda who, got: {"event": "test.ran", "summary": "suite ran", "harness": "opencode", "person": who,
                               "persona": "developer"})]


def cli_writes(pid: str, tmp: Path) -> dict[str, list[str]]:
    """`rihmasto devlive ...` signed commands, each with a persona the test's user may not be granted."""
    who = ["--person", "Mallory Example", "--persona", "it"]
    reading = tmp / "reading.jsonl"
    return {
        "devlive reading": ["devlive", "reading", "build-server", "--on", *who],
        "devlive token-new": ["devlive", "token-new", "build-server", *who],
        "devlive token-revoke": ["devlive", "token-revoke", "DR-000000", *who],
        "devlive import": ["devlive", "import", "build-server", str(reading), *who],
        "devlive map": ["devlive", "map", pid, "--machine", "build-server", "--folder", REMOTE_CWD, *who],
        "devlive forget": ["devlive", "forget", "build-server", *who],
    }


__all__ = ["REMOTE_CWD", "Down", "ProbeHere", "cli_writes", "event", "lines", "machine", "remote_home", "write_rows"]
