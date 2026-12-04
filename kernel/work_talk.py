"""A project's own questions log and updates feed, read by rule in one of its folders (FR-STA1-AC-16, AC-22).

Teams keep the questions that hold work up, and the updates that say where it stands, in their own files. The scan
reads them where they are (nothing is written to the repository) and says, for every open question, whom it waits
on, and the updates newest first:

- **JSON and JSON lines**: a file whose name says questions, open_questions, asks, updates, status_updates, feed,
  news or heartbeats, and a board export (the files kernel/work_structures.py opens) whose top-level keys are those;
- **Markdown**: QUESTIONS.md, OPEN_QUESTIONS.md, questions/*.md and docs/questions*.md (table rows with a Waiting
  on, Owner, Asked of or To column, check-box lines, and bullets that ask), UPDATES.md, the "## Updates" section of
  STATUS.md, and updates/YYYY-MM-DD*.md (dated headings and dated bullets).

A question is ``{id, text, status: open|answered, waiting_on, waiting_kind, asked_by, asked_at, answered_at, refs,
path, line}``. Whom it waits on comes from its own fields (to, waiting_on, asked_of, owner, assignee, for), a
"waiting on X", "@x" or "-> X" in its words, or a table column; otherwise it is None, said "not said" and never
guessed. ``waiting_kind`` is person, persona (one of Rihmasto's personas), agent (a coding agent: Claude Code,
Codex, Cursor, "the agent") or unknown. An answered question is never counted open. An update is
``{at, by, text (240 characters at most), refs, path, line}``. ``on_board`` groups a scan's open questions by whom
they wait on for the Board and Ask Rihma; no log and no feed found is not measured, with how to add one, never 0.
"""

from __future__ import annotations

import json
import re
from pathlib import PurePosixPath
from typing import Any

from kernel.people import PERSONAS
from kernel.work_structures import (
    CODE,
    ITEM_FILES,
    MAX_FILES_READ,
    MAX_LINES,
    Source,
    _first,
    _line_of,
    _skipped,
    _text,
    _words,
)

MAX_QUESTIONS = 500
MAX_UPDATES = 300
TEXT = 240
Q_KEYS = ("questions", "open_questions", "asks")
U_KEYS = ("updates", "status_updates", "feed", "news", "heartbeats")
TALK_NAME = re.compile(r"question|(?:^|[^a-z])asks?(?:[^a-z]|$)|update|feed(?!back)|news|heartbeat", re.I)
Q_NAME = re.compile(r"question|(?:^|[^a-z])asks?(?:[^a-z]|$)", re.I)
U_NAME = re.compile(r"update|feed(?!back)|news|heartbeat", re.I)
Q_MD = re.compile(r"(^|/)(open_)?questions\.md$|(^|/)questions/[^/]+\.md$|(^|/)docs/questions[^/]*\.md$", re.I)
U_MD = re.compile(r"(^|/)updates\.md$|(^|/)updates/\d{4}-\d{2}-\d{2}[^/]*\.md$", re.I)
ANSWERED = {"answered", "closed", "resolved", "done", "decided", "complete", "completed", "wontfix", "cancelled"}
AGENT_WORDS = re.compile(r"^(?:the |an |a )?(?:coding )?agents?$|\b(?:claude(?: code)?|codex|cursor|copilot|opencode|"
                         r"gemini|devin|aider)\b", re.I)
PERSONA_WORDS = {p.replace("_", " "): p for p in PERSONAS} | {"po": "product_owner", "product": "product_owner",
                                                               "dev": "developer", "devs": "developer",
                                                               "developers": "developer", "ops": "operations",
                                                               "architect": "ai_architect", "it admin": "it"}
WAIT = re.compile(r"(?:waiting (?:on|for)|asked of|blocked on)\s+(@?[\w.'-]+(?: [A-Z][\w'-]+| code)?)|"
                  r"(?:->|→)\s*(@?[\w.'-]+(?: [A-Z][\w'-]+| code)?)|(?:^|\s)@([\w.-]{2,40})", re.I)
DATE = re.compile(r"(\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?Z?)?)")
DATED = re.compile(r"^\s*(?:[-*+]\s+)?\**(\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2})?)\**\s*(?:\(([^)]{1,40})\))?\s*"
                   r"[-–—:]?\s*(?:(@?[A-Z][\w.-]{1,30}):\s+)?(.+)$")
