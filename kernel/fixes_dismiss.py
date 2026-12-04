"""Dismiss everywhere (FR-FIX1): a suggestion that fits several projects is dismissed on all of them, or on those a
person ticks, with one signature, from Rihma suggests or Ask Rihma.

A fix may say how it is dismissed on one project (``Fix.dismiss``, an operation of kernel/assistant_ops.py: an
automation suggestion's is ``dismiss_suggestion``, a group of related projects' is ``dismiss_project_group``).
``dismiss`` runs that operation on each project as fixes are applied (kernel/fixes.py ``apply``): signed once, each
project through its own route and its own rights check, a refusal said while the others go on, recorded on each
project (``fix_dismissed``, beside the route's own record) and once for the batch on the factory's ledger
(``fixes_dismissed``). A dismissed suggestion is not offered again on that project until it is set up by hand.

``answer`` is Ask Rihma's rule for "stop suggesting weekly summaries": it finds the suggestion by its words among the
ranked fixes (Automations' first) and proposes ``dismiss_fixes`` for every project it fits, for a person to confirm.
Nothing is written until a person confirms.
"""

from __future__ import annotations

import dataclasses
import re
from collections.abc import Callable, Iterable
from typing import Any

from kernel import fixes as kfixes

DISMISSED = ("fix_dismissed", "fixes_dismissed", "dismissed")
CANNOT = "this suggestion cannot be dismissed here"
# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "dismiss_fixes": ("Dismiss Rihma's suggestion on every project it fits", "POST", "/api/fixes/dismiss", ("fixes",),
                      ("fixes", "projects", "skip"), "fixes_dismiss"),
}
STOP = re.compile(r"\b(stop suggesting|don'?t suggest|do not suggest|no more suggestions? (of|for|about)|"
                  r"dismiss\b.{0,60}\b(everywhere|for all|on all|on every)|not now for all|"
                  r"hide\b.{0,40}\bsuggestions?\b.{0,20}\beverywhere|älä ehdota)", re.I)
_SMALL = {"the", "a", "an", "to", "of", "on", "for", "and", "or", "in", "it", "its", "my", "me", "all", "every",
          "everywhere", "stop", "suggesting", "suggest", "suggestion", "suggestions", "dismiss", "don", "dont", "do",
          "not", "now", "please", "projects", "project", "hide", "this", "that", "more", "about", "älä", "ehdota"}


def dismissals(factory: Any, fixes: Iterable[kfixes.Fix | str], projects: Iterable[str] | None = None) -> list[
        kfixes.Fix]:
    """The fixes named, each made into its dismissal: the same projects and arguments, its dismiss operation.
    ValueError for a fix with none."""
    chosen = kfixes._chosen(factory, fixes, None if projects is None else list(projects))
    none = [f.id for f in chosen if not f.dismiss]
    if none:
        raise ValueError(f"{CANNOT}: {', '.join(none)}")
    return [dataclasses.replace(f, op=f.dismiss, dismiss="") for f in chosen]


def dismiss(factory: Any, fixes: Iterable[kfixes.Fix | str], *, person: str, persona: str, run: Callable[..., Any],
            projects: Iterable[str] | None = None, skip: Iterable[Any] = (), progress: Any = None,
            guard: Any = None) -> dict[str, Any]:
    """Dismiss the fixes on every project they fit (or these ``projects``), signed once by ``person``."""
    projects = None if projects is None else list(projects)
    chosen = dismissals(factory, fixes, projects)
    more = {"guard": guard} if guard is not None else {}
    return kfixes.apply(factory, chosen, person=person, persona=persona, run=run, projects=projects, skip=skip,
                        progress=progress, record=DISMISSED, **more)


def _words(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-zåäö0-9]+", text.lower()):
        if w in _SMALL or len(w) < 3:
            continue
        # summaries and summary, watches and watch: one word
        out.add(w[:-3] + "y" if w.endswith("ies") else w[:-2] if w.endswith("ches") else
                w[:-1] if w.endswith("s") and len(w) > 4 else w)
    return out


def _matched(rows: list[dict[str, Any]], question: str) -> dict[str, Any] | None:
    """The fix whose title or kind the question names by its significant words, Automations' first."""
    said = _words(STOP.sub(" ", question))
    if not said:
        return None
    best, score = None, 0
    for row in sorted((r for r in rows if r.get("dismiss")), key=lambda r: r.get("area") != "automations"):
        have = _words(f"{row['title']} {row.get('kind', '').replace('_', ' ')}")
        hit = len(said & have)
        if hit > score:
            best, score = row, hit
    return best


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Ask Rihma's "stop suggesting X": the suggestion on every project it fits, proposed to dismiss; None when the
    question is not this rule's."""
    q = str(question or "")
    if not STOP.search(q):
        return None
    from kernel import assistant_ops, fixes_hub
    from kernel.learn import FACTORY_PID

    here = project if project is not None and project.pid != FACTORY_PID else None
    row = _matched(fixes_hub.suggest(factory), q)
    if row is None:
        return None
    pids = [here.pid] if here is not None and here.pid in row["projects"] else row["projects"]
    names = ", ".join(_title(factory, p) for p in pids[:6]) + (f" and {len(pids) - 6} more" if len(pids) > 6 else "")
    n = len(pids)
    p = assistant_ops.proposal(factory, "dismiss_fixes", {"fixes": [row["id"]], "projects": pids}, persona=persona,
                               summary=f"Stop suggesting {row['title']}: {n} project{'s' if n != 1 else ''}")
    text = (f"I stop suggesting {row['title']} on {n} project{'s' if n != 1 else ''}: {names}. Confirm below: it is "
            "signed once, each project records its dismissal, and it is not offered there again until you set it "
            "up by hand." if p else f"{row['title']} cannot be dismissed as {persona}: open Rihma suggests.")
    return {"answer": text, "navigate": {"route": "#/automations" if row.get("area") == "automations" else
                                         "#/projects", "control": "fixes_dismiss"},
            "propose": [p] if p else [], "dropped": [], "sources": [], "by": "rule", "matches": ["fixes_dismiss"],
            "fixes": [row]}


def _title(factory: Any, pid: str) -> str:
    try:
        return str(factory.project(pid).meta.get("title") or pid)
    except KeyError:
        return pid


__all__ = ["CANNOT", "DISMISSED", "OPS", "STOP", "answer", "dismiss", "dismissals"]
