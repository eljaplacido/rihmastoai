"""Feedback items said fixed and live from the commits that name them (FR-FBL1, sweep SW-feedback-1).

The loop moved only when someone called it: the build commits of a night named FB-0012 to FB-0024 in their messages,
yet each item still read "received", as if nobody had taken it. Rihmasto now reads the commits of the code it runs:

- an item a commit made after it was given names (``FB-0016`` in its message; an older commit names another
  home's item of the same id) and that nobody has marked fixed or won't fix is said
  **fixed in that commit** (the newest one naming it), with the commit's subject, how many commits name it, and
  ``confirmed: false`` (read from the commit message: a person or the agent confirms it, or moves it back);
- it is **live here** when that commit is in the code this cockpit runs, as for any fix.

Read-only git on the cockpit's own checkout, once per HEAD. Feedback text kept with a C0 control character (a path
like ``C:\\dev\\vault`` passed through an escaping string, where ``\\v`` became one) is said with its escape again.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

MAX_COMMITS = 3000
_ID = re.compile(r"\bFB-(\d{4,6})\b")
_ESCAPES = {"\a": "\\a", "\b": "\\b", "\v": "\\v", "\f": "\\f", "\0": "\\0"}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_cache: dict[str, dict[str, list[dict[str, str]]]] = {}


def clean(text: Any) -> Any:
    """Text with its stray control characters said as the escapes they came from (\\v, \\b, \\f, \\a), others
    dropped; newlines and tabs stay. A record's values are cleaned all the way down."""
    if isinstance(text, dict):
        return {k: clean(v) for k, v in text.items()}
    if not isinstance(text, str) or not _CONTROL.search(text):
        return text
    return _CONTROL.sub(lambda m: _ESCAPES.get(m.group(0), ""), text)


def _git(root: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def named(root: Path) -> dict[str, list[dict[str, str]]]:
    """Each feedback id the commits of HEAD name, with those commits, newest first ({} outside git)."""
    head = (_git(root, "rev-parse", "HEAD") or "").strip()
    if not head:
        return {}
    key = f"{root}|{head}"
    if key not in _cache:
        raw = _git(root, "log", "-E", "--grep", r"FB-[0-9]{4}", "-n", str(MAX_COMMITS),
                   "--format=%H%x1f%cI%x1f%s%x1f%B%x1e", "HEAD") or ""
        out: dict[str, list[dict[str, str]]] = {}
        for rec in raw.split("\x1e"):
            parts = rec.strip("\n").split("\x1f")
            if len(parts) < 4:
                continue
            sha, at, subject, body = parts[0], parts[1], parts[2], parts[3]
            for n in dict.fromkeys(_ID.findall(subject + "\n" + body)):
                out.setdefault(f"FB-{n}", []).append({"commit": sha, "at": at, "subject": subject[:200]})
        if len(_cache) > 8:
            _cache.clear()
        _cache[key] = out
    return _cache[key]


def _later(stamp: Any, than: Any) -> bool:
    from kernel.agentobs.feeds import _when

    a, b = _when(stamp), _when(than)
    return a is not None and b is not None and a > b


def derived(item: dict[str, Any], commits: dict[str, list[dict[str, str]]]) -> dict[str, Any]:
    """The item as its commits say it: fixed in the newest commit naming it, unconfirmed, when nobody closed it and
    nobody moved it after that commit."""
    item = clean(item)
    given = item.get("at")
    # a commit made before the item was given cannot be its fix: it names another home's item of the same id
    got = [c for c in commits.get(str(item.get("id") or "")) or [] if not given or _later(c["at"], given)]
    if not got or item.get("state") in ("fixed", "won't fix"):
        return item
    moved = (item.get("history") or [{}])[-1].get("at")
    if item.get("state") == "being fixed" and _later(moved, got[0]["at"]):
        return item                     # a person or an agent moved it after the commit: their word stands
    newest = got[0]
    return item | {"state": "fixed", "said_by": "commit",
                   "fix": {"commit": newest["commit"], "summary": newest["subject"], "by": "its commit message",
                           "at": newest["at"], "commits": len(got), "confirmed": False}}


__all__ = ["clean", "derived", "named"]
