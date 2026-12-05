"""Ask Rihma about the board kept outside git (FR-STA1-AC-18): what is on it, its data model, its statuses, and its
export imported, by rule from kernel/external_board.py.

- "what's on the external board?": its items as last read, per column with their own words, how fresh, and the next
  step (read it again, import its export, link it);
- "what is the board's data model?", "which statuses does it use?": the collections, fields, status vocabularies and
  epic stages the skill or document that names the board says, and that the board is the status master;
- "import the board export": with the export pasted in the question (JSON), ``import_external_board`` is proposed
  with it; without, it says how (the External board drawer's Import its export takes a pasted text or a file).
"""

from __future__ import annotations

import json
import re
from typing import Any

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "import_external_board": ("Import the board's export", "POST", "/api/projects/{pid}/board/external/import",
                              ("data",), ("data", "format", "url"), "extboard_import"),
}
BOARD = r"(?:external|studio|outside|team'?s?|their|our|jira|linear|tracker|artifact)\s+(?:board|tracker)|" \
        r"board (?:kept )?outside(?: git)?"    # "what's on the board?" is the Board's own (kernel/status_chat.py)
WHAT = re.compile(rf"\bwhat(?:'s| is| are)? (?:on|in) (?:the )?(?:{BOARD})\b", re.I)
MODEL = re.compile(r"\bdata model\b|\bwhich (?:statuses|status words|states|columns)\b|"
                   r"\b(?:statuses|status words|stages|collections|fields)\b.{0,30}\b(?:use|uses|has|have|keep)\b",
                   re.I)
IMPORT = re.compile(r"\bimport\b.{0,30}\b(?:export|board)\b", re.I)
SCOPE = re.compile(rf"\b(?:{BOARD})\b|\bboard\b", re.I)
WRITERS = ("developer", "product_owner", "it", "business_owner")


def _base(project: Any, control: str) -> dict[str, Any]:
    return {"navigate": {"route": f"#/p/{project.pid}/overview", "control": control}, "dropped": [], "sources": [],
            "by": "rule", "matches": [control]}


def pasted(q: str) -> str | None:
    """A JSON export pasted in the question, when it holds items."""
    at = min([i for i in (q.find("["), q.find("{")) if i >= 0], default=-1)
    if at < 0:
        return None
    text = q[at:].strip()
    try:
        doc = json.loads(text)
    except ValueError:
        return None
    from kernel.work_structures import _records

    return text if any(kind != "epics" and recs for kind, recs in _records(doc)) else None


def _model_said(view: dict[str, Any]) -> str:
    m = view.get("model")
    if not m:
        return ("No data model is read yet: no skill or document of the project names the board with its "
                "collections and statuses.")
    colls = "; ".join(f"{c['name']} ({', '.join(c['fields'][:8])})" for c in m.get("collections") or [])
    sts = "; ".join(f"{k}: {' | '.join(v)}" for k, v in (m.get("statuses") or {}).items())
    said = [f"The board's data model, read from {m.get('path')}:"]
    if colls:
        said.append(f"collections {colls}.")
    if sts:
        said.append(f"Statuses {sts}.")
    if m.get("stages"):
        said.append("Epic stages " + " -> ".join(m["stages"]) + ".")
    if m.get("code_pattern"):
        said.append(f"Item codes look like {m['code_pattern']}.")
    said.append("The board is the status master: its own words are kept, never a parallel status.")
    return " ".join(said)


def _items_said(view: dict[str, Any]) -> str:
    snap = view.get("snapshot")
    items = view.get("items") or []
    if not snap:
        return "Nothing of the board is read yet (not measured)."
    by_col: dict[str, int] = {}
    for it in items:
        by_col[it["column"]] = by_col.get(it["column"], 0) + 1
    cols = ", ".join(f"{n} {c.replace('_', ' ')}" for c, n in by_col.items())
    top = "; ".join(f"{it.get('code') or ''} {it['title']} ({it.get('status') or 'no word'})".strip()
                    for it in items if it["column"] != "done")[:400]
    return (f"{snap['count']} items read {str(snap.get('at'))[:16]} ({snap.get('via')}): {cols}." +
            (f" Open: {top}." if top else ""))


def _import(factory: Any, p: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import assistant_ops

    data = pasted(q)
    if data is None:
        return _base(p, "extboard_import") | {"propose": [], "answer": (
            "Export the board's items (JSON, or CSV with a header row), then open the External board on the "
            "status card and use Import its export: paste it or choose its file. Or paste the JSON here after "
            "\"import the board export\".")}
    if persona not in WRITERS:
        return _base(p, "extboard_import") | {"propose": [], "answer": (
            f"Importing is a developer's, product owner's or IT's act, not a {persona.replace('_', ' ')}'s.")}
    prop = assistant_ops.proposal(factory, "import_external_board", {"project": p.pid, "data": data,
                                                                     "format": "json"},
                                  persona=persona, project=p, summary="Import the pasted board export")
    return _base(p, "extboard_import") | {"propose": [x for x in [prop] if x], "answer": (
        "This imports the pasted export: its items keep their own status words, put in columns by the link's "
        "status map, else the board's data model. Confirm below.")}


def _next(view: dict[str, Any]) -> str:
    if not view.get("snapshot"):
        return ("Next: import its export (Import its export on the External board drawer), or link the board to read "
                "it itself.")
    if view["link"]["linked"]:
        return "Next: is the board in step? Ask, or open the External board panel on the Board."
    return "Next: link the board so Rihmasto keeps it in step (the External board panel on the Board)."


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The external board's own answer, or its import proposed; None when the question is not its own."""
    from kernel import external_board
    from kernel.status_chat import _project

    q = str(question or "")
    if not (WHAT.search(q) or (MODEL.search(q) and SCOPE.search(q)) or IMPORT.search(q)):
        return None
    p = _project(factory, project, q)
    if p is None:
        return None
    if IMPORT.search(q):
        return _import(factory, p, persona, q)
    view = external_board.view(p)
    said = _model_said(view) if MODEL.search(q) else _items_said(view)
    return _base(p, "extboard_model") | {"answer": f"{said} {_next(view)}", "propose": []}


__all__ = ["OPS", "answer", "pasted"]
