"""The Board in a coding agent's session (FR-OBD1-AC-8): its open cards when a session starts, a rescan when it ends.

Rihmasto's live hooks (kernel/ide_connect.py, kernel/agent_hook_fast.py) run on a Claude Code session's events:

- at **SessionStart**, ``start_text`` gives the session a short block (about 1.5 KB) from the latest scan: the project
  and which folder or part the session works in, the cards In progress first, then the top of the Backlog (code,
  title, owner, source), the blocked ones with their reason, the scan's id and freshness, and the next step. Never
  scanned, it says so with "Scan this project". Not measured is never 0;
- at **SessionEnd**, ``end`` starts a rescan in a detached child process (``python -I kernel/board_hooks.py --home H
  --pid P --rescan --session S``), so the next Board shows what the session did. It is skipped while the latest scan
  is under ``RESCAN_MIN_S`` old or a scan is running (``scans/scan.lock``), and it is signed by the person who
  connected the live hooks (the project's last ``ide_connected`` record, its person and persona): no signer, no
  rescan, and the hook's last note says why. The child scans and records ``board_rescanned_by_hook``.

Both are a per-project setting (``board_hooks.json``: ``inject_on_start``, ``rescan_on_end``), on by default for
every project (``DEFAULTS``, the platform default); ``set_setting`` is signed and recorded as ``board_hooks_set``.
The last thing a hook did, or why it did nothing, is kept in ``board_hooks_last.json``. A hook never stands in an
agent's way: every failure here is caught by the caller.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

FILE = "board_hooks.json"
LAST = "board_hooks_last.json"
LOCK = "scans/scan.lock"
DEFAULTS = {"inject_on_start": True, "rescan_on_end": True}
RESCAN_MIN_S = 120
MAX_TEXT = 1500
SHOWN = {"in_progress": 6, "backlog": 5}


def setting(project: Any) -> dict[str, Any]:
    """The project's own setting, each value said with whether it is the platform default or its own."""
    got = project.read(FILE, {}) or {}
    got = got if isinstance(got, dict) else {}
    out: dict[str, Any] = {}
    for k, v in DEFAULTS.items():
        own = got.get(k)
        out[k] = own if isinstance(own, bool) else v
        out[k + "_from"] = "this project's own setting" if isinstance(own, bool) else "platform default"
    out["scope"] = "Project-specific (the platform default is on)"
    out["last"] = project.read(LAST, None)
    out["set_by"] = got.get("by")
    return out


def set_setting(project: Any, values: dict[str, Any], *, person: str, persona: str) -> dict[str, Any]:
    """Turn the start block or the end rescan on or off for this project; signed and ledgered."""
    from kernel.board_moves import _signed

    who = _signed(person, persona)
    got = project.read(FILE, {}) or {}
    got = dict(got) if isinstance(got, dict) else {}
    changed = {k: values[k] for k in DEFAULTS if k in values}
    if not changed or not all(isinstance(v, bool) for v in changed.values()):
        raise ValueError("say inject_on_start or rescan_on_end, each true or false")
    got.update(changed)
    got["by"] = {"person": who, "persona": persona, "at": project.factory.clock.stamp()}
    project.write(FILE, got)
    project.log("board_hooks_set", changed | {"person": who, "persona": persona})
    return setting(project)


def _note(project: Any, event: str, did: str, why: str = "") -> None:
    with contextlib.suppress(OSError):
        project.write(LAST, {"event": event, "did": did, "why": why, "at": project.factory.clock.stamp()})


# -- SessionStart ----------------------------------------------------------------------------------------------

def _where(cwd: str, doc: dict[str, Any]) -> str:
    here = os.path.normcase(os.path.abspath(cwd)) if cwd else ""
    best, label = "", ""
    for r in doc.get("roots") or []:
        path = os.path.normcase(os.path.abspath(str(r.get("path") or "")))
        if here and (here == path or here.startswith(path + os.sep)) and len(path) > len(best):
            best, label = path, str(r.get("label"))
    return f"you work in its folder {label}" if best else "your folder is not one the scan read"


def _row(c: dict[str, Any]) -> str:
    bits = [c.get("code") or "", str(c.get("title") or "")[:90]]
    more = [x for x in (c.get("owner"), (c.get("source") or {}).get("said")) if x]
    return "- " + " ".join(b for b in bits if b) + (f" ({', '.join(more)})" if more else "")


def _cards(project: Any, doc: dict[str, Any]) -> list[dict[str, Any]]:
    """The scan's open cards as the Board shows them (decided proposals, moves), without slower live reads."""
    from kernel import board_moves, scan_proposals

    shown, _ = scan_proposals.on_board(project, [c for c in doc.get("cards") or [] if not c.get("old")])
    return board_moves.apply(project, shown)


def _open_lines(cards: list[dict[str, Any]]) -> list[str]:
    """In progress and the top of the backlog, the blocked cards with their reason, or that nothing is open."""
    lines: list[str] = []
    for col, word in (("in_progress", "In progress"), ("backlog", "Backlog, top")):
        rows = [c for c in cards if c["column"] == col][:SHOWN[col]]
        if rows:
            lines += [f"{word}:", *(_row(c) for c in rows)]
    blocked = [c for c in cards if c.get("blocked") and c["column"] != "done"][:4]
    lines += [f"Blocked: {c.get('code') or ''} {c.get('title')}: {c.get('blocked_reason') or 'no reason said'}"
              for c in blocked]
    if not any(c["column"] in ("in_progress", "backlog") for c in cards):
        lines.append("No open card: the scan found no open work in its folders or sessions.")
    return lines


