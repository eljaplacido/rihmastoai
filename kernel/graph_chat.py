"""Ask Rihma about the knowledge graph's clusters, coverage and gaps (FR-GRV2), by rule and without a model.

The owner (2026-11-30): every view answers its persona's natural questions from real state, with a next step.
The map's questions, each answered from the graph's read model (kernel/graph_view.py, kernel/graph_cluster.py):

- **"Group the graph by area"** ("cluster it by community", "show the map by time", "by who decided"): the
  Knowledge graph opened in that mode, the largest clusters named with their size and how much of them is tested;
- **"Which area is least covered?"** ("where is coverage weakest", "weakest part"): the clusters with the biggest
  gap first (untested, contradictions, missing, busy with nothing captured), with their numbers, and the fixes for
  the project proposed through ``apply_fixes``;
- **"What is missing in the knowledge graph?"** ("fill the gaps in the graph"): what kernel/graph_gaps.py finds
  missing in the project (or in every project), each proposed as its fix, one confirmation for all it fits;
- **"Formalize the docs cluster"** ("name the tests cluster as a group", "make a group of ..."): the cluster
  whose name the words give, proposed as a named group (``name_group``) and as a change listing what it holds for
  the deciders (``file_change``); an epic stays the Board's, for a business owner or product owner;
- **"Why are these together?"** ("explain the docs cluster"): the rule that put them together.

The map's views (FR-GRV3) are answered first, each by its own module: save a view (kernel/graph_view_chat.py), pin a
grouping's coverage strip to Home (kernel/graph_pin_chat.py), expand a cluster or collapse the map into bubbles
(kernel/graph_bubble_chat.py), and show or hide a layer (kernel/graph_layers_chat.py).

Nothing is written until a person confirms a proposal, signed.
"""

from __future__ import annotations

import re
from typing import Any

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "name_group": ("Name a group on the knowledge graph", "POST", "/api/projects/{pid}/graph/groups",
                   ("name", "members"), ("name", "members", "description"), "graph_formalize"),
    "file_change": ("File it as a change for the deciders", "POST", "/api/projects/{pid}/changes", ("text",),
                    ("text",), "graph_propose"),
    "read_areas": ("Read the code by area", "POST", "/api/projects/{pid}/areas", (), (), "graph_fix"),
    # a saved view is the person's preference, added to the views they have (cockpit/graph_routes.py, FR-GRV3)
    "save_graph_view": ("Save a graph view", "PUT", "/api/graph/prefs", ("scope", "add_preset"),
                        ("scope", "add_preset"), "graph_presets"),
}
MODE_OF = {"area": "area", "areas": "area", "part": "area", "parts": "area", "folder": "area", "community": "community",
           "communities": "community", "link": "community", "links": "community", "time": "time", "date": "time",
           "day": "time", "kind": "kind", "kinds": "kind", "type": "kind", "family": "kind", "project": "project",
           "projects": "project", "persona": "persona", "who decided": "persona", "decider": "persona",
           "group": "group", "groups": "group"}
CLUSTER = re.compile(r"\b(?:cluster|group|organi[sz]e|arrange|show|open|view|draw)\w*\b[^?.!]{0,40}?\b(?:by|per)\s+"
                     r"(who decided|decider|areas?|parts?|folder|communit(?:y|ies)|links?|time|date|day|kinds?|type"
                     r"|family|projects?|persona|groups?)\b", re.I)
WEAKEST = re.compile(r"\b(?:least|worst|weakest|poorly|less)\b[^?.!]{0,30}\b(?:covered|coverage|traced|captured|"
                     r"tested)\b|\bweakest (?:area|part|cluster)\b|\bwhere is (?:the )?coverage (?:weakest|worst|"
                     r"lowest)\b|\bcoverage (?:by|per) (?:area|part|cluster)\b", re.I)
