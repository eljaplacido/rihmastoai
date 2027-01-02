"""The Antigravity CLI's conversations as Swarm lanes (FR-SWM2-AC-12): read from its own folder, read only.

The Antigravity CLI keeps, under ``~/.gemini/antigravity-cli`` (or ``~/.gemini/antigravity`` for the desktop app):

- ``brain/<conversation id>/``: the agent's own markdown — ``task.md`` (its to-do checklist),
  ``implementation_plan.md``, ``walkthrough.md``, and any named markdown artifacts (``*.md``); the first heading is
  the conversation's title, ``- [ ]`` / ``- [/]`` / ``- [x]`` items its to-dos;
- ``brain/<conversation id>/.system_generated/logs/transcript.jsonl`` and ``conversations/<id>.pb``: only their
  modification times are stat'd (when the conversation was last active), never their content.

A conversation belongs to the project when its brain markdown names a file under one of the project's folders, as a
``file://`` link or an absolute path ("matched by: file links in its plan"). A conversation that names none of them
is not shown, and how many were left out is said.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from kernel import local_agents as la
from kernel.unclaimed_folders import _mtime

HARNESS, LABEL = "agy", "Antigravity CLI"
DOCS = ("task.md", "implementation_plan.md", "walkthrough.md")
MAX_CONVERSATIONS = 40
MAX_MD_FILES = 12
MAX_DOC = 256 * 1024
TODO = re.compile(r"^\s*[-*]\s+\[([ xX/])\]\s+(.+)$", re.M)
LINK = re.compile(r"file:///[^\s)\]>\"']+|(?<![\w/])(?:[A-Za-z]:[\\/]|/)[^\s)\]>\"'`]+")
STATUS = {" ": "pending", "/": "in_progress", "x": "completed", "X": "completed"}


def root(home: Path) -> Path:
    return Path(home) / ".gemini" / "antigravity"


def roots(home: Path) -> list[Path]:
    """Both Antigravity CLI and desktop app directories, newest-style CLI folder first."""
    base = Path(home) / ".gemini"
    return [base / "antigravity-cli", base / "antigravity"]


def _md_files(folder: Path) -> list[Path]:
    """Standard plan docs first, then any top-level markdown artifacts (newest first, bounded)."""
    known = [folder / name for name in DOCS if (folder / name).is_file()]
    seen = {p.name for p in known}
    extras: list[tuple[float, Path]] = []
    try:
        for item in folder.iterdir():
            if item.name not in seen and item.suffix.lower() == ".md" and item.is_file():
                extras.append((_mtime(item), item))
    except OSError:
        pass
    extras.sort(key=lambda pair: pair[0], reverse=True)
    return (known + [p for _, p in extras])[:MAX_MD_FILES]


def _text(folder: Path) -> str:
    out: list[str] = []
    remaining = MAX_DOC
    for path in _md_files(folder):
        if remaining <= 0:
            break
        try:
            with path.open("rb") as fh:
                chunk = fh.read(remaining)
            out.append(chunk.decode("utf-8", "replace"))
            remaining -= len(chunk)
        except OSError:
            continue
    return "\n".join(out)


def _paths(text: str) -> list[str]:
    out = []
    for raw in LINK.findall(text):
        path = la._uri_to_path(raw) if raw.startswith("file://") else la._norm(raw.rstrip(".,;:"))
        if path:
            out.append(path)
    return out


def _owner(text: str, folders: list[dict[str, Any]]) -> dict[str, Any] | None:
    paths = _paths(text)
    for f in folders:
        base = la._norm(f["path"])
        if any(p == base or p.startswith(base + "/") for p in paths):
            return f
    return None


def _title(text: str, cid: str) -> str:
    m = re.search(r"^#\s+(.+)$", text, re.M)
    return la._clean_text(m.group(1) if m else f"Antigravity conversation {cid[:8]}", 140) or cid[:8]


def _last(base: Path, cid: str, folder: Path) -> float:
    transcript = folder / ".system_generated" / "logs" / "transcript.jsonl"
    candidates = [base / "conversations" / f"{cid}.pb", transcript, *_md_files(folder)]
    return max((_mtime(p) for p in candidates), default=0.0)


def _conversations(home: Path) -> list[tuple[Path, Path]]:
    found: list[tuple[float, Path, Path]] = []
    for base in roots(home):
        brain = base / "brain"
        if not brain.is_dir():
            continue
        try:
            dirs = [d for d in brain.iterdir() if d.is_dir()]
        except OSError:
            continue
        for d in dirs:
            fresh = max(_mtime(d), _mtime(d / ".system_generated" / "logs" / "transcript.jsonl"))
            found.append((fresh, base, d))
    found.sort(key=lambda item: item[0], reverse=True)
    seen: set[str] = set()
    out: list[tuple[Path, Path]] = []
    for _, base, d in found:
        if d.name in seen:
            continue
        seen.add(d.name)
        out.append((base, d))
        if len(out) >= MAX_CONVERSATIONS:
            break
    return out


def read(folders: list[dict[str, Any]], home: Path, ts: float) -> tuple[list[dict[str, Any]], list[str]]:
    """The conversations matched to the project's folders on this computer, and how many were left out."""
    from kernel.agent_sessions import lane_id

    here = [f for f in folders if f.get("here")]
    if not here:
        return [], []
    convs = _conversations(home)
    if not convs:
        return [], []
    rows, left = [], 0
    for base, d in convs:
        text = _text(d)
        f = _owner(text, here)
        if f is None:
            left += 1
            continue
        last = _last(base, d.name, d)
        todos = [{"content": la._clean_text(t, 140) or "", "status": STATUS[s]} for s, t in TODO.findall(text)][:30]
        rows.append({"id": d.name, "lane": lane_id(HARNESS, d.name), "harness": HARNESS, "harness_label": LABEL,
                     "parsed": True, "source": "local", "active": bool(last and ts - last <= la.ACTIVE_S),
                     "started_at": None, "last_active_at": la._stamp(last or None), "title": _title(text, d.name),
                     "branch": None, "folder": f["label"], "folder_path": f["path"], "match": "same",
                     "matched_by": "file links in its plan", "todos": todos, "tool_pending": False, "tools": {},
                     "files_touched": [], "now_doing": None, "context": None, "last_prompt": None})
    notes = [f"{left} Antigravity conversation(s) on this computer name no file of this project, so they are left "
             "out"] if left else []
    return rows, notes


__all__ = ["HARNESS", "read", "root", "roots"]