def start_text(project: Any, cwd: str = "") -> str:
    """The block a starting session reads: the open cards, the blocked ones, the scan behind them, the next step."""
    title = str(project.meta.get("title") or project.pid)
    doc = project_scan_doc(project)
    if not doc:
        return (f"Rihmasto: {title} was never scanned, so its open work is not known here (not measured). Next: Scan "
                "this project on its Overview (or ask Rihma to scan it), then its open cards reach every new session.")
    from kernel import project_scan

    conf = project_scan.summary(project, doc).get("confidence")
    lines = [f"Rihmasto board for {title} ({_where(cwd, doc)}). From {doc.get('id')}, {_age(doc.get('at'))}, "
             f"{conf} confidence.", *_open_lines(_cards(project, doc)),
             "Next: keep a to-do list (TodoWrite) so your work reaches the Board; it is rescanned when you end."]
    text = "\n".join(lines)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 1] + "…"


def project_scan_doc(project: Any) -> dict[str, Any]:
    from kernel import project_scan

    return project_scan.latest(project) or {}


def _age(at: Any) -> str:
    try:
        t = dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return "at an unknown time"
    hours = (dt.datetime.now(dt.UTC) - t).total_seconds() / 3600
    if hours < 1:
        return f"{int(hours * 60)} min ago"
    return f"{int(hours)} h ago" if hours < 48 else f"{int(hours / 24)} d ago"


# -- SessionEnd ------------------------------------------------------------------------------------------------

def signer(project: Any) -> tuple[str, str] | None:
    """The person and persona who connected the live hooks: the project's last ide_connected record."""
    from kernel.connect_items import records

    for rec in reversed(records(project, "ide_connected")):
        pay = rec["event"].get("payload") or {}
        if pay.get("person") and pay.get("persona"):
            return str(pay["person"]), str(pay["persona"])
    return None


def _recent(project: Any) -> bool:
    doc = project_scan_doc(project)
    try:
        t = dt.datetime.fromisoformat(str(doc.get("at")).replace("Z", "+00:00"))
    except ValueError:
        return False
    return (dt.datetime.now(dt.UTC) - t).total_seconds() < RESCAN_MIN_S


def _spawn(argv: list[str]) -> None:
    flags: dict[str, Any] = {}
    if os.name == "nt":
        flags["creationflags"] = 0x08000000 | 0x00000008   # CREATE_NO_WINDOW | DETACHED_PROCESS
    else:
        flags["start_new_session"] = True
    subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,  # noqa: S603
                     close_fds=True, **flags)


SPAWN: dict[str, Callable[[list[str]], None]] = {"run": _spawn}   # a test puts a fake here


def end(project: Any, payload: dict[str, Any]) -> dict[str, Any]:
    """Start the detached rescan when the setting, the debounce and a signer allow it; say why when not."""
    session = str(payload.get("session_id") or "")[:64]
    why = ("the rescan at session end is off for this project" if not setting(project)["rescan_on_end"] else
           "a scan is running" if project.path(LOCK).exists() else
           f"the latest scan is under {RESCAN_MIN_S} s old" if _recent(project) else "")
    who = signer(project) if not why else None
    if not why and who is None:
        why = "no one connected the live hooks with a name (Connect on the Overview), so no rescan is signed"
    if why:
        _note(project, "SessionEnd", "skipped", why)
        return {"spawned": False, "why": why}
    argv = [sys.executable, "-I", str(Path(__file__).resolve()), "--home", str(project.factory.home), "--pid",
            project.pid, "--rescan", "--session", session]
    SPAWN["run"](argv)
    _note(project, "SessionEnd", "rescan started", f"signed by {who[0]} as {who[1]}")   # type: ignore[index]
    return {"spawned": True, "argv": argv, "person": who[0], "persona": who[1]}   # type: ignore[index]


def rescan(home: str, pid: str, session: str = "") -> dict[str, Any]:
    """The child: scan the project signed by the hooks' signer, and record that a hook did it."""
    from kernel import project_scan
    from kernel.store import Factory

    project = Factory(home).project(pid)
    who = signer(project)
    if who is None:
        _note(project, "SessionEnd", "skipped", "no signer for the rescan")
        return {"scanned": False}
    lock = project.path(LOCK)
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(session or "hook", encoding="utf-8")
    try:
        got = project_scan.scan(project, person=who[0], persona=who[1])
    finally:
        lock.unlink(missing_ok=True)
    scan = (project_scan.latest(project) or {}).get("id")
    project.log("board_rescanned_by_hook", {"session": session, "scan": scan, "person": who[0], "persona": who[1]})
    _note(project, "SessionEnd", "rescanned", f"{scan} by the session-end hook")
    return {"scanned": True, "scan": scan, "said": got.get("said")}


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(prog="board_hooks")
    ap.add_argument("--home", required=True)
    ap.add_argument("--pid", required=True)
    ap.add_argument("--session", default="")
    ap.add_argument("--rescan", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.rescan:
            rescan(a.home, a.pid, a.session)
    except Exception as exc:  # noqa: BLE001 - a hook's child never fails loudly
        sys.stderr.write(f"rihmasto board hook: {type(exc).__name__}: {exc}"[:300] + "\n")
    return 0


__all__ = ["DEFAULTS", "RESCAN_MIN_S", "SPAWN", "end", "main", "rescan", "set_setting", "setting", "signer",
           "start_text"]

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    sys.exit(main())
