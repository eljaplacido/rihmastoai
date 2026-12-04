"""How clear each view is for a person (M-015, FR-CLR1): every view of the cockpit's map scored against seven criteria,
read from files only (cockpit/ui_map.json, cockpit/static, kernel/scope_table.py, kernel/parity.py, docs/guides).

- R1 purpose: the view says what it is for, in a person's words (no internal names such as a module, a route or a
  requirement id);
- R2 actionable: at least one control of the map is on the view (its ``where`` names the view) and is drawn in the
  cockpit (its id is a ``data-control`` or ``control`` there), so each persona has something to do;
- R3 empty state: what shows when there is nothing yet is said in words (an ``EMPTY`` entry of words.js, or an
  ``emptyState("<view>"`` call);
- R4 scope: a view that carries a setting says whether it is platform-wide or this project's (kernel/scope_table.py
  names its place); a view that sets nothing meets it as it is;
- R5 not measured: a view of figures says not measured in words, never 0 (its module says "not measured");
- R6 Ask Rihma: one of its controls is done or read by Ask Rihma by rule (kernel/parity.py CHAT or READS);
- R7 guide: a guide in docs/guides names the view.

``score()`` returns one row per view ``{view, label, route, met, missing, score}`` (``score`` is how many of the seven
are met), worst first; ``fix(row)`` says the one next step for the first criterion missing. Nothing is written.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CRITERIA = {
    "R1": "says what it is for, in a person's words",
    "R2": "has something to do for the persona looking",
    "R3": "says in words what shows when there is nothing yet",
    "R4": "says whether a setting is platform-wide or this project's",
    "R5": "says not measured, never 0, where a figure is not known",
    "R6": "Ask Rihma does or reads it by rule",
    "R7": "a guide explains it",
}
FIXES = {
    "R1": "Say the view's purpose in the map in a person's words (cockpit/ui_map.json).",
    "R2": "Give the view a control in the map that the page draws (data-control), so a person can act there.",
    "R3": "Add the view's empty state in words (words.js EMPTY), what would show and how it gets there.",
    "R4": "Name the view's setting in kernel/scope_table.py, so it says platform-wide or this project's.",
    "R5": "Show not measured in words where a figure is not known (the shared not-measured chip), never 0.",
    "R6": "Give one of its controls an Ask Rihma rule (kernel/parity.py CHAT or READS).",
    "R7": "Name the view in a guide under docs/guides, with what it is for and how to use it.",
}
JARGON = re.compile(r"kernel/|\.py\b|\bFR-[A-Z]|\bjson\b|\bregex\b|\bpayload\b|\bstdlib\b|/api/", re.I)
FIGURES = re.compile(r"\b(figures?|scores?|counts?|charts?|trends?|metrics?|percent\w*|rates?|how many|numbers?)\b",
                     re.I)
SETS = re.compile(r"(^|_)(set|choose|config\w*|policy|preset|levels?|defaults?)(_|$)")   # a control that sets


@lru_cache(maxsize=1)
def _sources() -> dict[str, Any]:
    ui = json.loads((ROOT / "cockpit" / "ui_map.json").read_text(encoding="utf-8"))
    static = {p.stem: p.read_text(encoding="utf-8") for p in (ROOT / "cockpit" / "static").glob("*.js")}
    guides = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "docs" / "guides").glob("*.md")).lower()
    drawn = set(re.findall(r"""(?:data-control"?|control)\s*:\s*["']([a-z0-9_]+)["']""", "\n".join(static.values())))
    empty = re.search(r"const EMPTY = \{(.*?)\n\};", static.get("words", ""), re.S)
    empties = set(re.findall(r"^\s{2}([a-z_]+): \[", empty.group(1), re.M)) if empty else set()
    empties |= set(re.findall(r"""emptyState\(\s*["']([a-z_]+)["']""", "\n".join(static.values())))
    return {"ui": ui, "static": static, "guides": guides, "drawn": drawn, "empties": empties}


def _scoped() -> set[str]:
    from kernel import scope_table

    out: set[str] = set()
    for row in scope_table.SURFACES:
        for link in (row[4], row[5]):
            if link:
                out.add(str(link[0]))
    return out


def _by_rule() -> set[str]:
    from kernel import parity

    return set(parity.CHAT) | set(parity.READS)


COMMON = {"every", "project", "projects", "across", "settings", "delivery"}


def _controls_on(view: dict[str, Any], controls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The map's controls whose ``where`` names the view: its label, its id, or a word of its label of six letters or
    more ("Governance and delivery": the Governance page)."""
    label = str(view.get("label") or "").lower()
    words = {label, str(view["id"]).replace("_all", "").replace("_", " ")} - {""}
    words |= {w for w in re.findall(r"[a-z]{6,}", label) if w not in COMMON}
    return [c for c in controls if any(re.search(rf"\b{re.escape(w)}", str(c.get("where") or "").lower())
                                       for w in words)]


def _module_says(view_id: str, static: dict[str, str], pattern: re.Pattern[str]) -> bool:
    base = view_id.removesuffix("_all")
    return any(pattern.search(text) for name, text in static.items() if name == base or name.startswith(base))


def criteria(view: dict[str, Any], src: dict[str, Any], scoped: set[str], by_rule: set[str]) -> dict[str, bool]:
    """Each criterion met or not for one view of the map."""
    controls = _controls_on(view, src["ui"]["controls"])
    purpose = str(view.get("purpose") or "")
    vid = str(view["id"])
    sets = any(SETS.search(str(c["id"])) for c in controls)
    figures = bool(FIGURES.search(purpose))
    label = str(view.get("label") or "").lower()
    ids = {vid, vid.removesuffix("_all")}
    return {
        "R1": len(purpose) >= 20 and not JARGON.search(purpose),
        "R2": any(c["id"] in src["drawn"] for c in controls),
        "R3": bool(ids & src["empties"]),
        "R4": not sets or bool(ids & scoped) or any(w in purpose.lower() for w in ("platform", "all projects")),
        "R5": not figures or _module_says(vid, src["static"], re.compile(r"not measured", re.I)),
        "R6": any(c["id"] in by_rule for c in controls),
        "R7": bool(label) and any(w in src["guides"] for w in (f"**{label}**", f"{label} view")),
    }


def score(only: str | None = None) -> list[dict[str, Any]]:
    """Every view (or the one named by id or label), worst first: what it meets, what it misses and its score."""
    src = _sources()
    scoped, by_rule = _scoped(), _by_rule()
    rows = []
    for view in src["ui"]["views"]:
        if only and only.lower() not in (str(view["id"]).lower(), str(view.get("label") or "").lower()):
            continue
        got = criteria(view, src, scoped, by_rule)
        missing = [k for k, ok in got.items() if not ok]
        rows.append({"view": view["id"], "label": view.get("label") or view["id"], "route": view.get("route"),
                     "met": [k for k, ok in got.items() if ok], "missing": missing, "score": len(got) - len(missing)})
    return sorted(rows, key=lambda r: (r["score"], r["view"]))


def fix(row: dict[str, Any]) -> str | None:
    """The one next step for the view: the first criterion it misses, or None when it meets all seven."""
    return FIXES[row["missing"][0]] if row["missing"] else None


def find(words: str, project_open: bool = False) -> dict[str, Any] | None:
    """The view a person names ("the Health view", "Checks"): by its label (what is in brackets left out) or id first,
    then a synonym, the longest name winning; with a project open its project view before the page for every project.
    None when none is named."""
    low = f" {str(words or '').lower()} "
    best: tuple[int, int, int, dict[str, Any]] | None = None
    for view in _sources()["ui"]["views"]:
        label = re.sub(r"\s*\(.*?\)", "", str(view.get("label") or ""))
        names = [(2, label), (2, str(view["id"]).replace("_all", "").replace("_", " "))]
        names += [(1, str(n)) for n in view.get("synonyms", [])]
        here = int(("{pid}" in str(view.get("route") or "")) == project_open)
        for weight, n in names:
            n = n.lower().strip()
            if len(n) > 2 and re.search(rf"(?<![\w-]){re.escape(n)}(?![\w-])", low):
                key = (weight, len(n), here, view)
                if best is None or key[:3] > best[:3]:
                    best = key
    return best[3] if best else None


__all__ = ["CRITERIA", "FIXES", "criteria", "find", "fix", "score"]
