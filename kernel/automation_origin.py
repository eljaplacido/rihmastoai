"""Why an automation exists, and why one reaches nothing (FR-AUM1, FB-0014; kernel/automation_map.py uses it).

- ``origin``: who set an automation up and from what: the origin it was set with, else read back from the records
  that set it up (the suggestion accepted, the watch set up), else the builder by its owner, marked ``derived``;
- ``origin_said``: that origin in one sentence, naming the suggestion by the label Rihma offered it with;
- ``versions``: each recorded version of it (``automation_set``), oldest first;
- ``orphan_said``: for an automation whose scope names only projects that were archived or removed since, why it
  never runs now and what to do (pause it, or point its scope at the project that took the work over);
- ``checked_origin``: the origin an automation is set with (``VIA``), checked, for kernel/automations.py's ``add``,
  which keeps it on the record (an edit keeps it as it is) and in its ``automation_set`` record (M-157).

Reading only, apart from checking an origin given.
"""

from __future__ import annotations

import re
from typing import Any

# Where an automation can come from: the builder or a template on the Automations page, Ask Rihma's add_automation,
# a description (Setup, ``rihmasto setup describe --save``), an accepted suggestion, a watch, a project's own sources
# read on a schedule, a connected signal source, the command line.
VIA = ("builder", "template", "chat", "describe", "suggestion", "watch", "sources", "signal_source", "cli")
_PID = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}\Z")


def checked_origin(given: Any, person: str, at: str) -> dict[str, Any]:
    """``{"origin": {via, ref, project, by, at}}`` for an automation being set, or ``{}`` when none is given. A
    plain string is its ``via``. One not from ``VIA``, a ``ref`` over 120 characters or a project that is not a
    plain id is refused, so the record never says where it came from wrongly."""
    if given in (None, "", {}):
        return {}
    o = {"via": given} if isinstance(given, str) else given
    if not isinstance(o, dict) or o.get("via") not in VIA:
        raise ValueError(f"an automation's origin is one of {', '.join(VIA)}")
    ref, project = o.get("ref"), o.get("project")
    if ref is not None and (not isinstance(ref, (str, int)) or isinstance(ref, bool) or len(str(ref)) > 120):
        raise ValueError("an origin's ref is a short id, at most 120 characters")
    if project is not None and not (isinstance(project, str) and _PID.match(project)):
        raise ValueError("an origin's project is a project id")
    return {"origin": {"via": o["via"], "ref": str(ref) if ref not in (None, "") else None,
                       "project": project or None, "by": person, "at": at}}


def _accepted_from(factory: Any, aid: str) -> dict[str, Any] | None:
    for p in factory.projects():
        kept = (p.read("automation_suggestions.json", {}) or {}).get("accepted") or {}
        for sid, row in kept.items():
            if isinstance(row, dict) and row.get("automation") == aid:
                return {"via": "suggestion", "ref": sid, "project": p.pid, "by": row.get("by"), "at": row.get("at"),
                        "derived": True}
    return None


def _watched_from(factory: Any, aid: str) -> dict[str, Any] | None:
    for p in factory.projects():
        w = p.read("watch.json", {}) or {}
        if any(isinstance(x, dict) and x.get("automation") == aid for x in w.get("parts") or []):
            by = w.get("by") or {}
            return {"via": "watch", "ref": "watch", "project": p.pid, "by": by.get("person"), "at": w.get("at"),
                    "derived": True}
    return None


def versions(factory: Any, aid: str) -> list[dict[str, Any]]:
    """Each version of an automation as recorded (``automation_set``), oldest first: when, by whom."""
    from kernel.learn import factory_project

    home = factory_project(factory, create=False)
    if home is None:
        return []
    return [{"version": r["event"]["payload"].get("version"), "at": r["event"].get("at"),
             "person": r["event"]["payload"].get("person"), "persona": r["event"]["payload"].get("persona"),
             "seq": r.get("seq")}
            for r in home.ledger().of_kind("automation_set") if r["event"]["payload"].get("id") == aid]


def origin(factory: Any, a: dict[str, Any]) -> dict[str, Any]:
    """Why an automation exists: the origin it was set with, else read back from the records that set it up (the
    suggestion accepted, the watch set up), else the builder by its owner. A read-back one says ``derived``."""
    given = a.get("origin")
    if isinstance(given, dict) and given.get("via"):
        return dict(given, derived=False)
    found = _accepted_from(factory, a["id"]) or _watched_from(factory, a["id"])
    if found:
        return found
    return {"via": "builder", "ref": None, "project": None, "by": (a.get("owner") or {}).get("person"),
            "at": a.get("at"), "derived": True}


def _suggestion_label(factory: Any, o: dict[str, Any]) -> str:
    """The suggestion's label as Rihma offered it ("Run its tests on every new commit"), else its id."""
    from kernel.automation_score import scan

    try:
        found = scan(factory.project(str(o.get("project"))))["suggestions"]
    except (KeyError, OSError, ValueError):
        found = []
    label = next((x.get("label") for x in found if x.get("id") == o.get("ref")), None)
    return f"“{label}”" if label else f"“{str(o.get('ref') or '').replace('_', ' ')}”"


def origin_said(factory: Any, o: dict[str, Any]) -> str:
    """The origin in one sentence."""
    who = o.get("by") or "someone"
    when = f" on {str(o['at'])[:10]}" if o.get("at") else ""
    said_as = _suggestion_label(factory, o) if o.get("via") == "suggestion" else ""
    words = {"suggestion": f"suggested by Rihma ({said_as}) and accepted by {who}{when}",
             "watch": f"part of the watch {who} set up{when}",
             "builder": (f"set up by {who}{when} in the builder" if not o.get("derived") else
                         f"set up by {who}{when} in the builder or from a template"),
             "template": f"set up by {who}{when} from a template" + (f" ({o['ref']})" if o.get("ref") else ""),
             "chat": f"set up by {who}{when} from Ask Rihma", "describe": f"described by {who}{when} and set up",
             "sources": f"set up by {who}{when} to read the project's own sources again",
             "signal_source": f"set up by {who}{when} when connecting the signal source"
                              + (f" {o['ref']}" if o.get("ref") else ""),
             "cli": f"set up by {who}{when} from the command line"}
    said = words.get(str(o.get("via")), f"set up by {who}{when} ({o.get('via')})")
    return said + (" (read back from the records that set it up)" if o.get("derived") else "")


def orphan_said(factory: Any, a: dict[str, Any]) -> str:
    """Why an automation reaches no project now: the projects its scope names are archived or removed."""
    named = [str(x) for x in (a.get("scope") or {}).get("projects") or []]
    gone = []
    for pid in named[:4]:
        try:
            meta = factory.project(pid).meta
        except (KeyError, OSError, ValueError):
            gone.append(f"{pid} (removed)")
            continue
        arch = meta.get("archived") if isinstance(meta.get("archived"), dict) else None
        gone.append(f"{meta.get('title') or pid} (archived on {str(arch.get('at'))[:10]})" if arch else
                    f"{meta.get('title') or pid}")
    which = ", ".join(gone) if gone else "no project its scope names"
    return (f"It reaches no project now, so it never runs: {which}. Pause it, or edit its scope to the project that "
            "took that work over.")


__all__ = ["VIA", "checked_origin", "origin", "origin_said", "orphan_said", "versions"]
