"""A project's own work structures, recognised by rule in one of its folders (FR-STA1, the status area).

The owner (2026-11-30): "recognise a project's own work structure: board artifacts, Jira-like epics, items and
owners, and keep in step with links to what is handled where". Real agentic repositories define their work in
their own files, and each kind has a recognisable shape. This module finds them in one folder (the main source or
a part, kernel/project_origin.py) and says each with its file and line, so every card on the Board and every row of
the status card clicks through to where it came from:

- **items** (``items``): a task list or backlog kept as JSON or JSON lines (``tasks``, ``items``, ``cards``,
  ``issues``, ``stories``, ``backlog`` records with an id or code, a title, a status, an owner, an epic), a story
  catalogue (stories with their acceptance criteria), or Markdown (``TODO.md``, ``TASKS.md``, ``BACKLOG.md``,
  ``ROADMAP.md``, ``NEXT.md`` and the like: check-box lines and table rows that carry an item code such as
  ``S1-22``);
- **epics** (``epics``): records under ``epics`` with their stage, owner and how many items they hold;
- and, read by kernel/work_signals.py, **a board kept outside git** (``boards``): a skill or a document that
  names a tracker's address (an artifact, Jira, Linear, Trello, a GitHub project, Notion, Asana, monday) beside the
  collections it keeps (epics, items, lanes, updates, questions). Rihmasto cannot read such a board itself: it links
  it, and says so;
- **owners** (``owners``): CODEOWNERS (its rules and the owners it names) and per-person team folders;
- **decisions and hand-overs** (``decisions``): decision ids (``D-0012``, ``D-AB-03``, ``ADR-7``) in a decisions log
  or an ADR folder, and dated hand-over notes;
- **contracts** (``contracts``): a contract registry or a contract file;
- **agent workflow** (``agent``): skills (``.claude/skills``, ``.cursor/skills``, ``.agents/skills``), the hooks
  in ``.claude/settings.json``, the rules files (CLAUDE.md, AGENTS.md) and a pull request template;
- **a run's checkpoint** (``checkpoint``): ``pipeline/checkpoint.json`` and its phases with their decisions;
- **delivery documents** (``docs``): README, DEPLOY, ARCHITECTURE, CONFIG, QA, CHANGELOG and HANDOVER files.

Each item's status is the project's own word; ``column`` puts it in one of the Board's four columns (Backlog, In
progress, Review, Done) by the rule of the owner's organic board, and ``blocked`` says when the source says so.
Nothing is written anywhere and nothing runs but read-only git; a file that cannot be read gives nothing, never a
guess. Budgets bound the work on a large folder (``MAX_FILES_READ``, ``MAX_ITEMS``).
"""

from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath
from typing import Any

from kernel import board_rank
from kernel.origin_files import Tree

COLUMNS = ("backlog", "in_progress", "review", "done")
MAX_ITEMS = 1500                 # items kept per folder
MAX_FILES_READ = 60              # candidate files read per folder
MAX_JSON_BYTES = 3 * 1024 * 1024
MAX_LINES = 5000
CODE = re.compile(r"\b([A-Z][A-Z0-9]{0,9}-\d{1,5})\b")
CHECKBOX = re.compile(r"^\s*[-*+]\s+\[( |x|X|~|-|/)\]\s+(.+?)\s*$")
LIST_KEYS = ("items", "tasks", "cards", "issues", "stories", "backlog", "todos", "work_items", "tickets")
EPIC_KEYS = ("epics",)
ITEM_FILES = re.compile(r"(task|tasks|backlog|item|items|card|cards|board|issue|issues|stor(y|ies)|epic|epics|"
                        r"todo|todos|roadmap|sprint|manifest|catalog|catalogue|ticket)", re.I)
MD_FILES = {"todo.md", "tasks.md", "backlog.md", "roadmap.md", "next.md", "plan.md", "todo.txt", "items.md",
            "sprint.md", "board.md"}
SKIP_PARTS = {"node_modules", "vendor", "third_party", "fixtures", "testdata", "__fixtures__", "archive", "_archive",
              "examples", "site-packages", "dist", "build", "coverage", ".venv", "venv"}
# A copy kept beside a work list (story_catalog.before-s18.json, tasks.bak.md): never the list itself.
BACKUP = re.compile(r"\.(before|bak|backup|old|orig|prev)\b|[-_](backup|copy)\b", re.I)
# Folders that hold an earlier run or a demonstration: their items may be an old plan (said so, kept apart).
OLD_DIR = re.compile(r"^(demo|demos|old|legacy|deprecated|attic|blueprints?|backups?|previous)$|^runs?[-_].*\d|"
                     r"[-_]run\d+$", re.I)


