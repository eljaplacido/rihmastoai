"""The Square's read models (FR-SIG1): where each project listens, how much arrives, what it is about, how much of it
became a change and a fix, every signal traceable to where it came from.

- ``square(factory, pid=None)``: for every product (or one): its finds and connected sources (kernel/signal_found.py),
  the line "N of M projects hear from their users", Rihma's proposals still waiting (connectable finds), the gaps
  (a family the project should hear from with nothing found, and how to start listening), the weekly volume by
  family over 12 weeks (undated records counted apart, never as zero), the themes (kernel/signal_themes.py), the
  flow from arrived to fixed, and the newest signals, filtered by family, week, state or theme;
- ``trace(factory, project, ref)``: one signal in depth: where it came from (the source, its file and line or its
  address), how it was collected (the source's automation and last read), why it sits in its theme, what it became
  (the change made from its theme, its own fix) and the loop from report to running (kernel/signal_loop.py).

Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel import finding_state, signal_flow_more
from kernel import signal_detect as sd
from kernel import signal_found as sf
from kernel import signal_themes as st

VOICES = ("people", "testers", "rihmasto")   # the families that are people outside the build (Rihmasto: its own)
STREAM = 60
GAP_HOW = {
    "people": "Put a Rihmasto feedback chat on its website (Settings, Embeds), or point its website's form at a "
              "Rihmasto doorbell (IT)",
    "testers": "Testers report on its Try it view; a file of reports or playtest notes in its repository is found "
               "on the next read",
    "issues": "Connect the GitHub repository it comes from, or keep a tracker in the repository",
    "errors": "Health's probe check opens an incident when it stops answering: enable it on Health",
}


def products(factory: Any, pid: str | None = None) -> list[Any]:
    if pid:
        return [factory.project(pid)]
    return [p for p in factory.projects() if not p.pid.startswith("_") and not p.meta.get("archived")]


def _hears(det: dict[str, Any]) -> bool:
    return any(f["family"] in VOICES and f["state"] in ("connected", "built_in") for f in det["finds"])


NO_CODE = ("Rihma has no code of this project to look in, so it cannot find where its users talk: adopt or attach "
           "its repository (New project), or put a Rihmasto feedback chat on its website (Settings, Embeds)")


def _gaps(det: dict[str, Any]) -> list[dict[str, Any]]:
    """Each family the project should hear from with nothing found, with how to start; a project with no code says
    that first (nothing can be found in it)."""
    have = {f["family"] for f in det["finds"]}
    out = [{"project": det["project"], "title": det["title"], "family": fam, "label": sd.FAMILIES[fam]["label"],
            "how": (f"{GAP_HOW[fam]} ({det['no_github']})" if fam == "issues" and det.get("no_github")
                    else GAP_HOW[fam])}
           for fam, on in det["applies"].items() if on and fam not in have and fam in GAP_HOW]
    if not det["has_code"] and not have:
        out.insert(0, {"project": det["project"], "title": det["title"], "family": "code", "label": "Its code",
                       "how": NO_CODE})
    return out


def volume(recs: list[dict[str, Any]], now: str) -> dict[str, Any]:
    """Signals per week over 12 weeks by family, how many of each week are still open and how many say no status
    (kernel/finding_state.py, as the themes count them), and the undated apart."""
    cols = st.weeks(now)
    index = {c: i for i, c in enumerate(cols)}
    series: dict[str, list[int]] = {}
    still, none = [0] * len(cols), [0] * len(cols)
    undated = 0
    for r in recs:
        w = st.week_of(r.get("at"))
        if w is None:
            undated += 1
            continue
        if w not in index:
            continue
        row = series.setdefault(r["family"], [0] * len(cols))
        row[index[w]] += 1
        still[index[w]] += _is_open(r)
        none[index[w]] += finding_state.said_none(r)
    from kernel.chart_impact import impact as series_impact

    totals = [sum(row[i] for row in series.values()) for i in range(len(cols))] if series else []
    imp = series_impact(totals, good="", unit="signals", window="over the last 12 weeks")
    return {"weeks": [c.isoformat() for c in cols], "series": series, "open": still, "no_status": none,
            "undated": undated, "impact": imp,
            "families": [{"key": k, "label": sd.FAMILIES[k]["label"]} for k in sd.FAMILIES if k in series]}


def _is_open(r: dict[str, Any]) -> bool:
    """Open by the one rule (kernel/finding_state.py): a record with no status is counted apart, never as open."""
    return finding_state.is_open(r)


def _is_done(r: dict[str, Any]) -> bool:
    return r.get("status") in ("fixed", "closed")


def _told(r: dict[str, Any]) -> bool:
    """The reporter was told, by one of the bases kernel/signal_flow_more.py names (FR-SIG1-AC-4)."""
    return signal_flow_more.told(r) is not None


def _changed(recs: list[dict[str, Any]], themes: list[dict[str, Any]]) -> tuple[set[str], int]:
    """The signals a change covers (made from a theme, or a Try it report), and how many of those were decided."""
    made = [t["change"] for t in themes if t["change"]]
    refs = {ref for c in made for ref in c.get("refs") or []}
    decided = sum(len(c.get("refs") or []) for c in made if c["state"] != "open")
    return refs | {r["ref"] for r in recs if r["source"] == "tryit"}, decided


def flow(recs: list[dict[str, Any]], themes: list[dict[str, Any]]) -> dict[str, Any]:
    """From arrived to fixed: each step's count, and how each was counted."""
    changed, decided = _changed(recs, themes)
    grouped = {ref for t in themes if t["total"] > 1 for ref in t["refs"]}
    fixed = sum(1 for r in recs if _is_done(r))
    steps = [("arrived", "Arrived", len(recs), "every signal collected from the connected sources and Try it"),
             ("themed", "In a theme", len(grouped), "grouped with others by its area or shared words"),
             ("change", "In a change", len(changed), "covered by a change made from its theme, or filed as a change "
              f"on Try it; {decided} of them in a change decided already"),
             ("fixed", "Fixed", fixed, "fixed or closed by the source's own record, also when it was fixed outside "
              "Rihmasto"),
             ("told", "Said back", sum(1 for r in recs if _told(r)), "")]
    more = signal_flow_more.extras(recs, changed)   # who was told and how, fixed not told, outside, days (SIG1-AC-4)
    steps[-1] = steps[-1][:3] + (f"the reporter can see it: {signal_flow_more.basis_said(more['told_by'])}",)
    return {"steps": [{"id": i, "label": lab, "count": n, "basis": why} for i, lab, n, why in steps],
            "open": sum(1 for r in recs if _is_open(r)),
            "no_status": sum(1 for r in recs if finding_state.said_none(r)), **more}


