"""Ask Rihma about governance and delivery, by rule from the records (FR-GOV1): guide, don't describe.

The natural questions of the governance areas, answered from the same reads the views draw (kernel/govern.py):

- **how does it stand**: "how is the loans desk governed?", "governance now vs should", "what is not governed
  well?": each area that is not as it should be on the project (or, across projects, how many projects each area
  leaves to act on), with Rihma's first governance fixes proposed as ``apply_fixes`` (signed once);
- **audit or enforce**: "enforce the assessment on the loans desk", "only audit the ledger", "should IT checks be
  enforced?": the area's mode and what each means, with ``set_govern_mode`` proposed for the person to confirm;
- **from report to running**: "trace FB-0011 to production", "follow the latest fix to where it runs", "delivery
  trace of xlat": the six hops (kernel/govern_trace.py), the first one not known and its fix or next step;
- **the record of events**: "is the ledger anchored?", "anchor the ledger", "how do I protect the ledger with a
  witness?": the chain, the anchors and what they protect, with ``anchor_ledger`` proposed;
- **the catalogue**: "which projects are in use?", "what is in a pilot or proposed?": each project's place and why.

``OPS`` adds the signed operations the governance fixes and the views use. Anything else returns None.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import assistant_help  # questions about Rihmasto itself, answered by its guides
from kernel.data_chat import _here  # the project a question names, else the open one (not Rihmasto's own)

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "set_govern_mode": ("Audit or enforce a governance area", "POST", "/api/govern/mode", ("area", "mode"),
                        ("area", "mode", "project", "reason"), "govern_mode"),
    "anchor_ledger": ("Anchor the record of events", "POST", "/api/projects/{pid}/ledger/anchor", (), (),
                      "ledger_anchor"),
    "file_posture_suggestion": ("File a Gnomon setting as a change", "POST",
                                "/api/projects/{pid}/gnomon-posture/propose", ("suggestion",), ("suggestion",),
                                "gnomon_posture_propose"),
    "set_enforcement_preset": ("Set the project's enforcement levels", "PUT", "/api/projects/{pid}/enforcement",
                               ("preset",), ("preset", "reason"), "enforcement_levels"),
}
AREA_WORDS = {
    "assessment": r"assessments?|code review", "itops": r"it checks?|infrastructure checks?",
    "posture": r"gnomon( safety| posture)?|agent safety", "enforcement": r"enforcement( levels)?|levels",
    "delivery": r"releases?|destinations?|delivery|deploys?", "ledger": r"ledger|record of events|evidence",
    "catalogue": r"catalogue|catalog", "hitl": r"people in the loop|hitl|who must answer",
}
AREA_WORDS.update(__import__("kernel.govern_areas_more", fromlist=["AREA_WORDS"]).AREA_WORDS)   # 7 more (GVA1)
OVERVIEW = re.compile(r"\b(governance|how (well )?(is|are) [\w\s-]{0,60}governed|now (vs\.?|versus|against) should|"
                      r"what is not governed|governed well|hallinto)\b", re.I)
MODE = re.compile(r"\b(?P<verb>enforce|enforced|audit only|only audit|just audit|audit and trace|enforce and apply)\b",
                  re.I)
TRACE = re.compile(r"\b(delivery trace|release trace|from report to running|(trace|follow) (the |my |our )?(latest )?"
                   r"(fix|change|report|feedback|fb-\d+)\b.*\b(production|deploy\w*|running|release\w*|live|runs)|"
                   r"trace fb-\d+|(is|are) (my|the|our|this) (latest )?(fix|change)(es)? (running|live|deployed|"
                   r"released|in production)|(where|how far) (is|did) (my|the|our) (latest )?(fix|change) "
                   r"(now|go|get))",
                   re.I)
FB = re.compile(r"\bFB-\d{1,6}\b", re.I)
EVERY = re.compile(r"\b(governance|every\s?where|every area|all (the )?areas|everything)\b", re.I)
ANCHOR = re.compile(r"\b(anchor\w*|is the (ledger|record of events) (intact|anchored|safe)|protect the (ledger|record)"
                    r"|lock in the record|ledger witness)\b", re.I)
CATALOGUE = re.compile(r"\b((which|what) (projects?|capabilit\w+|agents?) (are |is )?(in use|in (a )?pilot|proposed|"
                       r"live)|what is (in use|in (a )?pilot|proposed)|in use or (in )?(a )?pilot|"
                       r"(in )?(a )?pilot or proposed|catalogue state)\b", re.I)


def _out(text: str, route: str, control: str | None, propose: list[Any], pid: str | None) -> dict[str, Any]:
    kept = [p for p in propose if p]
    return {"answer": text, "navigate": {"route": route, **({"control": control} if control else {})},
            "propose": kept or [{"action": "open", "args": {"route": route}, "why": "Take me there", "project": pid}],
            "dropped": [], "sources": [], "by": "rule", "matches": [control] if control else []}


def _view_route(pid: str, area: str) -> str:
    """Where the area shows for the project: its own route when it has one (the Square), else the project's view."""
    from kernel import govern as g

    meta = g.AREAS[area]
    return str(meta.get("route") or "#/p/{pid}/" + meta["view"]).replace("{pid}", pid)


