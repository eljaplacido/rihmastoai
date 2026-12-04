"""Ask Rihma about external research (M-014, FR-RSH1), by rule from the records:

- "what's new upstream / in MCP / in Gnomon?": what the sources published at their last read (nothing fetched here),
  with the run proposed to read them again;
- "run research on models": the signed run proposed for that topic;
- "schedule research weekly": the weekly automation proposed (or the one already set named);
- "when did research last run / what failed to fetch?": the last report, its mode and each source's state;
- "stop reading <source> in research": the catalogue change proposed (IT or the AI architect sign it).
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "run_research": ("Run external research", "POST", "/api/projects/{pid}/research", ("topic",), ("topic", "query"),
                     "research_run"),
    "schedule_research": ("Run external research every Monday", "POST", "/api/projects/{pid}/research/schedule",
                          ("topic",), ("topic",), "research_schedule"),
    "set_research_sources": ("Set the research sources (every project)", "PUT", "/api/research/sources", (),
                             ("sources", "off"), "research_sources"),
}
_RESEARCH = re.compile(r"\bresearch\b|\btutkimu", re.I)
_NEW = re.compile(r"\b(what'?s|what is) new\b.{0,12}\b(upstream|(in|from) (mcp|gnomon|owasp|opentelemetry|otel|the "
                  r"(mcp )?spec\w*|python advisories))\b|\bupstream\b.{0,20}\bnew\b", re.I)
_RUN = re.compile(r"\b(run|do|start)\b.{0,20}\bresearch\b", re.I)
_SCHEDULE = re.compile(r"\b(schedule|weekly|every (week|monday))\b", re.I)
_LAST = re.compile(r"\b(when|last)\b.{0,30}\b(ran|run)\b|\bfail(ed)? to (fetch|read)\b|\bwhat failed\b", re.I)
_STOP = re.compile(r"\b(stop reading|turn off|switch off|don'?t read)\b\s+(?P<what>.+?)(\s+in research)?\W*$", re.I)
_TOPICS = (("models_fit", r"\bmodels?\b"), ("evals_check", r"\b(evals?|rubrics?)\b"),
           ("integrations_radar", r"\b(integrations?|mcp|ide|telegram|channels?)\b"),
           ("architecture_sanity", r"\b(architecture|security|dependenc\w+|advisor\w+)\b"))
SHOWN = 5


def _topic(q: str) -> str:
    return next((t for t, pat in _TOPICS if re.search(pat, q, re.I)), "integrations_radar")


def _target(factory: Any, project: Any) -> Any:
    """The project asked about, or Rihmasto itself when none is open."""
    if project is not None:
        return project
    from kernel.learn import factory_project

    return factory_project(factory)


def answer(factory: Any, question: str, project: Any, persona: str, view: str | None = None) -> dict | None:
    q = str(question or "")
    is_new = bool(_NEW.search(q))
    if not is_new and not _RESEARCH.search(q):
        return None
    target = _target(factory, project)
    if target.meta.get("confidential"):
        return _out("External research is off for this project: it is confidential, so nothing of it leaves this "
                    "machine.", _route(target), [])
    if is_new:
        return _whats_new(factory, q, target, persona)
    stop = _STOP.search(q)
    if stop:
        return _stop(factory, stop.group("what"), persona)
    if _SCHEDULE.search(q):
        return _schedule(factory, q, target, persona)
    if _LAST.search(q):
        return _last(factory, target, persona)
    if _RUN.search(q):
        topic = _topic(q)
        return _out(f"Research on {topic.replace('_', ' ')} reads its public sources now and says what is new since "
                    "the last read, each with its address; nothing changes until a person promotes a recommendation. "
                    "Confirm below to run it, signed.", _route(target),
                    [_prop(factory, "run_research", {"topic": topic}, persona, target)])
    return None


def _route(target: Any) -> str:
    from kernel.learn import FACTORY_PID

    return "#/insights" if target.pid == FACTORY_PID else f"#/p/{target.pid}/insights"


def _prop(factory: Any, op: str, args: dict[str, Any], persona: str, target: Any) -> Any:
    from kernel import assistant_ops

    return assistant_ops.proposal(factory, op, args, persona=persona, project=target)


def _whats_new(factory: Any, q: str, project: Any, persona: str) -> dict:
    from kernel import research_sources as rs

    rows = rs.catalogue(factory)["sources"]
    named = [s for s in rows if any(w in q.lower() for w in [s["id"].split("_")[0], *s.get("areas", [])[:1]])]
    rows = named or [s for s in rows if s["on"]]
    lines = []
    for s in rows[:SHOWN]:
        kept = rs.cached(factory, s["id"])
        if not kept:
            lines.append(f"- {s['label']}: not read yet")
            continue
        top = "; ".join(e["title"] for e in (kept.get("entries") or [])[:3]) or "no entries"
        lines.append(f"- {s['label']} (read {str(kept.get('fetched_at'))[:10]}): {top}")
    target = _target(factory, project)
    topic = next((t for s in rows for t in s.get("topics", [])), "integrations_radar")
    return _out("What the sources published at their last read (nothing is fetched to answer this):\n"
                + "\n".join(lines) + "\nNext step: confirm below to read them again now and get what is new, each "
                "with its address; or say \"schedule research weekly\".", _route(target),
                [_prop(factory, "run_research", {"topic": topic}, persona, target)])


def _schedule(factory: Any, q: str, target: Any, persona: str) -> dict:
    from kernel import research_auto

    have = research_auto.scheduled(factory, target.pid)
    if have:
        return _out(f"Research already runs weekly here ({have['id']}, {have['action'].get('topic')}). Pause or change "
                    "it on Automations.", "#/automations", [])
    topic = _topic(q)
    return _out(f"Research on {topic.replace('_', ' ')} can run every Monday at 06:00 UTC as an automation you own: "
                "each run says what is new with its address, and a run whose sources cannot be read is not measured. "
                "Confirm below to set it, signed.", _route(target),
                [_prop(factory, "schedule_research", {"topic": topic}, persona, target)])


def _last(factory: Any, target: Any, persona: str) -> dict:
    from kernel import research

    reports = research.list_reports(target)
    if not reports:
        return _out("Research has not run here yet. Say \"run research on integrations\" to read the sources now.",
                    _route(target), [_prop(factory, "run_research", {"topic": "integrations_radar"}, persona, target)])
    r = reports[-1]
    failed = [s for s in r.get("sources") or [] if s.get("state") == "failed"]
    fail = ("Failed to fetch: " + "; ".join(f"{s['label']} ({s['said']})" for s in failed) + "."
            if failed else "Every source was read.")
    return _out(f"Research last ran {str(r['at'])[:16]} ({r['id']}, {r['topic_label']}), mode {r.get('mode')}, by "
                f"{(r.get('asked_by') or {}).get('person') or r.get('via')}: {r['summary']} {fail}", _route(target),
                [_prop(factory, "run_research", {"topic": r["topic"]}, persona, target)])


def _stop(factory: Any, what: str, persona: str) -> dict:
    from kernel import research_sources as rs

    cat = rs.catalogue(factory)
    low = what.lower().strip()
    hit = next((s for s in cat["sources"] if low and low in f"{s['label'].lower()} {s['id']}"), None)
    if hit is None:
        return _out(f"No research source is called {what!r}. The sources: "
                    + ", ".join(s["label"] for s in cat["sources"]) + ".", "#/insights", [])
    prop = _prop(factory, "set_research_sources", _without(cat["sources"], hit), persona, None)
    return _out(f"Stop reading {hit['label']} in research, for every project (the sources are platform-wide). IT or "
                "the AI architect sign it: confirm below.", "#/insights", [prop] if prop else [])


def _without(rows: list[dict[str, Any]], hit: dict[str, Any]) -> dict[str, Any]:
    """The catalogue's body with one source no longer read: an added one left out, a default one turned off."""
    off = {s["id"] for s in rows if not s["on"]} | ({hit["id"]} if hit["origin"] == "default" else set())
    keys = ("id", "label", "url", "topics", "areas")
    return {"sources": [{k: s[k] for k in keys} for s in rows if s["origin"] == "added" and s["id"] != hit["id"]],
            "off": sorted(off)}


def _out(text: str, route: str, propose: list[Any]) -> dict:
    kept = [p for p in propose if p]
    return {"answer": text, "navigate": {"route": route, "control": "research_run"},
            "propose": kept or [{"action": "open", "args": {"route": route}, "why": "Take me there"}],
            "dropped": [], "sources": [], "by": "rule", "matches": ["research_run"]}


__all__ = ["OPS", "answer"]
