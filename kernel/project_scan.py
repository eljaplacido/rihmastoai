"""Scan this project (FR-STA1, FB-0020): read the main folder and every part where they are, understand where the
project stands, and feed the Board with the work as it organically happens.

The owner (2026-11-30): "a simple button to scan the project, understand its status and feed the task board".
One signed scan reads, by rule and without writing a byte into any of the project's folders:

- **where the work happens**, per folder (kernel/project_origin.py: the main source, the working copy and every
  part): a git folder's commits per day over ``DAYS`` days, its last commit and what is not committed yet; a plain
  folder's files changed per day; read with git's optional locks off, so not even git's index is refreshed;
- **the project's own work structures** in each folder (kernel/work_structures.py): its items and epics with
  their codes, owners and statuses, a board it keeps outside git, CODEOWNERS, decisions and hand-overs, contracts,
  skills and hooks, a run's checkpoint, its delivery documents, and the item codes its branches carry;
- **the agents' own work** (kernel/session_work.py): the to-do lists of the Claude Code sessions that ran in the
  main folder or a part, and the next steps in their memory notes;
- **the project's mapped sources** as last read (kernel/native_sources.py): their tasks, and the findings still open
  (an approved or supported finding is done, not open work);
- **where it is delivered**: the CI and the deploy targets its files declare (AWS CDK, Terraform, CloudFormation,
  compose files, deployment notes ...).

The result is kept as ``scans/SCAN-n.json`` in Rihmasto's own records of the project (the last ``KEEP``), with the
**cards** of the organic board (kernel/organic_board.py), what is **missing** that a project like it should have
(each with how to get it), and the scan's **confidence**: high under a day old, medium under a week, low beyond,
none when never scanned (the owner's status-spine rule). The ledger records ``project_scanned`` with who scanned
and the counts. A confidential project is scanned the same way: no model is called, ever.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import time
from pathlib import Path
from typing import Any

from kernel import finding_state, origin_ahead, plan_age, project_origin, scan_recent, session_work, work_structures
from kernel.agentobs.feeds import _when
from kernel.canon import DecisionRefused
from kernel.origin_files import Tree
from kernel.people import PERSONAS, is_person
from kernel.scan_activity import DAYS, RECENT, activity  # noqa: F401  (DAYS: the window, said here too)
from kernel.work_structures import plural as n

OLD_DAYS = 45            # a work list nobody changed for this long may be an old plan
SESSIONS_HOME = "RIHMA_SESSIONS_HOME"   # where the agents' session folders are, when not the person's own home (a test)
KEEP = 10
DIR = "scans"
MAX_CARDS = 3000
SOURCE_WORDS = {"own": "the project's own work list", "own_source": "a source Rihmasto reads for the project",
                "session_todo": "a Claude Code session's to-do list", "agent_memory": "an agent's memory note",
                "checkpoint": "a run's checkpoint"}


# -- confidence ------------------------------------------------------------------------------------------------

_at = _when    # a record's time, aware (one reader, kernel/agentobs/feeds.py)


def confidence(stamp: Any, now: dt.datetime) -> str:
    """How fresh something is: high under a day old, medium under a week, low beyond, none when never."""
    t = _at(stamp)
    if t is None:
        return "none"
    age = (now - t).total_seconds()
    return "high" if age < 86400 else "medium" if age < 7 * 86400 else "low"


# -- cards -----------------------------------------------------------------------------------------------------

def _cid(*parts: Any) -> str:
    return hashlib.sha1("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12]


def _card(kind: str, title: str, column: str, *, root: str, path: str | None = None, line: int | None = None,
          at: Any = None, now: dt.datetime, **more: Any) -> dict[str, Any]:
    code = str(more.pop("code", "") or "")
    return {"id": f"{kind}-{_cid(kind, root, path, code, title)}", "code": code, "title": title[:240],
            "column": column, "source": {"kind": kind, "said": SOURCE_WORDS.get(kind, kind), "root": root,
                                         "path": path, "line": line},
            "part": root, "at": at, "confidence": confidence(at, now), **more}


def _mtime(root: str, rel: str | None) -> str | None:
    try:
        return dt.datetime.fromtimestamp((Path(root) / rel).stat().st_mtime, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ") \
            if rel else None
    except OSError:
        return None


def run_complete(found: dict[str, Any]) -> str | None:
    """When the folder's own run says every phase is complete: the words a card without a status of its own says."""
    cp = found.get("checkpoint") or {}
    phases = cp.get("phases") or []
    if phases and all(str(p.get("status")).lower() in ("complete", "completed", "done", "passed") for p in phases):
        return f"done per the run's checkpoint ({len(phases)} phases complete; not checked by Rihmasto)"
    return None