def _area_named(question: str) -> str | None:
    for key, words in AREA_WORDS.items():
        if re.search(rf"\b({words})\b", question, re.I):
            return key
    return None


def _fix_proposals(factory: Any, persona: str, project: Any, limit: int = 2) -> list[dict[str, Any]]:
    from kernel import (
        assistant_ops,
        fixes_hub,
        govern_scorecard,  # noqa: F401  (registers the governance fixes)
    )

    out = []
    for f in [f for f in fixes_hub.suggest(factory, project) if f["area"] == "govern"][:limit]:
        out.append(assistant_ops.proposal(factory, "apply_fixes", {"fixes": [f["id"]], "projects": f["projects"]},
                                          persona=persona, project=project,
                                          summary=f"{f['title']}: {len(f['projects'])} project(s)"))
    return [p for p in out if p]


def _one_project(factory: Any, here: Any, persona: str) -> dict[str, Any]:
    from kernel import govern as g

    v = g.project_view(factory, here)
    bad = [a for a in v["areas"] if a["problems"]]
    enforced = [a["title"] for a in v["areas"] if a["mode"]["mode"] == "enforce"]
    if bad:
        said = "; ".join(f"{a['title']}: {a['said']}" for a in bad[:3])
        text = f"{v['title']}: {len(bad)} of {len(v['areas'])} governance areas need you. {said}"
    else:
        text = f"{v['title']}: every governance area is as it should be."
    if enforced:
        text += f" Enforced: {', '.join(enforced)}."
    else:
        text += " Every area is audited and traced; nothing is held. Say \"enforce <area>\" to hold it."
    props = _fix_proposals(factory, persona, here)
    if props:
        text += " Next step: confirm Rihma's fix below, signed once."
    first = (bad or v["areas"])[0]
    return _out(text, f"#/p/{here.pid}/{first['view']}", "govern_mode", props, here.pid)


def overview_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any]:
    from kernel import govern as g
    from kernel import scorecard

    here = _here(factory, project, question)
    if here is not None:
        return _one_project(factory, here, persona)
    grid = scorecard.grid(factory, "govern")
    counts = []
    for key, meta in g.AREAS.items():
        n = sum(1 for r in grid["rows"] if (r["cells"].get(key) or {}).get("state") in g.PROBLEM)
        if n:
            counts.append(f"{meta['title']}: {n}")
    if counts:
        text = f"Across {len(grid['rows'])} projects, projects to act on per area: " + "; ".join(counts) + "."
    else:
        text = f"Across {len(grid['rows'])} projects every governance area is as it should be."
    props = _fix_proposals(factory, persona, None)
    if props:
        text += " Next step: confirm Rihma's first fixes below; each applies to every project it fits, signed once."
    return _out(text, "#/govern", "govern_mode", props, None)