MISSING = re.compile(r"\bwhat(?:'s| is) missing\b[^?.!]{0,40}\b(?:graph|knowledge|captured|map|structure)\b"
                     r"|\b(?:gaps?|holes?) in (?:the |its |my )?(?:knowledge|graph|map)\b|\bfill (?:the |its )?"
                     r"(?:knowledge )?gaps\b|\bwhat (?:knowledge|structure) is missing\b", re.I)
FORMALIZE = re.compile(r"\b(?:formali[sz]e|name|call)\b[^?!]{0,60}?\bcluster\b|\bmake (?:a|an) (?:named )?group of\b"
                       r"|\b(?:formali[sz]e|name)\b[^?!]{0,40}\bas (?:a )?group\b", re.I)
# a cluster's label may be long or hold dots (apps/game/data, .github): the window reaches past them (M-228)
WHY = re.compile(r"\bwhy\b[^?!]{0,120}\btogether\b|\bexplain (?:the )?[^?!]{0,120}\bcluster\b", re.I)
MODE_WORDS = (r"who decided|decider|areas?|parts?|folder|communit(?:y|ies)|links?|time|date|day|kinds?|type|family"
              r"|projects?|persona|groups?")
CLUSTER_ID = re.compile(r"\b(kind|area|community|time|project|group|persona):[0-9a-f]{6,16}\b")
SHOWN = 5


def _mode(words: str) -> str:
    return MODE_OF.get(words.lower(), MODE_OF.get(words.lower().rstrip("s"), "auto"))


def _out(text: str, route: str, control: str | None, propose: list | None = None,
         sources: list | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": control}, "propose": propose or [],
            "dropped": [], "sources": sources or [], "by": "graph", "matches": ["graph"]}


def _view(factory: Any, project: Any, mode: str) -> dict[str, Any]:
    from kernel.graph_view import factory_view, parse_filters, project_view

    f = parse_filters({"cluster": mode, "audience": "assistant", "limit": "60"})
    return project_view(project, f) if project is not None else factory_view(factory, f)


def _route(project: Any, query: str) -> str:
    return (f"#/p/{project.pid}/graph" if project is not None else "#/graph") + (f"?{query}" if query else "")


def _cover(c: dict[str, Any]) -> str:
    parts = [f"{c['items']} record{'s' if c['items'] != 1 else ''} captured"]
    if c["testable"]:
        parts.append(f"{c['tested']} of {c['testable']} tested")
    if c["critical"]:
        parts.append(f"{c['critical']} contradiction{'s' if c['critical'] != 1 else ''}")
    if c["failed_checks"]:
        parts.append(f"{c['failed_checks']} failed check{'s' if c['failed_checks'] != 1 else ''}")
    if c["activity_30d"]:
        parts.append(f"{c['activity_30d']} changes in 30 days")
    if c["ghosts"]:
        parts.append(f"{c['ghosts']} missing")
    return ", ".join(parts)


def _where(project: Any) -> str:
    return str(project.meta.get("title") or project.pid) if project is not None else "every project"


def cluster_answer(factory: Any, project: Any, mode: str) -> dict[str, Any]:
    from kernel.graph_cluster import MODE_WORDS

    view = _view(factory, project, mode)
    if view["outcome"] != "answered":
        return _out("The graph cannot be measured now: " + "; ".join(view["causes"]) + ".", _route(project, ""), None)
    clusters = view["clusters"]
    lines = [f"{c['label']}: {_cover(c)}" for c in clusters[:SHOWN]]
    text = (f"The Knowledge graph of {_where(project)} grouped by {MODE_WORDS.get(view['mode'], view['mode'])}: "
            f"{len(clusters)} cluster{'s' if len(clusters) != 1 else ''}. "
            + ("; ".join(lines) + ". " if lines else "")
            + "Take me there opens the map; click a cluster for its members, why they are together, and Formalize.")
    return _out(text, _route(project, f"cluster={view['mode']}"), "graph_cluster",
                sources=[c["id"] for c in clusters[:SHOWN]])


