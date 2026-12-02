"""Whether a work list of a project's own is current work or an old, already built plan (FR-STA1, the owner's
feedback FB-0020).

The owner (2026-12-01): on Rihmasto's own project, Scan filled the Board with 109 Backlog cards from the long-built
``specs/001-initial`` plan, whose boxes were never ticked. The Board is for the organic current work, so a plan that
is old and already built is shown as an old plan, not as Backlog. A work list is judged by rule, with the reason
kept on its cards:

- **an earlier run or a demonstration**: its path is under one (kernel/work_structures.py ``old_plan``);
- **far older than recent work**: in git, its last commit is ``OLD_DAYS`` older than the folder's newest commit;
  outside git, its file is ``OLD_DAYS`` old;
- **the code moved on**: ``OLD_COMMITS`` or more commits touched code after it last changed (the rule of
  kernel/native_detect.py for a project's own sources);
- **built, though its history cannot say**: it came in the same commit as most of the code (an import or a squashed
  copy, so dates tell nothing), it ticks none of its ``MIN_ITEMS`` or more items, and at least ``BUILT_SHARE`` of
  them name a part the code already has (a word of the item is a word of a code file's path).

Read-only git; a list that cannot be judged is current work.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any

from kernel import work_structures
from kernel.material_git import git as git_read

# An issue tracker (a dot-folder tracker, an issues or tickets log) is a living record, never an old plan by age.
TRACKER = re.compile(r"(^|/)\.(beads|tasks|backlog)/|(^|/)(issues?|tickets?)[\w.-]*\.jsonl?$", re.I)
OLD_DAYS = 45
OLD_COMMITS = 20
MIN_ITEMS = 10
BUILT_SHARE = 0.6
IMPORT_SHARE = 0.5
STOP = frozenset(["implement", "implements", "implemented", "support", "supports", "create", "creates", "build",
                  "builds", "ensure", "each", "with", "from", "that", "this", "should", "must", "every", "test",
                  "tests", "into", "when", "then", "have", "their", "which", "other", "only", "also", "more", "than",
                  "been", "make", "makes", "made", "using", "used", "able", "allow", "allows", "write", "writes",
                  "read", "reads", "given", "show", "shows", "file", "files", "data", "based", "list", "lists", "does",
                  "work", "works", "user", "users", "system", "exists", "include", "includes", "contains", "contain",
                  "where", "there", "after", "before", "about", "them", "they", "will", "what"])


def _words(text: str) -> set[str]:
    text = re.sub(r"([a-z])([A-Z])", r"\1 \2", text)
    return {w for w in re.split(r"[^a-z0-9]+", text.lower()) if len(w) >= 4}


def code_words(files: list[str]) -> set[str]:
    """The words of the folder's code file paths (kernel/ledger_store.py gives kernel, ledger, store)."""
    out: set[str] = set()
    for f in files:
        if f.endswith(_code_ext()):
            out |= _words(f)
    return out


def built_share(items: list[dict[str, Any]], vocab: set[str]) -> float:
    """How many of a list's items name a part the code already has, as a share."""
    if not items:
        return 0.0
    return sum(1 for it in items if (_words(str(it.get("title") or "")) - STOP) & vocab) / len(items)


def _git_int(folder: str, *args: str) -> int | None:
    out = (git_read(folder, *args, timeout=15) or "").strip().split()
    return int(out[0]) if out and out[0].isdigit() else None


def _code_specs() -> list[str]:
    return [f":(glob)**/*{ext}" for ext in _code_ext()]


def _imported(folder: str, rev: str, rel: str, code_files: int) -> bool:
    """The list came in the commit that also brought most of the code: an import, whose dates tell nothing."""
    added = (git_read(folder, "log", "--diff-filter=A", "--format=%H", "-1", rev, "--", rel, timeout=15) or "").split()
    if not added or not code_files:
        return False
    names = git_read(folder, "show", "--name-only", "--diff-filter=A", "--format=", added[0], "--", *_code_specs(),
                     timeout=20) or ""
    return len([n for n in names.splitlines() if n.strip()]) >= IMPORT_SHARE * code_files


def _git_why(folder: str, rev: str, rel: str) -> str | None:
    last = _git_int(folder, "log", "-1", "--format=%ct", rev, "--", rel)
    newest = _git_int(folder, "log", "-1", "--format=%ct", rev)
    if last is None or newest is None:
        return None
    days = (newest - last) // 86400
    if days > OLD_DAYS:
        return f"last changed {days} days before the folder's latest commit"
    sha = (git_read(folder, "log", "-1", "--format=%H", rev, "--", rel, timeout=15) or "").strip()
    since = _git_int(folder, "rev-list", "--count", f"{sha}..{rev}", "--", *_code_specs()) if sha else None
    if since is not None and since >= OLD_COMMITS:
        return f"{since} commits to the code since it last changed"
    return None


def _built_why(items: list[dict[str, Any]], vocab: set[str]) -> str | None:
    if len(items) < MIN_ITEMS or any(it.get("column") == "done" for it in items):
        return None
    share = built_share(items, vocab)
    if share < BUILT_SHARE:
        return None
    return (f"came with the code in one import, ticks none of its {len(items)} items, and {round(share * 100)}% of "
            "them name parts the code already has: likely built")


def judge(folder: dict[str, Any], rel: str, items: list[dict[str, Any]], files: list[str],
          now: dt.datetime, mtime: str | None) -> str | None:
    """Why a work list may be an old plan, or None when it reads as current work."""
    if work_structures.old_plan(rel):
        return "under an earlier run or a demonstration folder"
    if TRACKER.search(rel):
        return None                     # an issue tracker's open issue stays open work, however old
    if folder.get("kind") != "git":
        t = _at(mtime)
        return f"unchanged for {(now - t).days} days" if t is not None and (now - t).days > OLD_DAYS else None
    path, rev = str(folder["path"]), str(folder.get("rev") or "HEAD")
    why = _git_why(path, rev, rel)
    if why:
        return why
    code = [f for f in files if f.endswith(_code_ext())]
    if len(items) >= MIN_ITEMS and _imported(path, rev, rel, len(code)):
        return _built_why(items, code_words(code))
    return None


def _code_ext() -> tuple[str, ...]:
    from kernel.repo_structure import CODE_EXT

    return tuple(CODE_EXT)


def _at(stamp: Any) -> dt.datetime | None:
    from kernel.agentobs.feeds import _when

    return _when(stamp)


def judged(folder: dict[str, Any], found: dict[str, Any], files: list[str], now: dt.datetime,
           times: dict[str, str | None]) -> dict[str, str]:
    """Each work list of one folder that may be an old plan, with why (path -> reason)."""
    by: dict[str, list[dict[str, Any]]] = {}
    for it in found.get("items") or []:
        by.setdefault(it["path"], []).append(it)
    out = {}
    for rel, items in by.items():
        why = judge(folder, rel, items, files, now, times.get(rel))
        if why:
            out[rel] = why
    return out


__all__ = ["built_share", "code_words", "judge", "judged"]