def _keep(r: dict[str, Any], f: dict[str, str], refs: set[str] | None) -> bool:
    state = f.get("state")
    return ((not f.get("family") or r["family"] == f["family"])
            and (state != "open" or _is_open(r)) and (state != "fixed" or _is_done(r))
            and signal_flow_more.keep(r, state)
            and (not f.get("week") or str(st.week_of(r.get("at"))) == f["week"])
            and (refs is None or r["ref"] in refs))


def _filtered(recs: list[dict[str, Any]], f: dict[str, str], themes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    refs = {ref for t in themes if t["key"] == f["theme"] for ref in t["refs"]} if f.get("theme") else None
    return sorted((r for r in recs if _keep(r, f, refs)), key=lambda r: str(r.get("at") or ""), reverse=True)


def _source_rows(project: Any) -> list[dict[str, Any]]:
    from kernel import signal_sources as ss

    kept = ss.kept(project)
    return [s | {"read": {k: v for k, v in (kept.get(s["id"]) or {}).items() if k != "records"},
                 "records": len((kept.get(s["id"]) or {}).get("records") or [])} for s in ss.sources(project)]


Gathered = tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]


def _gather(factory: Any, pid: str | None, now: str) -> Gathered:
    """Every product's finds, signals and themes, each signal and theme with its project."""
    dets, recs, themes = [], [], []
    for p in products(factory, pid):
        det = sf.detect(factory, p)
        dets.append(det)
        mine = [r | {"project": p.pid, "project_title": det["title"]} for r in st.records(p)]
        recs += mine
        themes += [t | {"project": p.pid, "project_title": det["title"]} for t in st.themes(p, now, mine)]
    themes.sort(key=st.rank)
    return dets, recs, themes


def _line(dets: list[dict[str, Any]], proposals: list[dict[str, Any]]) -> tuple[str, int, int]:
    if not dets:
        return "No project yet: add or adopt one, and Rihma looks for where its users talk", 0, 0
    hearing = sum(1 for d in dets if _hears(d))
    should = sum(1 for d in dets if any(d["applies"][f] for f in VOICES))
    if not should:
        head = (f"{'This project is not' if len(dets) == 1 else 'None of these projects is'} of a kind whose users "
                "Rihma should hear from (a game, a web service, an app or an agent)")
        return f"{head}; {len(proposals)} places Rihma found are not connected yet", hearing, should
    return (f"{hearing} of {should} projects that should hear from their users do; {len(proposals)} places Rihma "
            "found are not connected yet"), hearing, should


