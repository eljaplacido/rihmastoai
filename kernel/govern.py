"""Governance and delivery, now against what it should be, per project (FR-GOV1; FB-0014).

The owner (2026-11-30): every view actionable for its persona, an exact and current snapshot per project, every
number traceable to its records, missing data said with its fix, and "per area a choice to only audit and trace,
or to enforce and apply". Eight areas of the cockpit govern how a project is built and delivered, and each answers
here in one shape:

- **assessment**: is the code assessed, recently and at the revision it is now, is the record intact, are its
  high findings decided (kernel/assess.py);
- **itops**: are the IT checks its solution type should have turned on, run and passing (kernel/itops.py);
- **posture**: is Gnomon set up in the project and how well its own files govern (kernel/gnomon_posture);
- **enforcement**: are review and hold levels as strict as the places it runs need (kernel/enforcement.py);
- **delivery**: can a change be followed from a report to its fix, its CI run, its release, its deploy target and
  where it runs (kernel/govern_trace.py);
- **ledger**: is the record of events intact and anchored, so a rewrite would show (kernel/ledger_anchor.py);
- **catalogue**: is the capability in use, in a pilot or proposed, and does it carry its proof (kernel/dashboard.py);
- **hitl**: do the people who must answer answer in time, and is each check family's level as the stages need
  (kernel/govern_hitl.py, over kernel/hitl.py).

Each area gives **items**: what it is (``label``), how it is ``now``, how it ``should`` be, a scorecard state
(kernel/scorecard.py STATES), the reason, a cockpit link to the evidence, the record it rests on (``ref``: an id
the drill drawer opens with its ledger trail), the file it is kept in, the fix Rihma proposes (a kernel/fixes.py
id) and the Ask Rihma line that answers it. The readers are kernel/govern_reads.py, kernel/govern_trace.py and
kernel/govern_hitl.py.

**Audit or enforce, per area.** ``audit`` (the default): Rihma shows, traces and suggests; nothing is held.
``enforce``: what is not as it should be in that area is a finding of its check family when a change crosses into
an environment (kernel/enforcement_guard.py ``findings``), so the family's enforcement level decides there (a note,
a review, or a hold until a person decides), and Rihma's fixes for the area lead its suggestions. The platform sets
a default for every project; a project may set its own; each says which scope it comes from. For the enforcement
area itself the choice is its levels: audit is "advise everywhere", enforce is "free in development, reviewed in
testing, enforced in production" (kernel/enforcement.py PRESETS). Every change is signed and recorded.

Reading writes nothing; the reads are kept for a short while per project, keyed by its records' files.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import PERSONAS, is_person
from kernel.store import updating_json

AREAS: dict[str, dict[str, Any]] = {
    "assessment": {"title": "Assessment", "view": "assessment", "family": "security",
                   "personas": ("developer", "compliance", "it"),
                   "question": "Is the code assessed now, and are its serious findings decided?"},
    "itops": {"title": "IT checks", "view": "itops", "family": "quality", "personas": ("it", "operations"),
              "question": "Are the checks its kind of solution needs turned on, run and passing?"},
    "posture": {"title": "Gnomon safety", "view": "gnomon_posture", "family": "governance",
                "personas": ("developer", "it", "ai_architect"),
                "question": "Is Gnomon set up here, and how well do its own files govern the agents?"},
    "enforcement": {"title": "Enforcement", "view": "enforcement", "family": None,
                    "personas": ("compliance", "it", "business_owner"),
                    "question": "Are reviews and holds as strict as the places it runs need?"},
    "delivery": {"title": "Releases and destinations", "view": "releases", "family": "quality",
                 "personas": ("operations", "developer", "business_owner"),
                 "question": "Can a fix be followed from the report to where it runs?"},
    "ledger": {"title": "Ledger and evidence", "view": "ledger", "family": "governance",
               "personas": ("compliance", "it"),
               "question": "Is the record of events intact and anchored, so a rewrite would show?"},
    "catalogue": {"title": "Catalogue", "view": "catalogue", "family": "governance",
                  "personas": ("business_owner", "product_owner"),
                  "question": "Is it in use, in a pilot or proposed, and does it carry its proof?"},
    "hitl": {"title": "People in the loop", "view": "loop", "family": "governance",
             "personas": ("compliance", "business_owner", "product_owner"),
             "question": "Do the people who must answer answer in time, and is each family's level as the stages "
                         "need?"},
}
MODES = ("audit", "enforce")
MODE_WORDS = {
    "audit": ("Audit and trace", "Rihma shows, traces and suggests here; nothing is held."),
    "enforce": ("Enforce and apply", "What is not as it should be here is a finding when a change enters an "
                                     "environment, so its enforcement level notes, reviews or holds it; Rihma's "
                                     "fixes for it come first."),
}
SETTERS = ("business_owner", "it", "compliance", "developer")   # as kernel/enforcement.py SETTERS
FILE = "governance.json"
KIND = "governance_mode_set"
PROBLEM = ("failing", "look", "gap", "not_measured")
STATE_SAID = {"suggested": "Rihma suggests it", "unavailable": "cannot be read here"}
CACHE_S = 60

_CACHE: dict[tuple[str, str, str], tuple[float, Any, list[dict[str, Any]]]] = {}
_LOCK = threading.Lock()


def item(key: str, label: str, state: str, now: str, should: str, *, why: str = "", href: str | None = None,
         ref: str | None = None, source: str | None = None, fix: str | None = None, ask: str | None = None,
         count: int | None = None, args: dict[str, Any] | None = None) -> dict[str, Any]:
    """One thing an area measures on a project: how it is now and how it should be, with its evidence and fix.
    ``args`` are the fix's arguments on this project (its operation's), kept with the item."""
    return {"key": key, "label": label, "state": state, "now": now, "should": should, "why": why or now,
            "href": href, "ref": ref, "source": source, "fix": fix, "ask": ask, "count": count,
            "fix_args": dict(args or {})}


def link(pid: str, view: str, **query: str) -> str:
    from kernel.scorecard import href

    return href(pid, view, **query)


# -- the choice: audit or enforce ------------------------------------------------------------------------------------

def _platform(factory: Any) -> Any:
    from kernel.learn import factory_project

    return factory_project(factory, create=False)


def _modes_of(project: Any) -> dict[str, Any]:
    doc = project.read(FILE, {}) if project is not None else {}
    modes = doc.get("modes") if isinstance(doc, dict) else None
    return modes if isinstance(modes, dict) else {}


def mode(factory: Any, project: Any, area: str) -> dict[str, Any]:
    """The area's mode on the project, with the scope it comes from: the project's own, the platform's, or the
    default (audit). The enforcement area's mode is read from its levels."""
    if area == "enforcement":
        return _enforcement_mode(factory, project)
    own = _modes_of(project).get(area) if project is not None and not project.pid.startswith("_") else None
    plat = _modes_of(_platform(factory)).get(area)
    chosen, scope = ((own, "project") if isinstance(own, dict) else (plat, "platform") if isinstance(plat, dict)
                     else ({"mode": "audit"}, "default"))
    m = picked if (picked := chosen.get("mode")) in MODES else "audit"
    return {"mode": m, "scope": scope, "label": MODE_WORDS[m][0], "means": MODE_WORDS[m][1],
            "by": chosen.get("by"), "at": chosen.get("at")}


