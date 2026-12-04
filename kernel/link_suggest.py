"""Suggested links: which epic each piece of work under no epic belongs to (FR-ROL1-AC-3).

kernel/epics.py lists the requirements under no epic, and kernel/epics_own.py the project's own items under none;
nobody said where they go. Here, by rule (no model):

- for each **requirement** under no epic, and each **own item** under no epic, the canon epic it most likely
  belongs to: by **shared code** first (an own item naming a requirement an epic holds; a requirement whose tasks
  depend on the tasks of an epic's requirements), then by **word overlap** between its words and the epic's (title,
  criterion, goal and the statements of its requirements);
- each suggestion says its confidence (high, medium or low, and the score) and why, and carries the ``link_epic``
  proposal a person confirms: the epic's requirements with this one added, signed on the same route as the Board's
  Link requirements. An own item that names no requirement is said with no proposal: its own files are its truth.

Reading writes nothing.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import epics as kepics
from kernel.graph_records import object_of as _d

WORD = re.compile(r"[a-zäöå][a-zäöå0-9]{3,}")
REQ = re.compile(r"\bR-\d{1,6}\b")
STOP = frozenset(("that", "this", "with", "from", "when", "then", "they", "their", "there", "have", "each", "into",
                  "what", "will", "must", "should", "could", "been", "were", "also", "only", "over", "under", "item",
                  "items", "epic", "epics", "story", "stories", "feature", "features"))
MIN_SCORE = 0.12


def _words(*texts: Any) -> set[str]:
    return {w for t in texts for w in WORD.findall(str(t or "").lower()) if w not in STOP}


def _epic_words(e: dict[str, Any], statements: dict[str, str]) -> set[str]:
    return _words(e.get("title"), e.get("criterion"), e.get("goal"),
                  *(statements.get(r, "") for r in e.get("requirements") or []))


def _overlap(mine: set[str], theirs: set[str]) -> float:
    if not mine or not theirs:
        return 0.0
    return len(mine & theirs) / (len(mine) * len(theirs)) ** 0.5


def _said(score: float) -> str:
    return "high" if score >= 0.6 else "medium" if score >= 0.3 else "low"


def _depends(project: Any) -> dict[str, set[str]]:
    """Each requirement's requirements through its tasks' dependencies (the contract)."""
    contract = _d(project.read("contract.json", None))
    req_of = {t["id"]: {str(c).rsplit("-AC-", 1)[0] for c in t.get("criteria") or []}
              for t in contract.get("tasks") or [] if isinstance(t, dict) and t.get("id")}
    out: dict[str, set[str]] = {}
    for t in contract.get("tasks") or []:
        if not isinstance(t, dict) or t.get("id") not in req_of:
            continue
        for r in req_of[t["id"]]:
            for d in t.get("depends_on") or []:
                out.setdefault(r, set()).update(req_of.get(d, set()))
    return out


def _best(words: set[str], codes: set[str], epics: list[dict[str, Any]],
          statements: dict[str, str]) -> tuple[dict[str, Any] | None, float, str]:
    best, score, why = None, 0.0, ""
    for e in epics:
        shared = codes & set(e.get("requirements") or [])
        if shared:
            s, w = 0.9, "it shares " + ", ".join(sorted(shared)) + f" with {e['id']}"
        else:
            common = words & _epic_words(e, statements)
            s = round(_overlap(words, _epic_words(e, statements)), 2)
            w = ("it shares the words " + ", ".join(sorted(common)[:5]) + f" with {e['id']}") if common else ""
        if s > score:
            best, score, why = e, s, w
    return best, score, why


def _row(kind: str, iid: str, title: str, e: dict[str, Any] | None, score: float, why: str,
         rid: str | None) -> dict[str, Any] | None:
    if e is None or score < MIN_SCORE:
        return None
    reqs = sorted({*(e.get("requirements") or []), rid}) if rid else None
    return {"item": {"kind": kind, "id": iid, "title": title[:240], "requirement": rid}, "epic": e["id"],
            "epic_title": e["title"], "confidence": _said(score), "score": score, "why": why,
            "propose": {"op": "link_epic", "args": {"epic": e["id"], "requirements": reqs}} if reqs else None,
            **({} if reqs else {"no_op": "it names no requirement: put it under its epic in its own files"})}


def _own_rows(loose: list[dict[str, Any]], canon: list[dict[str, Any]],
              statements: dict[str, str]) -> list[dict[str, Any] | None]:
    out = []
    for it in loose:
        text = f"{it.get('code') or ''} {it.get('title') or ''}"
        named = {x for x in REQ.findall(text) if x in statements}
        e, score, why = _best(_words(it.get("title")), named, canon, statements)
        out.append(_row("own", str(it["id"]), text.strip(), e, score, why, min(named) if named else None))
    return out


def suggest(project: Any) -> dict[str, Any]:
    """A suggested epic for each requirement and own item under no epic, with confidence, why and its proposal."""
    canon = kepics.epics(project)
    if not canon:
        return {"project": project.pid, "suggestions": [], "measured": False,
                "why": "this project has no epic yet, so there is nothing to link to",
                "how": "a business owner or product owner creates one (New epic on the Board, or ask Rihma)",
                "deciders": list(kepics.DECIDERS)}
    tree = kepics.tree(project)
    statements = {r["id"]: str(r.get("statement") or "") for r in kepics._requirements(project)}
    out: list[dict[str, Any] | None] = []
    deps = _depends(project)
    for r in tree.get("unlinked") or []:
        e, score, why = _best(_words(r.get("statement")), deps.get(r["id"], set()), canon, statements)
        out.append(_row("requirement", r["id"], f"{r['id']} {r.get('statement') or ''}", e, score, why, r["id"]))
    loose = (tree.get("own") or {}).get("loose") or []
    out += _own_rows(loose, canon, statements)
    found = sorted((s for s in out if s), key=lambda s: -s["score"])
    return {"project": project.pid, "suggestions": found, "measured": True, "deciders": list(kepics.DECIDERS),
            "unlinked": len(tree.get("unlinked") or []) + len(loose), "without": len(out) - len(found)}


__all__ = ["MIN_SCORE", "suggest"]