def square(factory: Any, pid: str | None = None, filters: dict[str, str] | None = None) -> dict[str, Any]:
    """The Square for every product, or one (see the module's docstring)."""
    now, f = factory.clock.stamp(), filters or {}
    dets, recs, themes = _gather(factory, pid, now)
    proposals = [dict(x, project=d["project"], title=d["title"]) for d in dets for x in d["finds"]
                 if x["state"] == "found" and x["how"] == "connectable"]
    line, hearing, should = _line(dets, proposals)
    stream = _filtered(recs, f, themes)
    return {"project": pid, "line": line, "hearing": hearing, "should": should, "now": now,
            "projects": [{k: d[k] for k in ("project", "title", "profile", "own", "has_code", "applies")}
                         | {"finds": d["finds"], "hears": _hears(d)} for d in dets],
            "proposals": sorted(proposals, key=lambda x: (x["family"] not in VOICES, -(x.get("count") or 0))),
            "gaps": [g for d in dets for g in _gaps(d)], "volume": volume(recs, now), "themes": themes[:40],
            "themes_total": len(themes), "flow": flow(recs, themes), "stream": stream[:STREAM],
            "stream_total": len(stream), "filters": f,
            "families": [{"key": k, "label": v["label"], "plain": v["plain"]} for k, v in sd.FAMILIES.items()],
            "sources": _source_rows(factory.project(pid)) if pid else [],
            "stale_edits": _stale(factory, pid),   # a theme edit whose theme is no longer found (FR-SGA1)
            "noise_themes": _noise_themes(factory, dets)}   # themes marked noise, each can count again


def _noise_themes(factory: Any, dets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    from kernel import signal_theme_edits

    return [m | {"project": d["project"], "project_title": d["title"]} for d in dets
            for m in signal_theme_edits.noise_marks(factory.project(d["project"]))]


def _stale(factory: Any, pid: str | None) -> list[dict[str, Any]]:
    from kernel import signal_theme_edits

    return signal_theme_edits.stale(factory.project(pid)) if pid else []


def _automation(factory: Any, src: dict[str, Any] | None) -> dict[str, Any] | None:
    from kernel import automations

    if not src or not src.get("automation"):
        return None
    try:
        a = automations.get(factory, src["automation"])
    except KeyError:
        return None
    return {"id": a["id"], "state": a["state"], "name": a["name"]}


def _theme_of(factory: Any, project: Any, recs: list[dict[str, Any]], ref: str) -> dict[str, Any] | None:
    return next((t for t in st.themes(project, factory.clock.stamp(), recs) if ref in t["refs"]), None)


def trace(factory: Any, project: Any, ref: str) -> dict[str, Any]:
    """One signal in depth; KeyError when the project has no such signal."""
    from kernel import signal_loop as sl
    from kernel import signal_marks
    from kernel import signal_sources as ss

    recs = st.records(project, with_noise=True)
    rec = next((r for r in recs if r["ref"] == ref), None)
    if rec is None:
        raise KeyError(f"no signal {ref} on {project.pid}")
    noise = st.store(project)["noise"]
    theme = _theme_of(factory, project, [r for r in recs if r["ref"] not in noise], ref)
    src = next((s for s in ss.sources(project) if s["id"] == rec["source"]), None)
    last = ss.kept(project).get(rec["source"]) or {}
    fam = sd.FAMILIES[rec["family"]]
    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "record": rec,
            "source": src, "automation": _automation(factory, src),
            "read": {k: v for k, v in last.items() if k != "records"},
            "theme": ({k: theme[k] for k in ("key", "label", "reason", "open", "no_status", "undecided", "left",
                                              "total", "change")} if theme else None),
            "noise": noise.get(ref), "loop": sl.stages(project, rec, own=rec.get("family") == "rihmasto"),
            "family": {"key": rec["family"], "label": fam["label"], "plain": fam["plain"]},
            "marks": {"told": rec.get("told"), "reopened": rec.get("reopened"),     # a person's marks (FR-SGA1)
                      "history": signal_marks.history(project, ref)},
            "moved": rec.get("moved"), "told_by": signal_flow_more.told(rec)}   # moved from, said back how (SIG1)


__all__ = ["flow", "products", "square", "trace", "volume"]