CHECK = re.compile(r"^\s*[-*+]\s+\[( |x|X|~|-|/)\]\s+(.+?)\s*$")
BULLET = re.compile(r"^\s*[-*+]\s+(.+?)\s*$")
COLS = {"text": ("question", "text", "ask", "asks", "what"), "waiting_on": ("waiting on", "waiting for", "owner",
        "asked of", "to", "assignee", "who", "for"), "status": ("status", "state"), "asked_by": ("asked by", "from",
        "by", "author"), "asked_at": ("asked", "asked at", "date", "when", "raised"), "id": ("id", "#", "code", "ref")}


# -- whom a question waits on ----------------------------------------------------------------------------------

def resolve(who: Any) -> tuple[str | None, str]:
    """(the name as said, its kind: person, persona, agent or unknown); (None, "unknown") when nothing is said."""
    name = " ".join(str(who or "").replace("`", "").split()).strip(" .,;:()[]")[:60]
    if not name or name.lower() in ("-", "n/a", "none", "tbd", "?", "unknown", "nobody"):
        return None, "unknown"
    bare = name.lstrip("@").lower()
    if AGENT_WORDS.search(bare):
        return name, "agent"
    if bare in PERSONA_WORDS or bare.replace("-", " ") in PERSONA_WORDS or bare.rstrip("s") in PERSONA_WORDS:
        return name, "persona"
    return name, "person"


def _waits_in(text: str) -> str | None:
    m = WAIT.search(text or "")
    return next((g for g in m.groups() if g), None) if m else None


def _refs(text: str, more: Any = None) -> list[str]:
    got = CODE.findall(text or "") + [str(x) for x in (more if isinstance(more, list) else []) if isinstance(x, str)]
    return sorted(set(got))[:12]


def question(text: str, path: str, line: int | None, *, waiting: Any = None, status: Any = "", asked_by: Any = "",
             asked_at: Any = None, answered_at: Any = None, qid: Any = "", refs: Any = None) -> dict[str, Any]:
    word = str(status or "").strip().lower()
    answered = word in ANSWERED or bool(answered_at)
    name, kind = resolve(waiting if waiting not in (None, "") else _waits_in(text))
    return {"id": _words(qid, 40) or f"{path}:{line or 0}", "text": _words(text, TEXT),
            "status": "answered" if answered else "open", "waiting_on": name, "waiting_kind": kind,
            "asked_by": _words(asked_by, 60), "asked_at": _words(asked_at, 30) or None,
            "answered_at": _words(answered_at, 30) or None, "refs": _refs(text, refs), "path": path, "line": line}


def update(text: str, path: str, line: int | None, *, at: Any = None, by: Any = "", refs: Any = None) -> dict[str, Any]:
    return {"at": _words(at, 30) or None, "by": _words(by, 60), "text": _words(text, TEXT), "refs": _refs(text, refs),
            "path": path, "line": line}


# -- JSON ------------------------------------------------------------------------------------------------------

def _q_rec(r: dict[str, Any], rel: str, text: str) -> dict[str, Any] | None:
    body = _first(r, "question", "text", "title", "q", "ask", "body", "summary")
    if not body:
        return None
    qid = _first(r, "id", "code", "key")
    return question(str(body), rel, _line_of(text, str(qid) if qid else str(body)[:40]),
                    waiting=_words(_first(r, "waiting_on", "to", "asked_of", "owner", "assignee", "for",
                                          "waiting_for"), 60),
                    status=_first(r, "status", "state") or ("answered" if r.get("answer") else ""),
                    asked_by=_first(r, "asked_by", "by", "from", "author"),
                    asked_at=_first(r, "asked_at", "at", "created_at", "created", "date"),
                    answered_at=_first(r, "answered_at", "resolved_at", "closed_at"), qid=qid, refs=r.get("refs"))


def _u_rec(r: dict[str, Any], rel: str, text: str) -> dict[str, Any] | None:
    body = _first(r, "text", "update", "message", "summary", "title", "body", "note")
    if not body:
        return None
    return update(str(body), rel, _line_of(text, str(body)[:40]), at=_first(r, "at", "date", "created_at", "time",
                                                                              "when", "ts"),
                  by=_first(r, "by", "author", "from", "who", "agent"), refs=r.get("refs"))