def _enforcement_mode(factory: Any, project: Any) -> dict[str, Any]:
    from kernel import enforcement as ke

    target = None if project is None or project.pid.startswith("_") else project
    cells = ke.grid(factory, target)
    raised = [c for c in cells if ke.RANK[c["level"]] > ke.RANK["advise"]]
    scopes = {c["scope"] for c in raised} or {c["scope"] for c in cells}
    scope = "project" if "project" in scopes else "platform" if "platform" in scopes else "default"
    m = "enforce" if raised else "audit"
    means = (f"{len(raised)} of {len(cells)} levels review or hold. " if raised else "Every level advises. ")
    return {"mode": m, "scope": scope, "label": MODE_WORDS[m][0], "means": means + MODE_WORDS[m][1],
            "by": None, "at": None}


def _checked(area: str, wanted: str, person: str, persona: str) -> None:
    """Refuse an unknown area or mode, and anyone who is not a named person allowed to choose."""
    if area not in AREAS:
        raise ValueError(f"no governance area {area!r}; the areas are {', '.join(AREAS)}")
    if wanted not in MODES:
        raise ValueError(f"a mode is {' or '.join(MODES)}")
    if not is_person(person) or persona not in PERSONAS:
        raise DecisionRefused(f"{person!r} is not a person: a governance mode is set by a named person")
    if persona not in SETTERS:
        raise DecisionRefused(f"a {persona} may not set how an area is governed; a {', '.join(SETTERS)} may")