def old_plan(rel: str) -> bool:
    """Whether a work list's path says it may be an old plan: under an earlier run or a demonstration folder."""
    return any(OLD_DIR.search(part) for part in rel.split("/")[:-1])

# Status words to the Board's columns (the owner's organic board model): the project's own word is kept beside it.
DONE = {"done", "complete", "completed", "closed", "merged", "shipped", "released", "delivered", "production",
        "in production", "fixed", "resolved", "supported", "approved", "passed", "pass", "wontfix", "won't fix",
        "cancelled", "canceled", "superseded", "obsolete", "accepted", "finished", "verified", "invalid", "duplicate",
        "rejected"}
REVIEW = {"review", "in review", "in_review", "reviewing", "testing", "test", "qa", "verify", "verifying",
          "validation", "validating", "awaiting review", "pr", "pr open", "ready for review", "staging"}
DOING = {"in progress", "in_progress", "in-progress", "doing", "dev", "development", "active", "wip", "started",
         "working", "ongoing", "delivery", "building", "implementing", "running"}
BLOCKED = {"blocked", "on hold", "waiting", "stuck", "hold"}


def column(status: Any) -> str:
    """The Board's column for a status word: Done, Review, In progress, else Backlog."""
    word = re.sub(r"[\[\]]", "", str(status or "")).strip().lower().replace("-", " ").replace("_", " ")
    if word in DONE or word.startswith(("done", "complete", "closed", "merged")):
        return "done"
    if word in REVIEW or "review" in word:
        return "review"
    if word in {w.replace("_", " ").replace("-", " ") for w in DOING} or "progress" in word:
        return "in_progress"
    return "backlog"


def plural(count: int, word: str) -> str:
    """A count with its word, said properly: 1 folder, 2 folders, 1 hand-over note, 3 next steps."""
    if count == 1:
        return f"1 {word}"
    head, _, last = word.rpartition(" ")
    ending = "es" if last.endswith(("s", "x", "ch", "sh")) else "s"
    many = last[:-1] + "ies" if re.search(r"[^aeiou]y$", last) else last + ending
    return f"{count} {(head + ' ') if head else ''}{many}"


def blocked(status: Any, record: dict[str, Any] | None = None) -> bool:
    word = str(status or "").strip().lower()
    return word in BLOCKED or bool((record or {}).get("blocked"))


# -- small readers ---------------------------------------------------------------------------------------------

Source = Path | Tree      # a folder on this machine, or Rihmasto's own mirror of the source at a revision