def _own_card(folder: dict[str, Any], it: dict[str, Any], at: str | None, codes: dict[str, list[str]],
              ran: str | None, now: dt.datetime, old: str | None = None) -> dict[str, Any]:
    code = it.get("code") or ""
    status, col = it.get("status") or "", it["column"]
    if ran and not status:
        status, col = ran, "done"
    return _card("own", it["title"] or code, col, root=folder["label"], path=it["path"], line=it.get("line"), at=at,
                 now=now, code=code, status=status, owner=it.get("owner") or "", epic=it.get("epic") or "",
                 blocked=it.get("blocked", False), blocked_reason=it.get("blocked_reason"),
                 criteria=it.get("criteria") or 0, item_kind=it.get("kind"),
                 branches=codes.get(code.upper(), [])[:4] if code else [], old=bool(old), old_why=old)


def _own_cards(folder: dict[str, Any], found: dict[str, Any], codes: dict[str, list[str]],
               now: dt.datetime, files: list[str] | None = None) -> list[dict[str, Any]]:
    """The folder's own items as cards: their file's time is their freshness (a mirror's: its last commit); a list
    that may be an old plan says why (kernel/plan_age.py)."""
    times: dict[str, str | None] = {}
    ran = run_complete(found)
    for it in found.get("items") or []:
        if it["path"] not in times:
            times[it["path"]] = _mtime(folder["path"], it["path"]) or folder.get("last_at")
    old = plan_age.judged(folder, found, files or [], now, times)
    return [_own_card(folder, it, times[it["path"]], codes, ran, now, old.get(it["path"]))
            for it in found.get("items") or []]


def _session_cards(work: dict[str, Any], now: dt.datetime) -> list[dict[str, Any]]:
    out = [_card("session_todo", t["title"], "in_progress" if t["status"] == "in_progress" else "backlog",
                 root=t.get("folder") or "main", path=t.get("path"), at=t.get("at"), now=now, status=t["status"],
                 session=t.get("session")) for t in work.get("todos") or []]
    out += [_card("agent_memory", s["title"], "backlog", root=s.get("folder") or "main", path=s.get("path"),
                  line=s.get("line"), at=s.get("at"), now=now, status="next step") for s in work.get("steps") or []]
    return out


def _native_task(t: dict[str, Any], at: Any, now: dt.datetime) -> dict[str, Any]:
    status = str(t.get("status") or ("done" if t.get("done") else "open"))
    col = "done" if t.get("done") else work_structures.column(status)
    return _card("own_source", str(t.get("title") or t.get("ref") or "task"), col, root="main", path=t.get("path"),
                 line=t.get("line"), at=at, now=now, code=str(t.get("ref") or ""), status=status)


def _native_finding(f: dict[str, Any], at: Any, now: dt.datetime) -> dict[str, Any] | None:
    """An open finding as a Backlog card; an approved, supported or fixed one is not open work (None)."""
    status = str(f.get("status") or finding_state.NO_STATUS)
    if not finding_state.is_open(f):
        return None
    sev = str(f.get("severity") or "")
    return _card("own_source", str(f.get("title") or f.get("id") or "finding"), "backlog", root="main",
                 path=f.get("path"), line=f.get("line"), at=at, now=now, code=str(f.get("id") or "")[:40],
                 status=status, item_kind="finding", severity=sev, blocked=sev.lower() in ("critical", "blocker", "p0"))