def mode_answer(factory: Any, project: Any, question: str, persona: str, area: str) -> dict[str, Any]:
    from kernel import assistant_ops
    from kernel import govern as g

    said = MODE.search(question)
    wanted = "audit" if said and "audit" in said.group(0).lower() else "enforce"
    here = _here(factory, project, question)
    now = g.mode(factory, here, area) if here is not None else g.mode(factory, None, area)
    whom = here.meta.get("title") if here is not None else "every project (the platform's default)"
    title = g.AREAS[area]["title"]
    if now["mode"] == wanted:
        return _out(f"{title} is already {now['label'].lower()} for {whom} ({now['scope']}): {now['means']}",
                    _view_route(here.pid, area) if here is not None else "#/govern", "govern_mode", [],
                    here.pid if here is not None else None)
    args = {"area": area, "mode": wanted, **({"project": here.pid} if here is not None else {})}
    prop = assistant_ops.proposal(factory, "set_govern_mode", args, persona=persona, project=here,
                                  summary=f"{title}: {g.MODE_WORDS[wanted][0].lower()} for {whom}")
    text = (f"{title} is {now['label'].lower()} for {whom} now. {g.MODE_WORDS[wanted][0]}: {g.MODE_WORDS[wanted][1]} "
            "Confirm below to change it, signed and recorded.")
    return _out(text, _view_route(here.pid, area) if here is not None else "#/govern", "govern_mode",
                [prop], here.pid if here is not None else None)


def every_mode_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any]:
    """"Enforce governance everywhere": each area not yet in the asked mode, proposed one by one (the delivery trace
    is read, never held, so it is left out), for the named project or as the platform's default."""
    from kernel import assistant_ops
    from kernel import govern as g

    said = MODE.search(question)
    wanted = "audit" if said and "audit" in said.group(0).lower() else "enforce"
    here = _here(factory, project, question)
    whom = here.meta.get("title") if here is not None else "every project (the platform's default)"
    todo = [k for k in g.AREAS if k != "delivery" and g.mode(factory, here, k)["mode"] != wanted]
    props = [assistant_ops.proposal(factory, "set_govern_mode", {"area": k, "mode": wanted,
                                                                 **({"project": here.pid} if here else {})},
                                    persona=persona, project=here,
                                    summary=f"{g.AREAS[k]['title']}: {g.MODE_WORDS[wanted][0].lower()} for {whom}")
             for k in todo]
    route = "#/govern" if here is None else f"#/p/{here.pid}/overview"
    if not todo:
        return _out(f"Every governance area is already {g.MODE_WORDS[wanted][0].lower()} for {whom}.", route,
                    "govern_mode", [], here.pid if here else None)
    text = (f"{g.MODE_WORDS[wanted][0]} for {whom}: {g.MODE_WORDS[wanted][1]} Not yet so: "
            + ", ".join(g.AREAS[k]["title"] for k in todo) + ". Confirm each below, signed and recorded.")
    return _out(text, route, "govern_mode", props, here.pid if here else None)


def trace_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any] | None:
    from kernel import govern_trace
    from kernel.learn import factory_project

    ref = FB.search(question)
    here = _here(factory, project, question)
    if here is None:
        here = factory_project(factory, create=False) if ref or project is None or project.pid.startswith("_") else None
    if here is None:
        return None
    try:
        t = govern_trace.trace(factory, here, ref.group(0).upper() if ref else None)
    except KeyError as exc:
        return _out(str(exc.args[0]), "#/feedback", None, [], None)
    from kernel.scorecard import STATES

    steps = "; ".join(f"{h['label'].lower()}: {STATES[h['state']]['word']}" for h in t["hops"])
    gap = next((h for h in t["hops"] if h["key"] == t["gap"]), None)
    nxt, props = _next_step(factory, persona, here, gap)
    route = "#/feedback" if here.pid.startswith("_") else f"#/p/{here.pid}/releases"
    return _out(f"{t['said']} ({steps}).{nxt}", route, None, props, None if here.pid.startswith("_") else here.pid)


def _next_step(factory: Any, persona: str, here: Any, gap: dict[str, Any] | None) -> tuple[str, list[dict[str, Any]]]:
    """The trace's next step in words, and the gap's fix proposed when Rihma serves one."""
    if gap is None:
        return "", []
    props = _gap_fix(factory, persona, here, gap)
    if props:
        return " Next step: confirm Rihma's fix for that step below, signed once.", props
    if gap.get("ask"):
        return f" Next step: ask Rihma \"{gap['ask']}\".", []
    return " Next step: Take me there opens that step.", []


