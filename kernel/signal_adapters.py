"""How each kind of signal source is read (FR-SIG1): every adapter gives the same record, so the Square counts, themes
and traces them alike.

A record: ``id`` (the source's own, so a trace finds it again), ``text`` (masked: kernel/incidents.py ``mask_text``
takes out e-mail addresses, numbers and keys), ``kind`` (bug, feel, look, request...), ``area`` (the part of the
product it is about, when the source says), ``who`` and ``voice`` (``person`` outside the build, or ``machine``),
``at`` (when it was said), ``status`` (``open``, ``fixed``, ``closed``, ``wontfix``, or None when the source keeps
none), ``fixed_commit``, ``url``, ``path`` and ``line`` (where it is kept) and ``recurs_of``.

- ``records_file``: a file of reports in the repository (JSON Lines or JSON); a record kept in several revisions
  counts once, at its latest; when the file says who found each, only those people found are signals (what the
  build found itself is Health's and Findings'), and the rest are counted as left out;
- ``playtest_notes``: the rows of the tables in playtest notes (an area and what was said);
- ``github_issues``: the repository's issues through the GitHub command line (``gh issue list``), with its own
  sign-in; nothing is read when it is not signed in, and that is said;
- ``rihmasto_feedback``: Rihmasto's own feedback loop (kernel/feedback_loop.py);
- ``inbox``: what a project's Telegram feedback chat and its doorbells pushed (kernel/signal_inbox.py);
- ``incidents``: Rihmasto's incidents on the project that are real, not set-up gaps (kernel/health_causes.py
  ``SETUP``): a check that failed for a real cause, a product that stopped answering; on Rihmasto's own project,
  its own errors too (a server error, a broken view, a failed job).

Reading only: an adapter never writes, anywhere.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from collections.abc import Callable
from typing import Any

from kernel import finding_state, work_structures
from kernel import signal_detect as sd
from kernel.incidents import mask_text

TEXT_KEYS = ("summary", "title", "text", "words", "message", "body", "description", "feedback", "note")
AREA_KEYS = ("area", "component", "module", "feature", "topic", "category", "where")
KIND_KEYS = ("kind", "type", "issue_type", "severity")
AT_KEYS = ("found_at", "reported_at", "created_at", "createdAt", "created", "opened_at", "at", "date", "timestamp")
STATUS_KEYS = ("status", "state")
DONE = {"fixed", "done", "closed", "resolved", "completed", "shipped", "verified", "learned", "live"}
WONT = {"wontfix", "won't fix", "wont_fix", "wont fix", "rejected", "invalid", "duplicate", "not_planned"}
# Rihmasto's own errors, said on Rihmasto's own row: they are about Rihmasto, whichever project they happened on.
OWN_KINDS = ("server_error", "view_broken", "view_empty", "job_failed", "job_lost", "action_failed",
             "automation_failed", "runner_failed", "agent_failed", "scan_degraded", "report", "refused")
PRODUCT_KINDS = ("product_not_running", "check_failed")
MAX_RECORDS = 5000
_CELL = re.compile(r"^\s*\|(.+)\|\s*$")
_PREFIX = re.compile(r"^\s*\[(?:embed|signal|insight) [^\]]{1,60}\]\s*")
_SEP = re.compile(r"^\s*\|?\s*:?-{3,}")


class SourceUnread(Exception):
    """A source that could not be read now, with why (said on its card, never a crash)."""


def status_of(value: Any) -> str | None:
    """A source's status word as the Square keeps it: fixed, closed, wontfix or open, None when it says none. Any
    word the Board puts in Done (supported, accepted, superseded...) is closed, so the Square and every other view
    count the same records open (kernel/finding_state.py, M-251)."""
    low = str(value or "").strip().lower()
    if not low:
        return None
    if low in WONT:
        return "wontfix"
    if low in DONE:
        return "fixed" if low in ("fixed", "resolved", "done", "learned", "shipped", "live", "verified") else "closed"
    if work_structures.column(low) == "done":
        return "closed"
    return "open" if finding_state.word_open(low) else "closed"   # open, new, triage, blocked, being fixed...


_SHA = re.compile(r"[0-9a-fA-F]{4,40}")


def commit_id(value: Any) -> str | None:
    """A commit id as a file names it (4 to 40 hex digits), else None: what a project's file says is never handed to
    git as anything but a commit (a value such as ``--output=...`` would be read as an option)."""
    s = str(value or "").strip()
    return s if _SHA.fullmatch(s) else None


def _first(o: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for k in keys:
        v = o.get(k)
        if v not in (None, "", [], {}):
            return v
    return None


def _when(v: Any) -> str | None:
    s = str(v or "").strip()
    m = re.match(r"(20\d\d-[01]\d-[0-3]\d)([T ][0-2]\d:[0-5]\d(:[0-5]\d)?)?", s)
    return (m.group(1) + (("T" + m.group(2)[1:]) if m.group(2) else "")) if m else None


def _area(o: dict[str, Any], area: Any) -> str | None:
    where = area if area is not None else _first(o, AREA_KEYS)
    if isinstance(where, dict):
        where = where.get("view") or where.get("route")
    return str(where)[:80] if where else None


def _or(given: Any, o: dict[str, Any], keys: tuple[str, ...]) -> Any:
    return given if given is not None else _first(o, keys)


def record(o: dict[str, Any], *, rid: Any, who: Any, path: str | None = None, line: int | None = None,
           url: str | None = None, area: Any = None, kind: Any = None, status: Any = None) -> dict[str, Any]:
    """A source's record in the one shape (see the module's docstring)."""
    said = _first(o, TEXT_KEYS) or "(no words)"
    recurs = o.get("recurs_of")
    return {"id": str(rid)[:120], "text": mask_text(str(said), 400),
            "kind": str(_or(kind, o, KIND_KEYS) or "")[:40] or None,
            "area": _area(o, area), "who": mask_text(str(who or ""), 60) or None,
            "voice": "unknown" if who is None else sd.voice(who), "at": _when(_first(o, AT_KEYS)),
            "status": status_of(_or(status, o, STATUS_KEYS)),
            "fixed_commit": commit_id(o.get("fixed_commit")),
            "url": url, "path": path, "line": line, "recurs_of": str(recurs)[:120] if recurs else None}


def _tree(project: Any) -> sd.Tree:
    t = sd.tree(project)
    if t is None:
        raise SourceUnread("the project has no repository Rihmasto can read")
    return t


def records_file(factory: Any, project: Any, src: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """A file of reports: (the signals, how many records were left out as found by the build itself)."""
    t = _tree(project)
    rel = src["where"]
    text = t.text(rel)
    if text is None:
        raise SourceUnread(f"{rel} is not in the project's code at {t.sha[:12]} any more")
    rows = sd.latest(sd.records_of(text, rel))
    key = src.get("who_key") or sd.who_key([o for _, o in rows])
    out, left = [], 0
    for n, o in rows:
        who = o.get(key) if key else None
        if key and sd.voice(who) != "person" and src.get("family") != "issues":
            left += 1
            continue
        rid = o.get("id") or o.get("number") or o.get("key") or f"L{n}"
        out.append(record(o, rid=rid, who=who if key else None, path=rel, line=n or None))
    return out[-MAX_RECORDS:], left


SAID_COLS = ("feedback", "said", "note", "problem", "issue", "comment", "quote", "what they")
AREA_COLS = ("area", "where", "topic", "part", "feature", "screen")
_BULLET = re.compile(r"^\s*[-*]\s+(.{15,})$")
_HEAD = re.compile(r"^#{1,4}\s+(.+)$")


def _note(rel: str, line: int, text: str, area: str | None, date: Any) -> dict[str, Any]:
    return {"id": f"{rel}#L{line}", "text": mask_text(text.replace("**", ""), 400),
            "area": (area or "").replace("**", "")[:80] or None, "kind": "playtest", "who": "playtest",
            "voice": "person", "at": date.group(1) if date else None, "status": None, "fixed_commit": None,
            "url": None, "path": rel, "line": line, "recurs_of": None}


def _columns(head: str) -> tuple[int | None, int | None]:
    """Which column says what was said and which its area, from a table's header."""
    cols = [c.strip().lower() for c in head.split("|")]
    said_at = next((n for n, c in enumerate(cols) if any(w in c for w in SAID_COLS)), None)
    return said_at, next((n for n, c in enumerate(cols) if c in AREA_COLS), None)


