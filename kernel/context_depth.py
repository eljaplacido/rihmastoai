"""Reading depth: how much of a project's folder Rihma read (FR-CTX2-AC-3, docs/guides/context-and-data.md).

``material.json`` (kernel/material.py) holds what the scan did with every file: read in full, summarised (cut to
fit the budget), listed, skipped, and those that may hold secrets (never read); ``not_looked_at`` counts the files
past the scan's limit. After adoption that was one line on a source row. ``depth(project)`` says it whole:

- ``segments``: read, summarised, listed, skipped, never looked at (``not_looked_at`` plus the files of the whole
  repository, from ``inventory.json``, that the map does not hold) and secrets (a count, never a name of what they
  hold), summing to ``whole``;
- ``cut``: each file the budget cut and how much of it was given (``given_pct``: the characters given of the
  file's, at most 100); a file summarised for its kind whose summary fits whole is not cut;
- ``said``: one plain line; ``how``: read it again (the folder map's source drawer, signed) or raise the budget;
- ``state``: ``read``; ``built_here`` (Rihmasto built the repository itself: nothing was read from outside); or
  ``not_read`` (no map yet: "Not read yet", with the step). Never 0 for something not measured.

``files(project, action, offset, limit)`` pages one segment's files (path, size, why); a secret's row gives its
path and why only. Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel.data_sources import plural as _n

ACTIONS = ("read", "summarised", "listed", "skipped", "never_looked", "secrets")
LABELS = {"read": "read in full", "summarised": "summarised (cut to fit, or by its kind)", "listed": "listed only",
          "skipped": "skipped", "never_looked": "never looked at", "secrets": "may hold secrets (never read)"}
PAGE = 50


def _int(v: Any) -> int:
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def _secret(row: dict[str, Any]) -> bool:
    from kernel.material import SECRET_WHY

    return str(row.get("why") or "").startswith(SECRET_WHY)


def _action(row: dict[str, Any]) -> str:
    return "secrets" if _secret(row) else str(row.get("action") or "listed")


def _how(project: Any) -> list[dict[str, Any]]:
    """The steps: the folder map's source (its record, who read it and its signed re-read where one exists), and a
    cut file given in full as material (Project settings, Add material: signed, read whole)."""
    from kernel.intake import MAX_SOURCE_CHARS

    return [{"label": "Open the folder map's source", "source": "material", "control": "data_sources",
             "href": f"#/p/{project.pid}/context?source=material",
             "why": "its record, who read it and when; it was taken when the project was brought in"},
            {"label": "Give a cut file in full", "control": "add_material", "href": f"#/p/{project.pid}/overview",
             "why": f"the reading budget is the request's ({MAX_SOURCE_CHARS:,} characters); a file added as "
                    "material in Project settings is read whole, signed"}]


def depth(project: Any) -> dict[str, Any]:
    """How deep the project's folder was read (see the module's notes)."""
    mp = project.read("material.json", None)
    adopted = project.path("adopted.json").exists() or project.meta.get("source_kind") in ("adopted", "attached")
    if not isinstance(mp, dict):
        if not adopted and project.path("repo.git").exists():
            return {"state": "built_here", "said": "Rihmasto built this repository itself; nothing was read from "
                                                   "outside.", "segments": [], "cut": [], "how": [], "whole": None}
        return {"state": "not_read", "said": "Not read yet: no folder map was made for this project.",
                "segments": [], "cut": [], "how": _how(project)[:1], "whole": None}
    rows = [r for r in mp.get("files") or [] if isinstance(r, dict)]
    t = mp.get("totals") or {}
    counts = _counts(project, mp, rows)
    whole = sum(counts.values())
    cut = _cut(rows)
    segments = [{"key": k, "label": LABELS[k], "count": counts[k]} for k in ACTIONS]
    return {"state": "read", "totals": {k: t.get(k) for k in ("read", "summarised", "listed", "skipped", "secrets",
                                                                "files", "chars", "budget")},
            "whole": whole, "segments": segments, "budget": _int(mp.get("budget")) or _int(t.get("budget")),
            "chars": _int(t.get("chars")), "cut": cut, "said": _said(counts, whole, cut), "how": _how(project)}


def _counts(project: Any, mp: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, int]:
    """Files per reading action; never looked at = past the scan's limit plus the inventory's files not mapped."""
    counts = dict.fromkeys(ACTIONS, 0)
    for r in rows:
        counts[_action(r)] = counts.get(_action(r), 0) + 1
    inv = project.read("inventory.json", None)
    whole_files = _int(inv.get("files")) if isinstance(inv, dict) else 0
    mapped = len(rows) + _int(mp.get("not_looked_at"))
    counts["never_looked"] = _int(mp.get("not_looked_at")) + max(0, whole_files - mapped)
    return counts


def _cut_for_budget(r: dict[str, Any]) -> bool:
    """Summarised because the budget cut it (kernel/material.py says "the budget: its first ..."), or given fewer
    characters than it has. A file summarised for its kind whose summary fits whole is not cut: its ``chars``
    count the heading too, so they can pass its ``of``."""
    why = str(r.get("why") or "").lower()
    return why.startswith("the budget") or _int(r.get("chars")) < _int(r.get("of"))


def _cut(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each file summarised to fit, with the share of it given (at most 100%), the least given first (never a
    secret's)."""
    out = []
    for r in rows:
        of = _int(r.get("of"))
        if r.get("action") == "summarised" and of and not _secret(r) and _cut_for_budget(r):
            given = min(100, round(_int(r.get("chars")) / of * 100))
            out.append({"path": r.get("path"), "given_pct": given, "why": r.get("why")})
    return sorted(out, key=lambda c: (c["given_pct"], str(c["path"])))


def _said(counts: dict[str, int], whole: int, cut: list[dict[str, Any]]) -> str:
    words = (("read", "read"), ("summarised", "summarised"), ("listed", "listed"), ("never_looked", "never looked at"))
    said = ", ".join(f"{counts[k]:,} {w}" for k, w in words if counts[k]) + f" of {_n(whole, 'file')}"
    if counts["secrets"]:
        said += f"; {counts['secrets']:,} that may hold secrets never read"
    if cut:
        said += "; " + ", ".join(f"{c['path']} given {c['given_pct']}%" for c in cut[:2])
    return said


def files(project: Any, action: str, offset: int = 0, limit: int = PAGE) -> dict[str, Any]:
    """One segment's files, a page at a time, in path order (stable). ValueError for an action not in ACTIONS."""
    if action not in ACTIONS:
        raise ValueError(f"no reading action {action!r}: one of {', '.join(ACTIONS)}")
    mp = project.read("material.json", None)
    rows = [r for r in (mp.get("files") or [] if isinstance(mp, dict) else []) if isinstance(r, dict)]
    picked = sorted((r for r in rows if _action(r) == action), key=lambda r: str(r.get("path") or "").lower())
    offset, limit = max(0, int(offset)), max(1, min(200, int(limit)))
    page = picked[offset:offset + limit]
    out = [{"path": r.get("path"), "why": r.get("why")} if action == "secrets" else
           {"path": r.get("path"), "size": r.get("size"), "why": r.get("why")} for r in page]
    note = None
    if action == "never_looked":
        note = ("Files past the scan's limit and files of the repository the folder map does not hold are counted, "
                "not named: read it again with a larger limit to name them.")
    return {"action": action, "label": LABELS[action], "offset": offset, "limit": limit, "total": len(picked),
            "files": out, "more": offset + len(page) < len(picked), "note": note}


__all__ = ["ACTIONS", "LABELS", "depth", "files"]