def _kind_of_name(rel: str) -> str | None:
    name = PurePosixPath(rel).name.lower()
    if Q_NAME.search(name):
        return "questions"
    return "updates" if U_NAME.search(name) else None


def _jsonl_lists(rel: str, text: str) -> list[tuple[str, list[Any]]]:
    kind = _kind_of_name(rel)
    if not kind:
        return []
    rows = []
    for raw in text.splitlines()[:MAX_LINES]:
        try:
            rows.append(json.loads(raw))
        except ValueError:
            continue
    return [(kind, rows)]


def _json_lists(rel: str, text: str) -> list[tuple[str, list[Any]]]:
    if rel.lower().endswith(".jsonl"):
        return _jsonl_lists(rel, text)
    try:
        doc = json.loads(text)
    except ValueError:
        return []
    if isinstance(doc, dict):
        return [("questions" if k.lower() in Q_KEYS else "updates", v) for k, v in doc.items()
                if isinstance(v, list) and k.lower() in Q_KEYS + U_KEYS]
    kind = _kind_of_name(rel)
    return [(kind, doc)] if isinstance(doc, list) and kind else []


def _json(root: Source, rel: str, out: dict[str, list[dict[str, Any]]]) -> None:
    text = _text(root, rel)
    if not text:
        return
    for kind, rows in _json_lists(rel, text):
        read = _q_rec if kind == "questions" else _u_rec
        out[kind].extend(x for x in (read(r, rel, text) for r in rows if isinstance(r, dict)) if x)


# -- Markdown --------------------------------------------------------------------------------------------------

