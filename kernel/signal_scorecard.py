"""The Square's signals on the scorecard and in Rihma's suggestions (FR-SIG1, FB-0015, FB-0014): where each project
listens now, against where it should.

- **The scorecard** (kernel/scorecard.py, area ``signals``): one column per family of sources the project should
  hear from (kernel/signal_detect.py ``FAMILIES``: people using it, testers and playtests, issue trackers, chat and
  community, errors and monitoring, Rihmasto's own feedback). A family connected and heard is ok (how many are open);
  found and not connected is suggested, with the fix that connects it; found but needing IT or a reader that does
  not exist yet is unavailable, saying which; a source whose last read failed is failing; one a person stopped is
  paused; a family the project should hear from with nothing found is missing, with how to start listening; a
  family that does not apply is said so. Each cell's evidence is the Square for that project and family.
- **The fixes** (kernel/fixes.py), end-user feedback first: ``signals.collect.<adapter>`` connects the largest
  find of that kind on every project it fits (testers' and users' reports and playtest notes first, P2; issue
  trackers, real incidents and Rihmasto's own feedback after, P3); ``signals.read`` reads again a source whose last
  read failed (P2); ``signals.theme`` makes a change from the theme people say most that has none (P3).

Importing this module registers both. Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

from kernel import finding_state, fixes
from kernel import signal_detect as sd
from kernel import signal_found as sf
from kernel.scorecard import Cell, Column, Provider

AREA = "signals"
FIRST = ("records_file", "playtest_notes")    # what people said, first (FB-0015)
TITLES = {"records_file": "Collect the reports testers and users already file",
          "playtest_notes": "Collect the playtest notes",
          "github_issues": "Collect the GitHub issues",
          "incidents": "Collect the real incidents as signals",
          "rihmasto_feedback": "Collect Rihmasto's own feedback"}
GAP = {"people": "Nothing says what the people using it think: put a Rihmasto feedback chat on its website, or have "
                 "IT point its website's form at a Rihmasto doorbell",
       "testers": "No tester's report is kept anywhere Rihma can read: testers report on its Try it view",
       "issues": "No issue tracker found: connect the GitHub repository it comes from",
       "errors": "Nothing reports its errors: Health's probe check opens an incident when it stops answering",
       "chat": "No chat group found", "rihmasto": "Rihmasto's feedback loop is empty"}


def href(pid: str, family: str | None = None) -> str:
    return f"#/square?project={pid}" + (f"&family={family}" if family else "")


def columns(project: Any) -> list[Column]:
    if project.pid.startswith("_"):
        return []
    det = sf.detect(project.factory, project)
    return [Column(k, v["label"], v["plain"], v["personas"]) for k, v in sd.FAMILIES.items() if det["applies"][k]]


def _records(project: Any, family: str) -> list[dict[str, Any]]:
    from kernel import signal_themes as st

    return [r for r in st.records(project) if r["family"] == family]


def _open(project: Any, family: str) -> tuple[int, int]:
    """How many records, and how many open by the one rule (kernel/finding_state.py): no status is not open."""
    recs = _records(project, family)
    return len(recs), sum(1 for r in recs if finding_state.is_open(r))


def _heard(project: Any, family: str, heard: list[dict[str, Any]], ev: str) -> Cell:
    recs = _records(project, family)
    total, open_n = len(recs), sum(1 for r in recs if finding_state.is_open(r))
    none = sum(1 for r in recs if finding_state.said_none(r))
    names = ", ".join(f["label"] for f in heard[:2])
    return Cell("ok", count=open_n, label=f"{open_n} open of {total}" if total else "connected, quiet",
                why=f"Heard from {names}" + ("" if total else ": nothing arrived yet")
                + (f"; {none} with no status, not counted as open" if none else ""), evidence_href=ev)


def _suggested(found: list[dict[str, Any]], ev: str) -> Cell:
    best = max(found, key=lambda f: f.get("count") or 0)
    n = best.get("count")
    said = f": {best['said']}" if best.get("said") else ""
    return Cell("suggested", count=n, label=f"found {n}" if n else "found",
                why=f"Rihma found {best['label']}{said}. Connect it and Rihma reads it every morning.",
                evidence_href=ev, fix=f"signals.collect.{best['adapter']}")


def _quiet(family: str, finds: list[dict[str, Any]], ev: str, why_not: str = "") -> Cell:
    """A family with nothing heard and nothing to connect: stopped, needing IT or a reader, or missing (with why, when
    the reason is known: an issue tracker's missing GitHub repository)."""
    stopped = [f for f in finds if f["state"] == "stopped"]
    if stopped:
        return Cell("paused", label="stopped", why=f"{stopped[0]['label']} was stopped", evidence_href=ev)
    held = [f for f in finds if f["state"] == "found" and f["how"] in ("needs_it", "no_connector")]
    if held:
        f = held[0]
        return Cell("unavailable", label="needs IT" if f["how"] == "needs_it" else "no reader yet",
                    why=f"Found {f['label']}: {f['why']}", evidence_href=ev)
    return Cell("gap", label="none found", why=GAP[family] + (f" ({why_not})" if why_not else ""), evidence_href=ev)


def _cell(project: Any, family: str, finds: list[dict[str, Any]], why_not: str = "") -> Cell:
    ev = href(project.pid, family)
    failing = next((f for f in finds if f["state"] == "connected" and _last_error(project, f)), None)
    if failing:
        return Cell("failing", label="last read failed", why=f"{failing['label']}: {_last_error(project, failing)}",
                    evidence_href=ev, fix="signals.read")
    heard = [f for f in finds if f["state"] in ("connected", "built_in")]
    if heard:
        return _heard(project, family, heard, ev)
    found = [f for f in finds if f["state"] == "found" and f["how"] == "connectable"]
    return _suggested(found, ev) if found else _quiet(family, finds, ev, why_not)


def _last_error(project: Any, f: dict[str, Any]) -> str | None:
    from kernel import signal_sources as ss

    return ((ss.kept(project).get(f.get("source") or "") or {}).get("error")) if f.get("source") else None


def cells(project: Any) -> dict[str, Cell]:
    det = sf.detect(project.factory, project)
    by: dict[str, list[dict[str, Any]]] = {}
    for f in det["finds"]:
        by.setdefault(f["family"], []).append(f)
    return {fam: _cell(project, fam, by.get(fam, []), det.get("no_github", "") if fam == "issues" else "")
            for fam, on in det["applies"].items() if on}


PROVIDER = Provider(area=AREA, title="Where users are heard", columns=columns, cells=cells,
                    href=lambda pid: href(pid),
                    personas=("business_owner", "product_owner", "developer", "operations", "it"))


def _best(d: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The largest connectable find of each kind on one project."""
    best: dict[str, dict[str, Any]] = {}
    for f in d["finds"]:
        if f["state"] != "found" or f["how"] != "connectable" or f["adapter"] not in TITLES:
            continue
        cur = best.get(f["adapter"])
        if cur is None or (f.get("count") or 0) > (cur.get("count") or 0):
            best[f["adapter"]] = f
    return best


def _collect(dets: list[dict[str, Any]]) -> list[fixes.Fix]:
    hits: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for d in dets:
        for adapter, f in _best(d).items():
            hits.setdefault(adapter, []).append((d, f))
    out = []
    for adapter, rows in sorted(hits.items(), key=lambda kv: (kv[0] not in FIRST, kv[0])):
        pids = [d["project"] for d, _ in rows]
        said = "; ".join(f"{d['title']}: {f['label']}" + (f" ({f['said']})" if f.get("said") else "")
                         for d, f in rows[:4]) + (f"; and {len(rows) - 4} more" if len(rows) > 4 else "")
        out.append(fixes.Fix(
            id=f"signals.collect.{adapter}", area=AREA, kind=f"collect_{adapter}", title=TITLES[adapter],
            op="connect_signal_source", projects=pids, args={d["project"]: {"source": f["key"]} for d, f in rows},
            priority="P2" if adapter in FIRST else "P3", cause=f"signals_collect_{adapter}",
            evidence={"said": said, "count": len(rows), "href": "#/square"},
            writes={p: [f"projects/{p}/signal_sources.json", f"projects/{p}/signals_read.json",
                        "automations/automations.json (a collect automation, every morning)"] for p in pids}))
    return out


def _reads(dets: list[dict[str, Any]], factory: Any) -> list[fixes.Fix]:
    rows = []
    for d in dets:
        p = factory.project(d["project"])
        bad = next((f for f in d["finds"] if f["state"] == "connected" and _last_error(p, f)), None)
        if bad:
            rows.append((d, bad, _last_error(p, bad)))
    if not rows:
        return []
    pids = [d["project"] for d, _, _ in rows]
    return [fixes.Fix(id="signals.read", area=AREA, kind="read_signals", title="Read again the sources that failed",
                      op="read_signal_source", projects=pids,
                      args={d["project"]: {"source": f["source"]} for d, f, _ in rows},
                      priority="P2", cause="signals_read",
                      evidence={"said": "; ".join(f"{d['title']}: {why}" for d, _, why in rows[:3]), "count": len(rows),
                                "href": "#/square"},
                      writes={p: [f"projects/{p}/signals_read.json"] for p in pids})]


def _themes(dets: list[dict[str, Any]], factory: Any) -> list[fixes.Fix]:
    from kernel import signal_themes as st

    rows = []
    for d in dets:
        p = factory.project(d["project"])
        top = next((t for t in st.themes(p, factory.clock.stamp()) if t["undecided"] >= 3 and not t["change"]), None)
        if top:
            rows.append((d, top))
    if not rows:
        return []
    pids = [d["project"] for d, _ in rows]
    return [fixes.Fix(id="signals.theme", area=AREA, kind="theme_change",
                      title="Make a change from what people say most",
                      op="theme_to_change", projects=pids, args={d["project"]: {"theme": t["key"]} for d, t in rows},
                      priority="P3", cause="signals_theme",
                      evidence={"said": "; ".join(f"{d['title']}: {t['label']} ({t['left']})"
                                                  for d, t in rows[:3]),
                                "count": len(rows), "href": "#/square"},
                      writes={p: [f"projects/{p}/canon (one change card)", f"projects/{p}/signal_themes.json"]
                              for p in pids})]


def provide(factory: Any, project: Any = None) -> list[fixes.Fix]:
    """The signals area's fixes: connect what was found, read again what failed, a change from the top theme."""
    from kernel.signal_view import products

    ps = [project] if project is not None else products(factory)
    dets = [sf.detect(factory, p) for p in ps if not p.pid.startswith("_") and not p.meta.get("archived")]
    return [*_collect(dets), *_reads(dets, factory), *_themes(dets, factory)]


fixes.register(AREA, provide)

__all__ = ["AREA", "PROVIDER", "cells", "columns", "href", "provide"]