def _set_levels(factory: Any, project: Any, wanted: str, person: str, persona: str, reason: str) -> dict[str, Any]:
    """The enforcement area's mode as its levels' preset (kernel/enforcement.py PRESETS)."""
    from kernel import enforcement as ke

    preset = {"enforce": "split", "audit": "advise"}[wanted]
    return ke.set_levels(factory, project, preset=preset, person=person, persona=persona,
                         reason=reason or f"governance: {wanted}")


def set_mode(factory: Any, project: Any, area: str, wanted: str, *, person: str, persona: str,
             reason: str = "") -> dict[str, Any]:
    """Set an area's mode on a project (or, for Rihmasto's own records, the platform's default), signed and
    recorded. The enforcement area applies its levels' preset instead (kernel/enforcement.py set_levels)."""
    from kernel.learn import factory_project

    _checked(area, wanted, person, persona)
    platform = project is None or project.pid.startswith("_")
    if area == "enforcement":
        out = _set_levels(factory, None if platform else project, wanted, person, persona, reason)
        clear_cache()
        return {"area": area, "mode": mode(factory, project, area), "levels": out}
    target = factory_project(factory) if platform else project
    entry = {"mode": wanted, "by": person.strip(), "persona": persona, "at": factory.clock.stamp(),
             "reason": str(reason or "")[:300]}
    with updating_json(target.path(FILE), {}) as doc:
        before = (doc.get("modes") or {}).get(area, {}).get("mode", "audit")
        doc["modes"] = dict(doc.get("modes") or {}) | {area: entry}
    target.log(KIND, {"area": area, "mode": wanted, "before": before, "scope": "platform" if platform else "project",
                      "person": person.strip(), "persona": persona, "reason": entry["reason"]})
    clear_cache()
    return {"area": area, "mode": mode(factory, project, area)}


# -- reading an area -------------------------------------------------------------------------------------------------

def _readers() -> dict[str, Callable[[Any, Any], list[dict[str, Any]]]]:
    from kernel import govern_hitl, govern_reads, govern_trace

    return {"assessment": govern_reads.assessment, "itops": govern_reads.itops, "posture": govern_reads.posture,
            "enforcement": govern_reads.enforcement, "delivery": govern_trace.items, "ledger": govern_reads.ledger,
            "catalogue": govern_reads.catalogue, "hitl": govern_hitl.items} | _MORE.READERS


# What an area's read rests on: a read is kept while none of these changed (and for CACHE_S, or KEEP_S for the
# delivery trace, whose deploy files and git history change far less often than the ledger).
STAMPS = {"delivery": ("checks/results.json", "repo.git/packed-refs", "repo.git/refs/remotes/upstream", "releases",
                       "envs", "ops", "../../heal/feedback.json"),
          "hitl": ("ledger.jsonl", FILE, "hitl.json", "enforcement.json", "../_factory/hitl_settings.json",
                   "../_factory/enforcement.json")}
STAMP = ("ledger.jsonl", FILE, "assessments/index.json", "assessments/filed.json", "checks.json", "enforcement.json",
         "gnomon_posture.json")
KEEP_S = {"delivery": 300}
# Seven more areas, each read from its scorecard: Health, Data, the Square, Insights, the Knowledge graph, the Board and
# the agents' rules (kernel/govern_areas_more.py, FR-GVA1); set to enforce, their failing items are guard findings too.
_MORE = __import__("kernel.govern_areas_more", fromlist=["AREAS"])
AREAS.update(_MORE.public())
STAMPS.update(_MORE.STAMPS)


def _stamp(project: Any, area: str) -> str:
    """What changes when the records an area's read rests on do."""
    parts = []
    for name in STAMPS.get(area, STAMP):
        try:
            st = project.path(*name.split("/")).stat()
            parts.append(f"{st.st_size}:{st.st_mtime_ns}")
        except OSError:
            parts.append("-")
    return "|".join(parts)


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()