def _native_cards(project: Any, now: dt.datetime) -> list[dict[str, Any]]:
    """The tasks and open findings of the sources Rihmasto reads for the project, as last read."""
    from kernel import native_sources

    try:
        last = (native_sources.latest_read(project) if native_sources.applies(project) else None) or {}
    except (OSError, ValueError):
        last = {}
    tasks = [_native_task(t, last.get("at"), now) for t in last.get("tasks") or []]
    found = (_native_finding(f, last.get("at"), now) for f in last.get("findings") or [])
    return tasks + [c for c in found if c] + [_closed_finding(f, now) for f in scan_recent.closed_lately(
        project, last, now, DAYS)]


def _closed_finding(f: dict[str, Any], now: dt.datetime) -> dict[str, Any]:
    """A finding closed within the scan's window: recent work, in Done with its own word and when it closed."""
    return _card("own_source", str(f.get("title") or f.get("id") or "finding"), "done", root="main",
                 path=f.get("path"), line=f.get("line"), at=f["closed_at"], now=now, code=str(f.get("id") or "")[:40],
                 status=str(f.get("status")), item_kind="finding", severity=str(f.get("severity") or ""))


def _dedupe(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One card per title (the organic board's rule), the project's own word first; a code keeps two apart."""
    seen: set[str] = set()
    out = []
    for c in cards:
        key = (c.get("code") or "").upper() + "|" + re.sub(r"\W+", " ", c["title"].lower()).strip()
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out[:MAX_CARDS]


# -- what is missing -------------------------------------------------------------------------------------------

NO_FOLDER = "add the folder the project lives in (Overview, What this project is made of)"


def missing(scan: dict[str, Any]) -> list[dict[str, str]]:
    """What a project with folders should have and this one does not, each with how to get it."""
    s = scan["structure"]
    out = []
    if not scan["roots"]:
        return [{"key": "folders", "what": "no folder to read", "how": NO_FOLDER}]
    if not s["items"] and not s["boards"]:
        out.append({"key": "work", "what": "no work list of its own (no backlog, task list or board)",
                    "how": "keep the open work in a task list beside the code (TASKS.md or a backlog file), or "
                           "name the board it is kept on in a skill or the README; the next scan puts it on the Board"})
    if not s["owners"]:
        out.append({"key": "owners", "what": "no owners (no CODEOWNERS and no owner on any item)",
                    "how": "add a CODEOWNERS file, or an owner field on the items"})
    if not s["decisions"]:
        out.append({"key": "decisions", "what": "no decisions log or hand-over notes",
                    "how": "keep decisions with ids (D-0001) in docs/decisions.md and hand-overs in docs/handover/"})
    if not scan["deploy"]:
        out.append({"key": "deploy", "what": "no deploy target declared in its files",
                    "how": "add the infrastructure as code (CDK, Terraform, Bicep, compose) or a DEPLOY.md"})
    return out + _sessions_said(scan["sessions"])


def _sessions_said(s: dict[str, Any]) -> list[dict[str, str]]:
    """No session found, or session folders read that gave no to-do and no next step: which, and why."""
    why = "; ".join(f"{r.get('cwd')}: {r.get('why')}" for r in s.get("read") or [])[:600]
    if not s.get("found"):
        return [{"key": "sessions", "what": "no coding-agent session found in its folders",
                 "how": (f"read {why}. " if why else "") + "Work on it with Claude Code or Cursor in its folder; "
                        "Connect it on the Overview"}]
    if s.get("todos") or s.get("steps"):
        return []
    return [{"key": "session_work", "what": "no open to-do or next step in its agents' sessions",
             "how": f"read {why}. An agent's TodoWrite list or a memory note's Next or Pending lines reach the "
                    "Board on the next scan"}]


# -- the scan --------------------------------------------------------------------------------------------------

def _signed(person: str, persona: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a scan is started by a named person")
    if persona not in PERSONAS:
        raise ValueError(f"persona must be one of {', '.join(PERSONAS)}")


# A folder's structure that counts only when it says something (a CODEOWNERS file, a decision id, a skill ...).
KEPT_WHEN = {"owners": ("codeowners", "team_folders"), "decisions": ("ids", "handover_count"),
             "agent": ("skills", "hooks", "rules")}


def _merge(structure: dict[str, Any], label: str, found: dict[str, Any]) -> None:
    """One folder's work structures added to the project's, each said with the folder it is in."""
    structure["items"] += len(found.get("items") or [])
    for key in ("epics", "sources", "boards"):
        structure[key] += [x | {"root": label} for x in found.get(key) or []]
    for key, signs in KEPT_WHEN.items():
        part = found.get(key) or {}
        if any(part.get(k) for k in signs):
            structure[key].append(part | {"root": label})
    structure["contracts"] += [{"path": p, "root": label} for p in found.get("contracts") or []]
    if found.get("checkpoint"):
        structure["checkpoints"].append(found["checkpoint"] | {"root": label})
    if found.get("docs"):
        structure["docs"].append({"root": label, "files": found["docs"]})


def _blank_structure() -> dict[str, Any]:
    return {"items": 0, "epics": [], "sources": [], "boards": [], "owners": [], "decisions": [], "contracts": [],
            "agent": [], "checkpoints": [], "docs": []}


def _steps(folders: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from kernel import progress as kprogress

    return [kprogress.group("read", "Reading the folders",
                            [kprogress.step(f"root:{i}", f"{f['label']}: {f['path']}") for i, f in enumerate(folders)]),
            kprogress.group("agents", "Reading the agents' sessions",
                            [kprogress.step("sessions", "to-dos and memory")]),
            kprogress.group("keep", "Keeping the scan", [kprogress.step("keep", "the cards and what is missing")])]


def _inside(folder: dict[str, Any], folders: list[dict[str, Any]]) -> list[str]:
    """The other folders kept inside this one (a part inside the main folder), relative, read on their own."""
    top = Path(folder["path"]).resolve()
    out = []
    for f in folders:
        if f is folder:
            continue
        try:
            rel = Path(f["path"]).resolve().relative_to(top)
        except (ValueError, OSError):
            continue
        if str(rel) not in (".", ""):
            out.append(rel.as_posix())
    return out


def _root(folder: dict[str, Any], now: dt.datetime, structure: dict[str, Any],
          cards: list[dict[str, Any]], folders: list[dict[str, Any]]) -> dict[str, Any]:
    act = activity(folder, now)
    row = {k: folder.get(k) for k in ("label", "path", "role", "kind", "here", "machine")} | {"activity": act}
    if folder.get("here"):
        tree = Tree(Path(folder["path"]), rev=folder.get("rev"))
        found = work_structures.detect(folder["path"], tree=tree, exclude=_inside(folder, folders))
        folder = folder | {"last_at": act.get("last_at")}
        codes = work_structures.branch_codes(folder["path"]) if folder.get("kind") == "git" else {}
        _merge(structure, folder["label"], found)
        mine = _own_cards(folder, found, codes, now, tree.files)
        cards.extend(mine)
        row["structures"] = {"items": len(found.get("items") or []), "files": found.get("files"),
                             "boards": len(found.get("boards") or []), "truncated": bool(found.get("truncated"))}
        row["branch_codes"] = len(codes)
    return row


def _mirror_folder(mir: dict[str, Any] | None) -> list[dict[str, Any]]:
    """No folder of the project is on this computer: Rihmasto's own mirror of its source, at its revision."""
    if not mir or not mir.get("rev"):
        return []
    return [{"path": mir["path"], "label": "main (Rihmasto's copy)", "role": "mirror", "here": True, "kind": "git",
             "rev": mir["rev"]}]


def readable(project: Any) -> list[dict[str, Any]]:
    """The folders a scan reads: the project's own folders on this computer (a clone behind its fetched origin read at
    the origin's head, kernel/origin_ahead.py), else Rihmasto's mirror of its source."""
    here = origin_ahead.folders(project, [f for f in project_origin.folders(project) if f["here"]])[0]
    return here or _mirror_folder(project_origin.mirror(project))


def _read_folders(folders: list[dict[str, Any]], now: dt.datetime, rep: Any) -> tuple[list[Any], dict[str, Any],
                                                                                      list[dict[str, Any]]]:
    structure, roots = _blank_structure(), []
    cards: list[dict[str, Any]] = []
    for i, folder in enumerate(folders):
        rep.start(f"root:{i}", f"Reading {folder['label']}")
        roots.append(_root(folder, now, structure, cards, folders))
        rep.done(f"root:{i}", {"cards": len(cards)})
    return roots, structure, cards


def _swarm_kept(project: Any, home: Path | None) -> set[str]:
    """The sessions of the folder that holds the project which the swarm keeps (they touched its files)."""
    from kernel import agent_sessions

    try:
        rows = agent_sessions.sessions(project, home=home, fresh=True)["sessions"]
    except (OSError, ValueError, KeyError):
        return set()
    return {str(r["transcript"]) for r in rows if r.get("match") == "parent" and r.get("transcript")}


def _found(where: dict[str, Any], tool: str) -> list[dict[str, Any]]:
    return ((where.get("sessions") or {}).get(tool) or {}).get("found") or []


def _sessions_row(work: dict[str, Any], cursor: int) -> dict[str, Any]:
    """What the agents' sessions gave: folders with a session read, sessions, to-dos, next steps and why per folder."""
    return {"found": sum(1 for r in work.get("read") or [] if r["sessions"]), "sessions_read": work["sessions_read"],
            "todos": len(work["todos"]), "steps": len(work["steps"]), "cursor": cursor, "read": work.get("read")}


def _doc(project: Any, who: dict[str, str], where: dict[str, Any], roots: list[Any], structure: dict[str, Any],
         cards: list[dict[str, Any]], claude: list[dict[str, Any]], work: dict[str, Any]) -> dict[str, Any]:
    """The scan as it is kept: everything read, the cards, what is missing."""
    doc = {"at": project.factory.clock.stamp(), "by": who, "roots": roots, "structure": structure, "cards": cards,
           "counts": {c: sum(1 for x in cards if x["column"] == c and not x.get("old"))
                      for c in work_structures.COLUMNS},
           "old": sum(1 for x in cards if x.get("old")),
           "by_source": _tally(cards, lambda c: c["source"]["kind"]),
           "deploy": [_deploy_row(d) for d in where.get("deploy") or []],
           "ci": [_ci_row(c) for c in where.get("ci") or []],
           "origin": {k: v for k, v in where["origin"].items() if k in ("kind", "url", "slug", "host") and v},
           "sessions": _sessions_row(work, len(_found(where, "cursor")))}
    doc["missing"] = missing(doc)
    return doc


def scan(project: Any, *, person: str, persona: str, progress: Any = None, home: Path | None = None) -> dict[str, Any]:
    """Scan the project's folders and agents by rule, keep the result and record who scanned. Writes only into
    Rihmasto's own records of the project (scans/ and the ledger)."""
    from kernel import progress as kprogress

    _signed(person, persona)
    home = home or (Path(os.environ[SESSIONS_HOME]) if os.environ.get(SESSIONS_HOME) else None)
    started = time.monotonic()
    now = project.factory.clock.now()
    where = project_origin.resolve(project, home=home, files=True, sessions=True)
    where["folders"], fetched = origin_ahead.folders(project, where["folders"])
    where["folders"] = where["folders"] or _mirror_folder(where.get("mirror"))
    rep = progress if progress is not None else kprogress.SILENT
    rep.plan(_steps(where["folders"]))
    roots, structure, cards = _read_folders(where["folders"], now, rep)
    rep.start("sessions", "Reading the agents' to-dos and memory")
    claude = [r for r in _found(where, "claude_code") if r.get("match") in ("same", "inside", "parent")]
    work = session_work.read(claude, keep=_swarm_kept(project, home))
    cards = _dedupe(cards + _session_cards(work, now) + _native_cards(project, now))
    rep.done("sessions", {"todos": len(work["todos"]), "steps": len(work["steps"])})
    rep.start("keep", "Keeping the scan")
    doc = _doc(project, {"person": person.strip(), "persona": persona}, where, roots, structure, cards, claude, work)
    doc["took_s"], doc["fetched"] = round(time.monotonic() - started, 2), fetched
    kept = _keep(project, doc)
    rep.done("keep", {"cards": len(cards)})
    project.log("project_scanned", {"scan": kept["id"], "person": person.strip(), "persona": persona,
                                    "folders": len(roots), "cards": len(cards), "counts": kept["counts"],
                                    "missing": [m["key"] for m in kept["missing"]], "took_s": kept["took_s"]})
    rep.finish("done", result={"cards": len(cards), "folders": len(roots)})
    return summary(project, kept)


def _tally(rows: list[dict[str, Any]], key: Any) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        k = str(key(r) or "")
        out[k] = out.get(k, 0) + 1
    return out


def _deploy_row(d: dict[str, Any]) -> dict[str, Any]:
    keys = ("kind", "label", "paths", "count", "dirs", "detail", "folder")
    return {k: d.get(k) for k in keys if d.get(k) is not None}


def _ci_row(c: dict[str, Any]) -> dict[str, Any]:
    return {"kind": c.get("kind"), "label": c.get("label"), "folder": c.get("folder"),
            "files": [w.get("file") for w in c.get("workflows") or []][:10] or c.get("files") or []}


# -- keeping and reading scans ---------------------------------------------------------------------------------

def _numbers(project: Any) -> list[int]:
    d = project.path(DIR)
    try:
        return sorted(int(m.group(1)) for p in d.iterdir() if (m := re.fullmatch(r"SCAN-(\d+)\.json", p.name)))
    except OSError:
        return []


def _keep(project: Any, doc: dict[str, Any]) -> dict[str, Any]:
    from kernel.store import write_json

    nums = _numbers(project)
    n = (nums[-1] + 1) if nums else 1
    doc = {"id": f"SCAN-{n:04d}", **doc}
    write_json(project.path(DIR, f"SCAN-{n:04d}.json"), doc)
    for old in nums[: max(0, len(nums) + 1 - KEEP)]:
        try:
            project.path(DIR, f"SCAN-{old:04d}.json").unlink()
        except OSError:
            pass
    return doc


def latest(project: Any) -> dict[str, Any] | None:
    """The newest scan kept for the project, or None when it was never scanned."""
    from kernel.store import read_json

    nums = _numbers(project)
    if not nums:
        return None
    path = project.path(DIR, f"SCAN-{nums[-1]:04d}.json")
    try:
        key = (str(path), path.stat().st_mtime_ns)
        if key not in _read:
            if len(_read) > 64:
                _read.clear()
            _read[key] = read_json(path, None)
    except (OSError, ValueError):
        return None
    doc = _read[key]
    return doc if isinstance(doc, dict) else None


_read: dict[tuple[str, int], Any] = {}     # scans read, by file and its time: the scorecard reads them on every page


def summary(project: Any, doc: dict[str, Any] | None = None) -> dict[str, Any]:
    """The scan without its cards: what the status card and Ask Rihma read."""
    doc = doc if doc is not None else latest(project)
    now = project.factory.clock.now()
    if doc is None:
        return {"scanned": False, "confidence": "none", "said": "Never scanned: Scan this project reads its "
                "folders and agents where they are and puts the work on the Board."}
    read = [r for r in doc.get("roots") or [] if (r.get("activity") or {}).get("here")]
    out = {k: v for k, v in doc.items() if k != "cards"} | {     # a scan that read no folder is no picture at all
        "scanned": True, "confidence": confidence(doc.get("at"), now) if read else "nothing"}
    out["said"] = said(out) + (" " + out["fetched"] if out.get("fetched") else "")    # read from the origin
    return out


def said(s: dict[str, Any]) -> str:
    c = s.get("counts") or {}
    active = [r for r in s.get("roots") or [] if (r.get("activity") or {}).get("recent")]
    parts = [f"{n(len(s.get('roots') or []), 'folder')} read, {len(active)} active in the last {RECENT} days",
             f"{n(sum(c.values()), 'card')}: {c.get('backlog', 0)} backlog, {c.get('in_progress', 0)} in progress, "
             f"{c.get('review', 0)} in review, {c.get('done', 0)} done"]
    if s.get("old"):
        parts.append(f"{n(s['old'], 'more card')} may be an old plan, left out")
    deploy = sorted({d.get("label") for d in s.get("deploy") or [] if d.get("label")})
    parts.append("deploys to " + ", ".join(deploy) if deploy else "no deploy target declared")
    if s.get("missing"):
        parts.append("missing: " + "; ".join(m["what"] for m in s["missing"][:3]))
    return "Scanned " + str(s.get("at") or "")[:16].replace("T", " ") + " UTC: " + ". ".join(parts) + "."


__all__ = ["activity", "confidence", "latest", "missing", "said", "scan", "summary"]
