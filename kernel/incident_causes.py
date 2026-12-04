"""Open incidents grouped by their cause, and resolved together with one signature (FR-HEAL1-AC-14).

Every check incident carries the ``cause`` of the run that opened it (kernel/health_causes.py, F6), and every
incident a ``class`` (kernel/immune.py ``classify``). Twelve incidents of one cause (the automatic checks on GitHub
failing on six projects, each opened again on every run) were twelve rows on the Incidents page, each with its own
"This fixed it". Here they are one group:

- ``groups(factory, pid=None)``: the open incidents (open or investigating) of the live projects (an archived
  project's are nobody's to act on), grouped by ``cause`` or, with none, by ``class``. Each group says its title,
  tone and realness, how many incidents and occurrences, the projects with their incident ids, the oldest one's age,
  which incidents' checks still fail on their last run, whether the group can be resolved now, the cause's fix in
  words and where it is acted on. Worst realness first, then the most incidents.
- ``resolve(factory, group, ..., project=None)``: every open incident of the group (of one project's, when the
  view it was shown on is that project's) resolved, signed by one named person with a
  persona, each with ``how`` an explanation (kernel/incidents.py ``resolve``: one ``incident_resolved`` record each,
  and immune memory counts the same fingerprint on one remedy). An incident whose check still fails is left out with
  its words, unless ``anyway`` with a note saying why. One ``incidents_resolved_by_cause`` record in the factory's
  ledger says the group, the incidents resolved, the ones left and who signed.

Reading writes nothing.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel import health_causes as hc
from kernel import incidents as inc
from kernel.people import PERSONAS, is_person

OPEN = ("open", "investigating")
ALL = 100000
REALNESS_OF = {"project bug": "real", "rihmasto bug": "real", "external": "look", "user setup": "setup",
               "unknown": "look"}
LEDGER_EVENT = "incidents_resolved_by_cause"


class CauseRefused(ValueError):
    """A resolve by cause the rules refuse: no such group, no person, or every incident left out (with why)."""


def _class(doc: dict[str, Any]) -> dict[str, Any]:
    from kernel import immune

    cid = doc.get("class") or immune.classify(doc)["id"]
    return next((c for c in immune.CLASSES if c["id"] == cid), immune.UNKNOWN | {"id": cid})


def _key(doc: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """The group an incident belongs to: its cause when it has one Health knows, else its class."""
    cause = hc.of(doc.get("cause"))
    if cause is not None:
        return f"cause.{cause.id}", {"by": "cause", "cause": cause.id, "title": cause.title, "realness":
                                     cause.realness, "fix": cause.fix, "means": cause.means}
    cls = _class(doc)
    realness = "setup" if cls.get("not_measured") else REALNESS_OF.get(str(cls.get("classification")), "look")
    title = cls.get("title") or inc.KIND_WORDS.get(str(doc.get("kind")), "Something went wrong")
    first = next((r.get("label") for r in cls.get("remedies") or [] if r.get("id") != "investigate"), None)
    fix = cls.get("explain") or ""
    fix = f"{fix} First remedy: {first}." if first else fix or "Investigate one with Rihma; the rest share its fix."
    return f"class.{cls['id']}", {"by": "class", "cause": None, "title": title, "realness": realness,
                                  "fix": fix.strip(), "means": cls.get("explain") or ""}


def _age(at: str | None, now: dt.datetime) -> tuple[float | None, str]:
    from kernel.data_sources import age_days, age_said

    days = age_days(at, now)
    return days, ("opened " + age_said(days)) if days is not None else "opened at an unknown time"


def open_incidents(factory: Any, pid: str | None = None) -> list[dict[str, Any]]:
    """The open incidents of the live projects (and the platform's), or of one project; never an archived one's."""
    gone = inc.archived_pids(factory)
    rows = inc.incidents(factory, pid=pid, limit=ALL)
    return [d for d in rows if d["state"] in OPEN and d.get("project") not in gone]


def _title(factory: Any, pid: str | None) -> str:
    if not pid:
        return "Platform"
    try:
        return str(factory.project(pid).meta.get("title") or pid)
    except KeyError:
        return pid


def _group(factory: Any, gid: str, head: dict[str, Any], docs: list[dict[str, Any]], pid: str | None,
           now: dt.datetime) -> dict[str, Any]:
    by_project: dict[str, list[str]] = {}
    failing = []
    for d in docs:
        by_project.setdefault(d.get("project") or "", []).append(d["id"])
        check = inc.still_failing(factory, d)
        if check:
            failing.append({"id": d["id"], "project": d.get("project"), "check": check})
    oldest = min((str(d.get("opened") or "") for d in docs), default="") or None
    days, said = _age(oldest, now)
    n = len(docs)
    return {"id": gid, **head, "tone": hc.TONE[head["realness"]], "realness_said": hc.REALNESS_WORDS[head["realness"]],
            "count": n, "repeats": sum(int(d.get("count") or 1) for d in docs),
            "projects": [{"project": p or None, "title": _title(factory, p or None), "ids": ids}
                         for p, ids in sorted(by_project.items(), key=lambda kv: (-len(kv[1]), kv[0]))],
            "incidents": [{"id": d["id"], "project": d.get("project"), "summary": d.get("summary"),
                           "count": int(d.get("count") or 1), "opened": d.get("opened"), "state": d["state"]}
                          for d in docs],
            "oldest": oldest, "age_days": days, "age_said": said, "still_failing": failing,
            "resolvable": not failing, "resolvable_count": n - len(failing),
            "href": f"#/p/{pid}/incidents" if pid else "#/incidents"}


def groups(factory: Any, pid: str | None = None) -> list[dict[str, Any]]:
    """The open incidents grouped by cause (else by class), worst realness first, then the most incidents."""
    found: dict[str, tuple[dict[str, Any], list[dict[str, Any]]]] = {}
    for d in open_incidents(factory, pid):
        gid, head = _key(d)
        found.setdefault(gid, (head, []))[1].append(d)
    now = factory.clock.now()
    out = [_group(factory, gid, head, docs, pid, now) for gid, (head, docs) in found.items()]
    return sorted(out, key=lambda g: (hc.REALNESS.index(g["realness"]), -g["count"], g["id"]))


def line(rows: list[dict[str, Any]]) -> str:
    """The groups in one line: '7 open incidents share 2 causes; 1 cause still fails on its last run'."""
    from kernel.work_structures import plural

    if not rows:
        return "No open incident."
    n = sum(g["count"] for g in rows)
    failing = sum(1 for g in rows if not g["resolvable"])
    tail = f"; {plural(failing, 'cause')} still failing on the last run" if failing else ""
    return f"{plural(n, 'open incident')} in {plural(len(rows), 'group')} by cause{tail}."


def _check_signer(person: str, persona: str) -> None:
    if not is_person(person) or persona not in PERSONAS:
        raise CauseRefused(f"{person!r} is not a person with a persona: resolving incidents is signed by a person")


def _members(factory: Any, group: str, ids: list[str] | None,
             project: str | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The group's open incidents, of one project's when given (what that project's view showed), or every one's."""
    g = next((x for x in groups(factory, pid=project) if x["id"] == group), None)
    if g is None:
        raise LookupError(f"no open incident{' of ' + project if project else ''} has the cause {group}")
    docs = [inc.get(factory, i["id"]) for i in g["incidents"]]
    if ids:
        unknown = sorted(set(ids) - {d["id"] for d in docs})
        if unknown:
            raise CauseRefused(f"{', '.join(unknown)} is not an open incident of {g['title']}")
        docs = [d for d in docs if d["id"] in ids]
    return g, docs


def resolve(factory: Any, group: str, *, person: str, persona: str, note: str = "", anyway: bool = False,
            ids: list[str] | None = None, project: str | None = None) -> dict[str, Any]:
    """Resolve every open incident of one group with one signature (of one ``project`` when given, never another's);
    an incident whose check still fails stays open with why, unless ``anyway`` with a note. Returns
    ``{resolved, left: [{id, why}], group, said}``."""
    _check_signer(person, persona)
    note = str(note or "").strip()
    if anyway and not note:
        raise CauseRefused("closing incidents whose check still fails needs a note saying why")
    g, docs = _members(factory, group, ids, project)
    how = {"kind": "explain", "text": note or f"The cause was dealt with: {g['title']}",
           "label": f"Resolved with its cause: {g['title']}"[:80]}
    resolved, left = [], []
    for d in docs:
        failing = inc.still_failing(factory, d)
        if failing and not anyway:
            left.append({"id": d["id"], "why": f"its check {failing} still fails on its last run: run it again once "
                         "the cause is fixed, or close it anyway saying why"})
            continue
        try:
            inc.resolve(factory, d["id"], how=how, person=person, persona=persona, note=note, anyway=anyway)
        except (inc.IncidentRefused, KeyError) as exc:
            left.append({"id": d["id"], "why": str(exc)})
            continue
        resolved.append(d["id"])
    if not resolved:
        raise CauseRefused("nothing resolved: " + "; ".join(f"{x['id']}: {x['why']}" for x in left))
    inc.ledger_of(factory, None).log(LEDGER_EVENT, {"group": group, "title": g["title"], "project": project,
                                                    "ids": resolved,
                                                    "left": left, "person": person, "persona": persona,
                                                    "note": inc.mask_text(note, 300), "anyway": bool(anyway)})
    from kernel.work_structures import plural

    said = f"{plural(len(resolved), 'incident')} of {g['title']} resolved"
    said += f"; {len(left)} left open: {left[0]['why']}" if left else "."
    return {"resolved": resolved, "left": left, "group": group, "title": g["title"], "said": said}


__all__ = ["CauseRefused", "LEDGER_EVENT", "groups", "line", "open_incidents", "resolve"]