def _text(root: Source, rel: str, limit: int = MAX_JSON_BYTES) -> str:
    """A file's first ``limit`` characters, from the folder or from the mirror; "" when it cannot be read."""
    if isinstance(root, Tree):
        from kernel.material_git import git

        return (git(root.root, "show", f"{root.rev}:{rel}", timeout=20) or "")[:limit]
    try:
        with (root / rel).open("r", encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def _is_file(root: Source, rel: str, files: list[str]) -> bool:
    return rel in files if isinstance(root, Tree) else (root / rel).is_file()


def _first(rec: dict[str, Any], *keys: str) -> Any:
    for k in keys:
        v = rec.get(k)
        if v not in (None, "", [], {}):
            return v
    return None


def _words(value: Any, limit: int = 200) -> str:
    if isinstance(value, list):
        value = ", ".join(str(v) for v in value if isinstance(v, (str, int)))
    if isinstance(value, dict):
        value = _first(value, "name", "login", "title", "id") or ""
    return " ".join(str(value or "").split())[:limit]


def _skipped(rel: str) -> bool:
    return bool(SKIP_PARTS.intersection(p.lower() for p in rel.split("/")[:-1]))


def _line_of(text: str, needle: str) -> int | None:
    """The 1-based line where ``needle`` first appears in ``text``, or None."""
    if not needle:
        return None
    at = text.find(needle)
    return text.count("\n", 0, at) + 1 if at >= 0 else None


# -- items and epics from JSON ---------------------------------------------------------------------------------

def _is_item(rec: Any) -> bool:
    return isinstance(rec, dict) and bool(_first(rec, "title", "name", "summary", "subject", "content", "story"))


def _items_of(rows: list[Any]) -> list[dict[str, Any]]:
    return [r for r in rows if _is_item(r)]


def _keyed_list(key: str, val: list[Any]) -> tuple[str, list[dict[str, Any]]] | None:
    """A list under a key: epics, stories or items, by the key's name; None when it holds no records."""
    low = key.lower()
    if not val or not _is_item(val[0]):
        return None
    if low in EPIC_KEYS:
        return "epics", _items_of(val)
    if low in LIST_KEYS or low.endswith(("_items", "_tasks", "_stories")):
        return ("stories" if "stor" in low else "items"), _items_of(val)
    return None


def _keyed_map(key: str, val: dict[str, Any]) -> tuple[str, list[dict[str, Any]]] | None:
    """Records kept as a map by id under a known key."""
    low = key.lower()
    if low not in LIST_KEYS + EPIC_KEYS:
        return None
    rows = [dict(v, id=v.get("id") or k) for k, v in val.items() if _is_item(v)]
    return (("epics" if low in EPIC_KEYS else "items"), rows) if rows else None


def _records(doc: Any) -> list[tuple[str, list[dict[str, Any]]]]:
    """The lists of records a JSON document holds, with what they are: (kind, records)."""
    if isinstance(doc, list):
        head = doc[:20]
        return [("items", _items_of(doc))] if head and sum(map(_is_item, head)) >= min(3, len(head)) else []
    if not isinstance(doc, dict):
        return []
    found = (_keyed_list(str(k), v) if isinstance(v, list) else _keyed_map(str(k), v) if isinstance(v, dict) else None
             for k, v in doc.items())
    return [f for f in found if f]


def _criteria(rec: dict[str, Any]) -> int:
    crit = _first(rec, "acceptance_criteria", "acceptance", "criteria", "ac", "acceptance_criteria_refs")
    return len(crit) if isinstance(crit, list) else 0


def _item(rec: dict[str, Any], kind: str, rel: str, text: str) -> dict[str, Any]:
    code = _words(_first(rec, "code", "key", "id", "ref", "number", "story_id", "task_id"), 40)
    title = _words(_first(rec, "title", "name", "summary", "subject", "content", "story"), 240)
    status = _words(_first(rec, "status", "state", "column", "lane", "stage", "phase"), 40)
    done = rec.get("done") is True or rec.get("completed") is True
    out = {"code": code, "title": title, "status": status or ("done" if done else ""), "kind": kind[:-1] if
           kind.endswith("s") else kind, "owner": _words(_first(rec, "owner", "assignee", "assigned_to", "owners",
                                                                   "assignees", "responsible"), 80),
           "epic": _words(_first(rec, "epic", "epic_id", "parent", "feature"), 80),
           "priority": _words(_first(rec, "priority", "moscow", "prio"), 20),
           "size": board_rank.size(_words(_first(rec, "size", "estimate", "points", "story_points", "t_shirt",
                                                 "effort"), 20)),
           "depends_on": [str(d) for d in rec.get("depends_on") or rec.get("dependencies") or []
                          if isinstance(d, (str, int))][:12],
           "criteria": _criteria(rec), "path": rel, "line": _line_of(text, f'"{code}"') if code else None}
    out["column"] = "done" if done else column(status)
    out["blocked"] = blocked(status, rec)
    if rec.get("blocked_reason") or rec.get("reason"):
        out["blocked_reason"] = _words(rec.get("blocked_reason") or rec.get("reason"), 160)
    return out


def _epic(rec: dict[str, Any], rel: str, text: str) -> dict[str, Any]:
    eid = _words(_first(rec, "id", "code", "key"), 40)
    held = _first(rec, "items", "stories", "tasks", "cards")
    return {"id": eid, "title": _words(_first(rec, "title", "name", "summary"), 200),
            "stage": _words(_first(rec, "stage", "status", "state"), 40), "owner": _words(rec.get("owner"), 80),
            "holds": len(held) if isinstance(held, list) else None, "path": rel,
            "line": _line_of(text, f'"{eid}"') if eid else None}


def _json_file(root: Source, rel: str, found: dict[str, Any]) -> None:
    text = _text(root, rel)
    if not text:
        return
    if rel.endswith(".jsonl"):
        rows = []
        for raw in text.splitlines()[:MAX_LINES]:
            try:
                rec = json.loads(raw)
            except ValueError:
                continue
            if _is_item(rec):
                rows.append(rec)
        lists = [("items", rows)] if rows else []
    else:
        try:
            lists = _records(json.loads(text))
        except ValueError:
            return
    for kind, rows in lists:
        if kind == "epics":
            found["epics"].extend(_epic(r, rel, text) for r in rows[:200])
            continue
        room = MAX_ITEMS - len(found["items"])
        if room <= 0:
            found["truncated"] = True
            return
        found["items"].extend(_item(r, kind, rel, text) for r in rows[:room])
        found["sources"].append({"path": rel, "kind": kind, "count": min(len(rows), room)})


# -- items from Markdown ---------------------------------------------------------------------------------------

MARKS = {"x": "done", "X": "done", "~": "in progress", "/": "in progress", "-": "cancelled"}


def _md_item(code: str, title: str, status: str, rel: str, line: int, owner: str = "") -> dict[str, Any]:
    prio, size = board_rank.from_text(title)      # "(P1)", "[must]", "size: M", "#S" in the line (FR-STA1-AC-19)
    return {"code": code, "title": title[:240], "status": status, "kind": "item", "owner": owner, "epic": "",
            "priority": prio, "size": size, "depends_on": [], "criteria": 0, "path": rel, "line": line,
            "column": column(status), "blocked": "blocked" in title.lower()}


def _md_box(m: re.Match[str], rel: str, line: int) -> dict[str, Any]:
    words = m.group(2)
    coded = CODE.search(words)
    return _md_item(coded.group(1) if coded else "", words, MARKS.get(m.group(1), "todo"), rel, line, _md_owner(words))


def _md_row(text: str, rel: str, line: int) -> dict[str, Any] | None:
    """A table row whose first cell is an item code: its title and its status word."""
    if not text.lstrip().startswith("|") or text.count("|") < 3:
        return None
    cells = [c.strip() for c in text.strip().strip("|").split("|")]
    coded = CODE.search(cells[0])
    if not coded:
        return None
    title = next((c for c in cells[1:] if len(c) > 3 and not CODE.fullmatch(c)), cells[0])
    status = next((c for c in cells[1:] if column(c) != "backlog" or c.lower() in ("todo", "backlog", "refine",
                                                                                   "open")), "")
    return _md_item(coded.group(1), title, status, rel, line)


def _md_file(root: Source, rel: str, found: dict[str, Any]) -> None:
    """Check-box lines and coded table rows of a Markdown work list."""
    n = 0
    for i, line in enumerate(_text(root, rel, 512 * 1024).splitlines()[:MAX_LINES], 1):
        box = CHECKBOX.match(line)
        item = _md_box(box, rel, i) if box else _md_row(line, rel, i)
        if item is None:
            continue
        found["items"].append(item)
        n += 1
        if len(found["items"]) >= MAX_ITEMS:
            found["truncated"] = True
            break
    if n:
        found["sources"].append({"path": rel, "kind": "items", "count": n})


def _md_owner(words: str) -> str:
    m = re.search(r"(?:@|owner:\s*)([A-Za-z][\w.-]{1,40})", words)
    return m.group(1) if m else ""


# -- one folder ------------------------------------------------------------------------------------------------

def _candidates(files: list[str]) -> tuple[list[str], list[str]]:
    js, md = [], []
    for f in files:
        name = PurePosixPath(f).name.lower()
        if _skipped(f) or BACKUP.search(name):
            continue
        if name.endswith((".json", ".jsonl")) and ITEM_FILES.search(name) and not name.startswith(("package",
                                                                                                   "tsconfig")):
            js.append(f)
        elif name in MD_FILES or (name.endswith(".md") and re.search(r"(^|/)(backlog|tasks|items|todo)/", f.lower())):
            md.append(f)
    return js[:MAX_FILES_READ], md[:MAX_FILES_READ]


def detect(root: Path | str, *, tree: Tree | None = None, exclude: list[str] | tuple[str, ...] = ()) -> dict[str, Any]:
    """The work structures of one folder on this machine (or of Rihmasto's mirror, given as a ``tree`` at a
    revision), each with where it was found. ``exclude``: folders inside it (relative, with /) that are read on
    their own, such as a part kept inside the main folder."""
    from kernel import work_signals, work_talk
    found: dict[str, Any] = {"items": [], "epics": [], "sources": [], "truncated": False}
    if tree is None and not Path(root).is_dir():
        return found | {"why": f"{root} is not on this machine"}
    tree = tree or Tree(Path(root))
    base = tree if tree.rev else Path(root)
    skip = tuple(e.strip("/") + "/" for e in exclude if e.strip("/"))
    files = [f for f in tree.files if not f.startswith(skip)] if skip else tree.files
    js, md = _candidates(files)
    for rel in js:
        _json_file(base, rel, found)
    for rel in md:
        _md_file(base, rel, found)
    found.update(work_signals.read(base, files) | work_talk.detect(base, files)    # its questions and updates
                 | {"files": len(files), "walk_truncated": tree.truncated})
    return found


def branch_codes(root: Path | str) -> dict[str, list[str]]:
    """The item codes the folder's branches carry (``s1-22-login`` carries S1-22), each with its branches."""
    from kernel.material_git import git

    out = git(Path(root), "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes", timeout=10)
    codes: dict[str, list[str]] = {}
    for name in (out or "").splitlines()[:2000]:
        m = re.search(r"(?:^|/)([a-z][a-z0-9]{0,9}-\d{1,5})(?:[-_/]|$)", name.strip().lower())
        if m:
            codes.setdefault(m.group(1).upper(), []).append(name.strip())
    return codes


__all__ = ["COLUMNS", "blocked", "branch_codes", "column", "detect", "old_plan", "plural"]