def _cell_at(cells: list[str], at: int | None) -> str | None:
    return cells[at] if at is not None and at < len(cells) and cells[at] else None


def _tables(lines: list[str], rel: str, date: Any) -> list[dict[str, Any]]:
    """Rows of the tables whose header names what was said (feedback, note, problem...)."""
    out, i = [], 0
    while i + 1 < len(lines):
        head = _CELL.match(lines[i])
        if not (head and _SEP.match(lines[i + 1])):
            i += 1
            continue
        said_at, area_at = _columns(head.group(1))
        i += 2
        while i < len(lines) and (cell := _CELL.match(lines[i])):
            cells = [c.strip() for c in cell.group(1).split("|")]
            said = _cell_at(cells, said_at)
            if said:
                out.append(_note(rel, i + 1, said, _cell_at(cells, area_at), date))
            i += 1
    return out


def note_rows(text: str, rel: str) -> list[dict[str, Any]]:
    """What a playtest note says: the rows of its tables that name what was said, and in a feedback note (its name
    says feedback) its bullet points under their heading; each with its line."""
    lines = text.splitlines()
    date = sd._DATE.search(rel)
    out = _tables(lines, rel, date)
    if out or "feedback" not in rel.lower().rsplit("/", 1)[-1]:
        return out
    heading = None
    for n, line in enumerate(lines, 1):
        h = _HEAD.match(line)
        if h:
            heading = h.group(1).strip()
            continue
        b = _BULLET.match(line)
        if b:
            out.append(_note(rel, n, b.group(1).strip(), heading, date))
    return out