def items(factory: Any, project: Any, area: str, *, fresh: bool = False) -> list[dict[str, Any]]:
    """The area's items on the project (an empty list when the area does not apply to it), read now or kept from a
    recent read of the same records (``STAMPS``). A reader that fails says so as one unavailable item."""
    if area not in AREAS:
        raise KeyError(f"no governance area {area!r}; the areas are {', '.join(AREAS)}")
    key, stamp = (str(factory.home), project.pid, area), _stamp(project, area)
    with _LOCK:
        kept = _CACHE.get(key)
    if kept and not fresh and kept[1] == stamp and time.monotonic() - kept[0] < KEEP_S.get(area, CACHE_S):
        return [dict(i) for i in kept[2]]
    try:
        got = _readers()[area](factory, project)
    except Exception as exc:  # noqa: BLE001 - one unreadable record says so, never takes the view down
        got = [item("_unread", AREAS[area]["title"], "unavailable", f"could not be read ({type(exc).__name__})",
                    "readable records", why=f"{AREAS[area]['title']} could not be read on this project: {exc}"[:300])]
    with _LOCK:
        _CACHE[key] = (time.monotonic(), stamp, got)
    return [dict(i) for i in got]


def worst(rows: list[dict[str, Any]]) -> str:
    from kernel.scorecard import worst as w

    return w(r["state"] for r in rows)


def _said(title: str, rows: list[dict[str, Any]], bad: list[dict[str, Any]]) -> str:
    """The area's state in one sentence: what is not as it should be first, then what Rihma suggests."""
    other = [r for r in rows if r["state"] in STATE_SAID]
    if not rows:
        return f"{title} does not apply to this project."
    if all(r["state"] == "na" for r in rows):
        return str(rows[0]["why"])
    if bad:
        more = "; ..." if len(bad) > 3 else "."
        return (f"{len(bad)} of {len(rows)} not as they should be: "
                + "; ".join(f"{r['label'].lower()}: {r['now']}" for r in bad[:3]) + more)
    if other:
        return "; ".join(f"{r['label']}: {r['now']} ({STATE_SAID[r['state']]})" for r in other[:2]) + "."
    return f"All {len(rows)} as they should be."


def area(factory: Any, project: Any, key: str, *, fresh: bool = False) -> dict[str, Any]:
    """One area on one project: its question, mode, items, the worst state, and its lines in words."""
    rows = items(factory, project, key, fresh=fresh)
    meta = AREAS[key]
    bad = [r for r in rows if r["state"] in PROBLEM]
    m = mode(factory, project, key)
    said = _said(meta["title"], rows, bad)
    if m["mode"] == "enforce" and bad and meta["family"]:
        said += " Enforced: these are findings when a change enters an environment."
    return {"area": key, "title": meta["title"], "question": meta["question"], "view": meta["view"],
            "family": meta["family"], "mode": m, "items": rows, "state": worst(rows) if rows else "na",
            "said": said, "problems": len(bad)}


def project_view(factory: Any, project: Any, *, only: str | None = None) -> dict[str, Any]:
    """Every area (or one) on the project."""
    keys = [only] if only else list(AREAS)
    areas = [area(factory, project, k) for k in keys]
    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "areas": areas,
            "modes": {a["area"]: a["mode"] for a in areas}}


def findings(project: Any) -> dict[str, list[str]]:
    """What the areas in enforce mode find on the project, by enforcement family, for kernel/enforcement_guard.py:
    only an area a person set to enforce has a say there, and only its items that are not as they should be."""
    out: dict[str, list[str]] = {}
    factory = project.factory
    for key, meta in AREAS.items():
        if not meta["family"] or key == "delivery":
            continue          # the delivery trace is read, never held on: its hops are the project's own pipeline
        if mode(factory, project, key)["mode"] != "enforce":
            continue
        for r in items(factory, project, key):
            if r["state"] in ("failing", "look", "gap"):
                out.setdefault(meta["family"], []).append(f"{meta['title'].lower()}: {r['label'].lower()}: "
                                                          f"{r['now']}"[:200])
    return out


__all__ = ["AREAS", "FILE", "KIND", "MODES", "MODE_WORDS", "SETTERS", "area", "clear_cache", "findings", "item",
           "items", "link", "mode", "project_view", "set_mode", "worst"]