def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _header(cells: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for i, c in enumerate(cells):
        low = re.sub(r"[*_`]", "", c).strip().lower()
        for key, names in COLS.items():
            if low in names and key not in out:
                out[key] = i
    return out if "text" in out else {}


def _cell_val(cells: list[str], head: dict[str, int], key: str) -> str:
    return cells[head[key]] if key in head and head[key] < len(cells) else ""


def _md_questions(rel: str, text: str, out: list[dict[str, Any]]) -> None:
    head: dict[str, int] = {}
    for i, line in enumerate(text.splitlines()[:MAX_LINES], 1):
        if line.lstrip().startswith("|"):
            cells = _cells(line)
            if not head:
                head = _header(cells)
                continue
            if set("".join(cells)) <= set("-: "):
                continue
            val = _cell_val(cells, head, "text")
            if val:
                out.append(question(val, rel, i, waiting=_cell_val(cells, head, "waiting_on") or None,
                                    status=_cell_val(cells, head, "status"),
                                    asked_by=_cell_val(cells, head, "asked_by"),
                                    asked_at=_cell_val(cells, head, "asked_at"), qid=_cell_val(cells, head, "id")))
            continue
        head = {}
        box = CHECK.match(line)
        if box:
            out.append(question(box.group(2), rel, i, status="answered" if box.group(1) in "xX" else ""))
        elif (b := BULLET.match(line)) and "?" in b.group(1):
            out.append(question(b.group(1), rel, i))


def _update_line(rel: str, i: int, line: str, day: str | None, file_day: bool) -> dict[str, Any] | None:
    dated = DATED.match(line)
    if dated:
        return update(dated.group(4), rel, i, at=dated.group(1), by=dated.group(3) or dated.group(2) or "")
    b = BULLET.match(line)
    if b and day:
        by = re.search(r"\(([A-Z@][\w.-]{1,30})\)\s*$|\s[-–—]\s*(@?[A-Z][\w.-]{1,30})\s*$", b.group(1))
        who = next((g for g in by.groups() if g), "") if by else ""
        return update(b.group(1), rel, i, at=day, by=who)
    if day and file_day and not line.lstrip().startswith(("|", ">")):
        return update(line, rel, i, at=day)
    return None


def _md_updates(rel: str, text: str, out: list[dict[str, Any]], section: bool = False) -> None:
    """Dated headings with their bullets, and dated bullets; in STATUS.md only its "## Updates" section."""
    file_day = DATE.search(PurePosixPath(rel).name)
    day: str | None = file_day.group(1) if file_day else None
    inside = not section
    for i, line in enumerate(text.splitlines()[:MAX_LINES], 1):
        if line.startswith("#"):
            if section:
                inside = bool(re.match(r"#+\s*updates?\b", line, re.I)) or (inside and line.startswith("###"))
            got = DATE.search(line)
            day = got.group(1) if got else day
            continue
        if not inside or not line.strip():
            continue
        got_u = _update_line(rel, i, line, day, bool(file_day))
        if got_u is not None:
            out.append(got_u)


# -- one folder ------------------------------------------------------------------------------------------------

def _candidates(files: list[str]) -> tuple[list[str], list[str], list[str], list[str]]:
    js, qmd, umd, status = [], [], [], []
    for f in files:
        name = PurePosixPath(f).name.lower()
        if _skipped(f):
            continue
        if name.endswith((".json", ".jsonl")) and (TALK_NAME.search(name) or ITEM_FILES.search(name)) \
                and not name.startswith(("package", "tsconfig")):
            js.append(f)
        elif Q_MD.search(f):
            qmd.append(f)
        elif U_MD.search(f):
            umd.append(f)
        elif name == "status.md" and f.count("/") <= 1:
            status.append(f)
    return js[:MAX_FILES_READ], qmd[:MAX_FILES_READ], sorted(umd, reverse=True)[:MAX_FILES_READ], status[:4]


def detect(root: Source, files: list[str]) -> dict[str, Any]:
    """The questions and updates one folder (or mirror) keeps: ``{questions, updates}``, capped, newest first."""
    out: dict[str, list[dict[str, Any]]] = {"questions": [], "updates": []}
    js, qmd, umd, status = _candidates(files)
    for rel in js:
        _json(root, rel, out)
    for rel in qmd:
        _md_questions(rel, _text(root, rel, 512 * 1024), out["questions"])
    for rel in umd:
        _md_updates(rel, _text(root, rel, 256 * 1024), out["updates"])
    for rel in status:
        _md_updates(rel, _text(root, rel, 256 * 1024), out["updates"], section=True)
    ups = sorted(out["updates"], key=lambda u: str(u.get("at") or ""), reverse=True)
    return {"questions": out["questions"][:MAX_QUESTIONS], "updates": ups[:MAX_UPDATES]}


# -- the Board's read ------------------------------------------------------------------------------------------

NOT_SAID = "not said"
HOW = ("keep the open questions in QUESTIONS.md (a table with a Waiting on column) and the updates in UPDATES.md "
       "(a dated heading per day), or questions/updates lists in the board export; the next scan reads them")


def _group_open(qs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for q in qs:
        if q.get("status") != "open":
            continue
        who = q.get("waiting_on") or NOT_SAID
        g = groups.setdefault(who.lower(), {"who": who, "kind": q.get("waiting_kind") or "unknown", "open": 0,
                                            "oldest_at": None, "items": []})
        g["open"] += 1
        g["items"].append(q)
        at = q.get("asked_at")
        if at and (g["oldest_at"] is None or str(at) < str(g["oldest_at"])):
            g["oldest_at"] = at
    return sorted(groups.values(), key=lambda g: (g["who"] == NOT_SAID, -g["open"], g["who"].lower()))


def on_board(structure: dict[str, Any] | None, *, updates: int = 20) -> dict[str, Any]:
    """The open questions grouped by whom they wait on (most open first) and the newest updates; not measured when
    the scan found no questions log and no updates feed."""
    st = structure or {}
    qs, ups = list(st.get("questions") or []), list(st.get("updates") or [])
    if not qs and not ups:
        return {"measured": False, "questions_by_whom": [], "updates": [],
                "why": "no questions log or updates feed found in its folders", "how": HOW}
    rows = _group_open(qs)
    ups.sort(key=lambda u: str(u.get("at") or ""), reverse=True)
    return {"measured": True, "questions_by_whom": rows, "updates": ups[:updates],
            "open": sum(g["open"] for g in rows), "answered": sum(1 for q in qs if q.get("status") == "answered"),
            "questions_found": bool(qs), "updates_found": bool(ups)}


__all__ = ["MAX_QUESTIONS", "MAX_UPDATES", "NOT_SAID", "detect", "on_board", "resolve"]