def playtest_notes(factory: Any, project: Any, src: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    t = _tree(project)
    folders = src.get("folders") or [src["where"]]
    notes = [r for r in t.files if sd._PLAYTEST.search(r) and (r.rsplit("/", 1)[0] if "/" in r else "") in folders]
    return [row for rel, text in t.texts(notes).items() for row in note_rows(text, rel)], 0


Runner = Callable[[list[str]], tuple[int, str]]


def _gh(argv: list[str]) -> tuple[int, str]:
    if shutil.which("gh") is None:
        return 127, "the GitHub command line (gh) is not installed on this computer"
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=60, check=False, encoding="utf-8")
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, f"gh could not run ({type(exc).__name__})"
    return done.returncode, done.stdout if done.returncode == 0 else (done.stderr or done.stdout)[-400:]


RUNNER: dict[str, Runner] = {"gh": _gh}   # a test puts a fake gh here


def github_issues(factory: Any, project: Any, src: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """The repository's issues (not its pull requests), open and closed, through gh's own sign-in."""
    code, out = RUNNER["gh"](["gh", "issue", "list", "--repo", src["where"], "--state", "all", "--limit", "300",
                              "--json", "number,title,state,createdAt,closedAt,labels,author,url"])
    if code != 0:
        raise SourceUnread(f"gh could not read {src['where']}'s issues: {out.strip()[:300]} (sign in with gh auth "
                           "login on this computer, then read it again)")
    try:
        rows = json.loads(out or "[]")
    except json.JSONDecodeError:
        raise SourceUnread("gh answered something that is not a list of issues") from None
    recs = []
    for o in rows if isinstance(rows, list) else []:
        author = o.get("author") or {}
        who = "bot" if author.get("is_bot") else (author.get("login") or "someone")
        labels = [lab.get("name") for lab in o.get("labels") or [] if isinstance(lab, dict)]
        r = record(o, rid=f"#{o.get('number')}", who=who, url=o.get("url"), area=labels[0] if labels else None,
                   kind="issue", status="open" if str(o.get("state")).upper() == "OPEN" else "closed")
        r["voice"] = "machine" if who == "bot" else "person"
        recs.append(r)
    return recs, 0


def rihmasto_feedback(factory: Any, project: Any, src: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Rihmasto's own feedback loop: every report about Rihmasto, with its state and its fixing commit."""
    from kernel import feedback_loop

    out = []
    for it in feedback_loop.items(factory):
        r = record(it, rid=it["id"], who=it.get("person"), kind=it.get("kind"),
                   area=(it.get("where") or {}).get("view"), status=it.get("state"))
        r["fixed_commit"] = commit_id((it.get("fix") or {}).get("commit"))
        r["path"] = "heal/feedback.json"
        r["live"] = it.get("live") is True   # fixed and running here: said back where they look (FR-SIG1-AC-4)
        r["fixed_at"] = _when((it.get("fix") or {}).get("at")) if r["status"] == "fixed" else None
        out.append(r)
    return out, 0


def real_incident(doc: dict[str, Any], own: bool) -> bool:
    """Whether an incident is a signal: a product's real failure, or (on Rihmasto's own row) Rihmasto's own error. A
    set-up gap or judged noise (Health's ``SETUP`` causes) is not; nor a check that failed before Health named its
    cause (said as left out)."""
    from kernel.health_causes import SETUP

    kind = doc.get("kind")
    if own and kind in OWN_KINDS:
        return True
    if kind == "product_not_running":
        return True
    return kind == "check_failed" and bool(doc.get("cause")) and doc["cause"] not in SETUP


def incidents(factory: Any, project: Any, src: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    from kernel import incidents as kinc

    own = bool(src.get("own"))
    rows = kinc.incidents(factory, limit=10_000) if own else kinc.incidents(factory, pid=project.pid, limit=10_000)
    out, left = [], 0
    for d in rows:
        mine = d.get("project") == project.pid or (own and d.get("kind") in OWN_KINDS)
        if not mine:
            continue
        if not real_incident(d, own):
            left += 1
            continue
        first = (d.get("occurrences") or [{}])[0]
        r = record({"summary": d.get("summary") or d.get("kind"), "at": d.get("opened") or first.get("at")},
                   rid=d["id"], who="monitoring", kind=d.get("kind"), area=d.get("kind"), status=d.get("state"))
        r.update(voice="machine", path=f"heal/incidents/{d['id']}.json", count=int(d.get("count") or 1))
        out.append(r)
    return out, left


ADAPTERS: dict[str, Callable[[Any, Any, dict[str, Any]], tuple[list[dict[str, Any]], int]]] = {
    "records_file": records_file, "playtest_notes": playtest_notes, "github_issues": github_issues,
    "rihmasto_feedback": rihmasto_feedback, "incidents": incidents,
    # a project's feedback chat and doorbells, pushed to its inbox (kernel/signal_inbox.py, FR-SIG1-AC-15/16)
    "inbox": lambda factory, project, src: __import__("kernel.signal_inbox", fromlist=["read"]).read(factory, project,
                                                                                                    src),
}


def tryit(project: Any) -> list[dict[str, Any]]:
    """The reports testers filed in Rihmasto (Try it, a feedback chat): change cards an end user raised, kept by
    Rihmasto already, with their state."""
    from kernel.canon import Canon

    out = []
    for c in Canon(project).cards(state=None, kind="change"):
        pl = c.get("payload") or {}
        if pl.get("source") != "end_user" or pl.get("theme"):
            continue
        st = "open" if c.get("state") == "open" else ("fixed" if c.get("state") in ("decided", "done") else "closed")
        said = _PREFIX.sub("", str(pl.get("text") or c.get("title") or ""))   # "[embed E-001] ..." said plainly
        r = record({"summary": said, "at": c.get("created")}, rid=c["id"],
                   who=pl.get("person"), kind="report", status=st)
        r.update(path=f"canon/inbox/{c['id']}.json", card=c["id"], voice="person",
                 fixed_at=_when((c.get("decision") or {}).get("at")) if st == "fixed" else None)
        out.append(r)
    return out


__all__ = ["ADAPTERS", "OWN_KINDS", "RUNNER", "SourceUnread", "commit_id", "incidents", "note_rows", "real_incident",
           "record", "status_of", "tryit"]