def _gap_fix(factory: Any, persona: str, here: Any, gap: dict[str, Any]) -> list[dict[str, Any]]:
    """The first unknown hop's fix as Rihma serves it on the project (Health's CI read, a destination check...),
    proposed through ``apply_fixes``; none when the hub serves no fix for its cause."""
    from kernel import assistant_ops, govern_scorecard

    if not gap.get("fix"):
        return []
    found = govern_scorecard.resolve(factory, here, [dict(gap)])
    out = [assistant_ops.proposal(factory, "apply_fixes", {"fixes": [fid], "projects": [here.pid]}, persona=persona,
                                  project=here, summary=f"{f['title']}: {here.meta.get('title') or here.pid}")
           for fid, f in found.items()]
    return [p for p in out if p]


def anchor_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops, govern_ledger
    from kernel.learn import factory_project

    here = _here(factory, project, question) or factory_project(factory, create=False)
    if here is None:
        return _out("Nothing is recorded yet, so there is nothing to anchor.", "#/projects", None, [], None)
    a = govern_ledger.anchors(here)
    c = a["check"]
    title = here.meta.get("title") or here.pid
    text = (f"{title}'s record of events: {c['records']} records, chain {'intact' if c['chain_intact'] else 'broken'}, "
            f"{c['anchors']} anchor(s), {c['unanchored_records']} record(s) since the last. {a['said']}")
    if not (a["setup"]["key"] or a["setup"]["witnesses"]):
        text += (" To guard it off this machine, IT sets RIHMASTO_ANCHOR_WITNESS to a folder another machine keeps "
                 "(or RIHMASTO_ANCHOR_KEY to a signing key) where the cockpit runs.")
    props: list[dict[str, Any] | None] = []
    if (not c["anchors"] or c["unanchored_records"]) and here.pid.startswith("_"):
        props += _gap_fix(factory, persona, here, {"fix": "govern.anchor"})   # Rihmasto's own: through its fix
    elif not c["anchors"] or c["unanchored_records"]:
        props.append(assistant_ops.proposal(factory, "anchor_ledger", {}, persona=persona, project=here,
                                            summary=f"Anchor {title}'s record of events now"))
    route = f"#/p/{here.pid}/ledger"
    return _out(text, route, "ledger_anchor", props, None if here.pid.startswith("_") else here.pid)


def catalogue_answer(factory: Any, persona: str) -> dict[str, Any]:
    from kernel import govern_reads as gr
    from kernel.dashboard import catalogue_state

    by: dict[str, list[str]] = {}
    for p in factory.projects():
        if p.pid.startswith("_"):
            continue
        by.setdefault(catalogue_state(p), []).append(p.meta.get("title") or p.pid)
    parts = [f"{gr.CATALOGUE_WORDS.get(s, s)}: {', '.join(names[:6])}{' and more' if len(names) > 6 else ''}"
             for s, names in sorted(by.items(), key=lambda kv: list(gr.CATALOGUE_WORDS).index(kv[0])
                                    if kv[0] in gr.CATALOGUE_WORDS else 9)]
    return _out(("; ".join(parts) + ". The Catalogue says why each stands where it does and what proof it carries.")
                if parts else "No project yet.", "#/catalogue", None, [], None)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The area's answer, or None when the question is not one of its own."""
    q = str(question or "")
    if TRACE.search(q):
        return trace_answer(factory, project, q, persona)
    if ANCHOR.search(q):
        return anchor_answer(factory, project, q, persona)
    area = _area_named(q)
    # "if I change harness, does Gnomon still enforce?" is the harness's question (Who acted), not a mode to set
    if MODE.search(q) and area and not re.search(r"\b(level|levels|harness\w*)\b", q, re.I):
        return mode_answer(factory, project, q, persona, area)
    if MODE.search(q) and EVERY.search(q):
        return every_mode_answer(factory, project, q, persona)
    if CATALOGUE.search(q):
        return catalogue_answer(factory, persona)
    if assistant_help.answer(q, project):   # "how do I fix a project with no governance?": the guide's how-to
        return None
    if OVERVIEW.search(q):
        return overview_answer(factory, project, q, persona)
    return None


__all__ = ["OPS", "anchor_answer", "answer", "catalogue_answer", "mode_answer", "overview_answer", "trace_answer"]