def _graph_fixes(factory: Any, project: Any, persona: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The graph area's ranked fixes (for the project, when one), and their apply_fixes proposals."""
    from kernel import assistant_ops, fixes_hub

    rows = [r for r in fixes_hub.suggest(factory, project) if r["area"] == "graph"]
    propose = [assistant_ops.proposal(factory, "apply_fixes", {"fixes": [r["id"]], "projects": r["projects"]},
                                      persona=persona, project=project,
                                      summary=f"{r['title']}: {len(r['projects'])} project"
                                              f"{'s' if len(r['projects']) != 1 else ''}")
               for r in rows[:3]]
    return rows, [p for p in propose if p]


def weakest_answer(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    if project is None:
        return _depth_answer(factory, persona)
    view = _view(factory, project, "auto")
    if view["outcome"] != "answered":
        return _out("The graph cannot be measured now: " + "; ".join(view["causes"]) + ".", _route(project, ""), None)
    ranked = sorted((c for c in view["clusters"] if c["gap_score"]), key=lambda c: (-c["gap_score"], c["label"]))
    _, propose = _graph_fixes(factory, project, persona)
    if not ranked:
        text = (f"Nothing in {_where(project)}'s graph stands out as uncovered when grouped by "
                f"{view['mode']}: every cluster's tests, issues and areas are as they should be.")
    else:
        top = "; ".join(f"{c['label']} ({_cover(c)}; gap {c['gap_score']})" for c in ranked[:3])
        text = (f"Least covered in {_where(project)}, grouped by {view['mode']}, biggest gap first: {top}. "
                "The gap counts what has no test, twice each contradiction, each missing piece, and five when an "
                "area changed with nothing captured.")
    if propose:
        text += " Rihma proposes the fixes below; confirm one and it is applied, signed."
    return _out(text, _route(project, f"cluster={view['mode']}"), "graph_cluster", propose,
                [c["id"] for c in ranked[:3]])


def _depth_answer(factory: Any, persona: str) -> dict[str, Any]:
    view = _view(factory, None, "project")
    thin = [d for d in view.get("depth") or [] if d["starter_only"] or d["fixes"]]
    rows, propose = _graph_fixes(factory, None, persona)
    if not thin:
        text = ("Every project's knowledge is captured as far as Rihmasto can tell: no project stands on starter "
                "records only.")
    else:
        said = "; ".join(f"{d['title']}: " + ", ".join(x["title"].lower() for x in d["fixes"][:2])
                         for d in thin[:SHOWN])
        text = (f"{len(thin)} project{'s' if len(thin) != 1 else ''} miss part of their knowledge: {said}. "
                + ("Rihma proposes the fixes below: one confirmation applies a fix to every project it fits."
                   if propose else ""))
    return _out(text, "#/graph?cluster=project", "graph_cluster", propose, [d["project"] for d in thin[:SHOWN]])


def missing_answer(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import graph_gaps
    from kernel.graph_view import project_found

    if project is None:
        return _depth_answer(factory, persona)
    found = project_found(project)
    if found is None:
        return _out("The graph cannot be measured now.", _route(project, ""), None)
    fired = graph_gaps.rules(project, graph_gaps.facts(project, found))
    _, propose = _graph_fixes(factory, project, persona)
    if not fired:
        text = f"Nothing is missing from {_where(project)}'s knowledge that Rihmasto can tell from its records."
    else:
        text = (f"Missing in {_where(project)}: " + "; ".join(f"{r['said']} ({r['title'].lower()})" for r in fired)
                + ". Each shows as a dashed placeholder on the map; confirm a fix below and Rihma does it, signed.")
    return _out(text, _route(project, "layers=governed,native,areas,assessment,groups,gaps"), "graph_cluster", propose)


def _says(q: str, name: Any) -> bool:
    """Whether the words name this, standing on its own: a short label ("It") never matches inside "with"."""
    text = str(name or "").lower().strip()
    return bool(text) and re.search(r"(?<!\w)" + re.escape(text) + r"(?!\w)", q) is not None


def _cluster_named(view: dict[str, Any], question: str) -> dict[str, Any] | None:
    q = question.lower()
    named = [c for c in view["clusters"] if _says(q, c["label"]) or _says(q, c["key"])]
    return max(named, key=lambda c: len(c["label"])) if named else None


def _mode_in(question: str) -> str:
    m = re.search(r"\b(?:by|per)\s+(" + MODE_WORDS + r")\b", question, re.I)
    return _mode(m.group(1)) if m else "auto"


def requirement_text(name: str, label: str, members: list[str]) -> str:
    """The change a cluster is filed as: what it holds (the project's own rules by ref, else its requirements)."""
    rules = [m.split(":", 1)[1] for m in members if m.startswith("rule:")]
    rids = sorted({m.split("@")[0] for m in members if re.fullmatch(r"R-\d+@v\d+", m)})
    more = "..." if len(rules) > 8 else ""
    held = (f"{len(rules)} of the project's own rules ({', '.join(rules[:8])}{more})" if rules
            else f"{len(members)} records" + (f" ({', '.join(rids[:8])})" if rids else ""))
    return (f"Capture '{name}' as requirements: the cluster {label} holds {held}. "
            "Decide which become requirements, and the tests that show each works.")[:2000]


def formalize_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops

    if project is None:
        return _out("Open a project's Knowledge graph first: a cluster is formalized in its own project.", "#/graph",
                    "graph_cluster")
    view = _view(factory, project, _mode_in(question))
    c = _cluster_named(view, question) if view["outcome"] == "answered" else None
    if c is None:
        names = ", ".join(x["label"] for x in view.get("clusters", [])[:6])
        return _out(f"Name the cluster to formalize; in {_where(project)} they are: {names}. On the map, click a "
                    "cluster and press Formalize.", _route(project, f"cluster={view.get('mode', 'auto')}"),
                    "graph_formalize")
    members = [m for m in c["members"] if not m.startswith("gap:")][:500]
    group = re.search(r"['\"‘“]([^'\"’”]{2,80})['\"’”]", question)
    name = group.group(1) if group else c["label"]
    text = requirement_text(name, c["label"], members)
    propose = [assistant_ops.proposal(factory, "name_group", {"name": name, "members": members}, persona=persona,
                                      project=project, summary=f"Name the group '{name}' ({len(members)} records)"),
               assistant_ops.proposal(factory, "file_change", {"text": text}, persona=persona, project=project,
                                      summary=f"Propose '{name}' as requirements, for the deciders")]
    answer = (f"{c['label']} holds {_cover(c)}. {c.get('why') or ''} Rihma proposes to name it as a group and to "
              "file it as one change for the deciders; confirm either below.")
    return _out(answer, _route(project, f"cluster={view['mode']}"), "graph_formalize", [p for p in propose if p],
                [c["id"]])


def _why_found(factory: Any, project: Any, question: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """(view, cluster) the words name: by its id (``community:fd9e5b69``, as the cluster card asks), else by its
    label in the mode they state, else in the mode the map resolves to and then every other, the longest label."""
    from kernel.graph_cluster import MODES

    by_id = CLUSTER_ID.search(question)
    if by_id:
        view = _view(factory, project, by_id.group(1))
        c = next((x for x in view.get("clusters") or [] if x["id"] == by_id.group(0)), None)
        if view["outcome"] == "answered" and c is not None:
            return view, c
    stated = _mode_in(question)
    best: tuple[dict[str, Any], dict[str, Any]] | None = None
    for mode in [stated] if stated != "auto" else MODES:       # "auto" first: the mode the map resolves to
        view = _view(factory, project, mode)
        c = _cluster_named(view, question) if view["outcome"] == "answered" else None
        if c is not None and (best is None or len(c["label"]) > len(best[1]["label"])):
            best = view, c
    return best


def why_answer(factory: Any, project: Any, question: str) -> dict[str, Any] | None:
    if project is None:
        return None
    found = _why_found(factory, project, question)
    if found is None:
        return None
    view, c = found
    return _out(c["why"], _route(project, f"cluster={view['mode']}"), "graph_cluster", sources=[c["id"]])


def _why_by_id(q: str) -> bool:
    """A "why" that names a cluster by its id, as the cluster card asks: its label may end in "?" (M-228)."""
    return bool(CLUSTER_ID.search(q) and re.search(r"\bwhy\b", q, re.I))


def _views(factory: Any, here: Any, q: str, persona: str) -> dict[str, Any] | None:
    """The map's views (FR-GRV3): save a view, pin a strip to Home, a bubble, a layer; None when none is asked."""
    from kernel import graph_bubble_chat, graph_layers_chat, graph_pin_chat, graph_view_chat

    if graph_view_chat.asks(q):
        return graph_view_chat.save_answer(factory, here, q, persona)
    if graph_pin_chat.asks(q):
        return graph_pin_chat.answer(factory, here, q, persona)
    bubble = graph_bubble_chat.answer(factory, here, q) if graph_bubble_chat.asks(q) else None
    if bubble is not None:
        return bubble
    if graph_layers_chat.asks(q):
        return graph_layers_chat.answer(factory, here, q)
    return None


def _views_ask(q: str) -> bool:
    from kernel import graph_bubble_chat, graph_layers_chat, graph_pin_chat, graph_view_chat

    return any(m.asks(q) for m in (graph_view_chat, graph_pin_chat, graph_bubble_chat, graph_layers_chat))


def _more_ask(q: str) -> bool:
    from kernel import graph_depends_chat, graph_epic_chat

    return graph_depends_chat.asks(q) or graph_epic_chat.asks(q)


def _more(factory: Any, here: Any, q: str, persona: str) -> dict[str, Any] | None:
    """What depends on a record (kernel/graph_depends_chat.py), and an epic made of a cluster
    (kernel/graph_epic_chat.py), before the cluster's formalize answer takes the words."""
    from kernel import graph_depends_chat, graph_epic_chat

    return graph_depends_chat.answer(factory, here, q, persona) or graph_epic_chat.answer(factory, here, q, persona)


def first(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Ask Rihma's early hook (kernel/assistant_chain.py): a map question is this module's before an area summary or
    the words of the graph take it; the project the question names by title wins over the open one."""
    from kernel.graph_assist import projects_in

    q = str(question or "")
    if not (_why_by_id(q) or FORMALIZE.search(q) or WHY.search(q) or WEAKEST.search(q) or MISSING.search(q)
            or CLUSTER.search(q) or _views_ask(q) or _more_ask(q)):
        return None
    named = projects_in(factory, q)
    return answer(factory, named[0] if len(named) == 1 else project, q, persona)


def answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any] | None:
    """A map question's answer, or None when the question is not one of this module's."""
    q = str(question or "")
    here = project if project is not None and not project.pid.startswith("_") else None
    more = _more(factory, here, q, persona)   # what depends on X, an epic of a cluster (FR-GRV2-AC-9, AC-11)
    if more is not None:
        return more
    if _why_by_id(q):
        got = why_answer(factory, here, q)
        if got:
            return got
    viewed = _views(factory, here, q, persona)
    if viewed is not None:
        return viewed
    if FORMALIZE.search(q):
        return formalize_answer(factory, here, q, persona)
    if WHY.search(q):
        got = why_answer(factory, here, q)
        if got:
            return got
    if WEAKEST.search(q):
        return weakest_answer(factory, here, persona)
    if MISSING.search(q):
        return missing_answer(factory, here, persona)
    m = CLUSTER.search(q)
    if m and re.search(r"\b(graph|map|knowledge|records|cluster\w*)\b", q, re.I):
        return cluster_answer(factory, here, _mode(m.group(1)))
    return None


__all__ = ["OPS", "answer", "first"]
