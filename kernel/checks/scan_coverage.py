"""What the secret scan read (FR-SCV1): how many files of how many, the rule that gives a verdict, and every file
it skipped, grouped by folder.

The rule: a scan that read ``THRESHOLD`` (95%) of the files or more gives a verdict, naming the files it skipped;
below that the scan is not measured (cause ``scan_partial``), never passed and never failed for what it did not
read. A real or look hit fails at any coverage (kernel/checks/scans.py).

``of(cover)`` reads a ``Coverage`` (kernel/redteam/report.py) itself, its whole list of gaps, not the reason's
sentence that names only the first three: each gap is ``<rel> is binary, its content not read``, ``<rel> does not
parse at line N``, ``<rel> is nested too deeply to check``, ``<folder> could not be listed`` or a reader's error,
with ``<part>: `` before it for a part of the project. ``says(cov)`` gives it in one sentence.
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

THRESHOLD = 0.95
MAX_SKIPPED = 200
MAX_FOLDERS = 50
_WHY = re.compile(r"^(?P<file>.+?) (?P<why>is binary.*|does not parse.*|is nested too deeply.*|could not be listed"
                  r"|is \d+ kB, over.*|declares a source encoding.*|could not be read.*)$")
_PART = re.compile(r"^(?P<part>[^:/\\]{1,80}): (?P<rest>.+)$")


def gap(text: str) -> dict[str, Any]:
    """One gap as ``{file, why, folder, part}``: the file (or folder) skipped, why, its folder and its part."""
    s = str(text or "").strip()
    part = None
    m = _PART.match(s)
    if m and _WHY.match(m.group("rest")):       # "<part>: <rel> is binary...": a part of the project's file
        part, s = m.group("part"), m.group("rest")
    w = _WHY.match(s)
    file, why = (w.group("file"), w.group("why")) if w else (s, "not read")
    listed = why == "could not be listed"
    parent = file if listed else str(PurePosixPath(file.replace("\\", "/")).parent)
    folder = "" if parent == "." else parent
    folder = f"{part}: {folder or '(its root)'}" if part else (folder or "(the root)")
    return {"file": file[:300], "why": why[:200], "folder": folder[:300], "part": part}


def of(cover: Any) -> dict[str, Any]:
    """The coverage of one scan: what it read of what, whether that gives a verdict, and every file skipped."""
    if cover is None or not getattr(cover, "applicable", True):
        return {}
    files = int(getattr(cover, "files", 0) or 0)
    gaps = [gap(g) for g in getattr(cover, "gaps", []) or []]
    checked = max(0, files - len(gaps))
    share = round(checked / files, 4) if files else 1.0
    folders: dict[str, int] = {}
    for g in gaps:
        folders[g["folder"]] = folders.get(g["folder"], 0) + 1
    worst = sorted(folders.items(), key=lambda kv: (-kv[1], kv[0]))[:MAX_FOLDERS]
    return {"checked": checked, "of": files, "share": share, "threshold": THRESHOLD,
            "verdict_given": share >= THRESHOLD, "skipped": gaps[:MAX_SKIPPED], "skipped_total": len(gaps),
            "folders": [{"folder": f, "count": n} for f, n in worst]}


def says(cov: dict[str, Any]) -> str:
    """'1270 of 1274 files read (99.7%); a verdict needs 95%; 4 skipped', or why nothing is said."""
    if not cov or cov.get("of") is None:
        return "what the scan read is not recorded: run the scan again"
    pct = f"{cov['share'] * 100:.1f}".rstrip("0").rstrip(".")
    need = f"{THRESHOLD * 100:.0f}%"
    skipped = cov.get("skipped_total", len(cov.get("skipped") or []))
    if not cov.get("verdict_given", cov.get("share", 0) >= THRESHOLD):
        return (f"too few files read for a verdict ({cov['checked']} of {cov['of']}, {pct}%, needs {need}); "
                f"{skipped} skipped")
    return f"{cov['checked']} of {cov['of']} files read ({pct}%); a verdict needs {need}; {skipped} skipped"


def evidence(cov: dict[str, Any], limit: int = 10) -> list[str]:
    """Up to ``limit`` evidence lines, one per skipped file, with why."""
    got = cov.get("skipped")
    rows: list[dict[str, Any]] = got if isinstance(got, list) else []
    lines = [f"not checked: {g['file']} ({g['why']})" for g in rows[:limit]]
    more = int(cov.get("skipped_total") or len(rows)) - len(lines)
    return lines + ([f"not checked: {more} more file(s), listed in Explain"] if more > 0 else [])


__all__ = ["MAX_SKIPPED", "THRESHOLD", "evidence", "gap", "of", "says"]
