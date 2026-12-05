"""Try it, per build, for the people who test (FR-SIG1): what to test in this build, what is known already, and where
each of your own reports stands.

A tester asks two things (the Square's design, end user): "what should I play-test in this build?" and "what happened
to the report I sent?". For a project and one of its **builds** (its main line now, as Rihmasto last fetched it, and
each release Rihmasto made), ``view`` says:

- **test this**: what people reported that was fixed in this build: a report whose fixing commit is in the build's
  window (the main line's last two weeks, or the commits since the build before), and a tester's own Try it report
  whose change was decided in it, grouped by theme (kernel/signal_themes.py), so a tester confirms the fix or
  says it is still broken (kernel/signal_try_verdict.py), each item with the tester's verdict in this build and the
  build's counts of confirmed and reopened;
- **known**: what people reported that is still open, newest first, so nobody reports it twice;
- **yours**: the reports the signed-in person filed on Try it, each with its state and the loop from report to
  running (kernel/signal_loop.py).

Reading only. Git runs read-only with a time limit.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel import signal_detect as sd
from kernel import signal_loop as sl
from kernel import signal_themes as st

WINDOW_DAYS = 14
SHOWN = 30


def _shift(at: str | None, days: int) -> str | None:
    try:
        d = dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (d - dt.timedelta(days=days)).isoformat()


def builds(project: Any) -> list[dict[str, Any]]:
    """The builds a tester can try: the main line as last fetched, then each release, newest first."""
    from kernel.deliver import releases

    out = []
    rev = sd.revision(project)
    if rev is not None:
        c = sl.commit(rev[0], rev[1])
        at = c["at"] if c else None
        out.append({"id": "main", "label": f"The main line now ({rev[1][:9]})", "sha": rev[1], "at": at,
                    "since": _shift(at, WINDOW_DAYS), "since_said": f"its last {WINDOW_DAYS} days"})
    rels = sorted(releases(project), key=lambda r: r.get("release") or 0, reverse=True)
    for i, r in enumerate(rels):
        before = rels[i + 1] if i + 1 < len(rels) else None
        out.append({"id": f"release-{r.get('release')}", "label": f"Release {r.get('release')}",
                    "sha": rev[1] if rev else None, "at": r.get("at") or r.get("created"),
                    "since": (before or {}).get("at") or (before or {}).get("created"),
                    "since_said": f"since release {before.get('release')}" if before else "since the start"})
    return out


def _window(project: Any, b: dict[str, Any]) -> set[str]:
    """The commits of the build's window on its main line (full ids)."""
    rev = sd.revision(project)
    if rev is None or not b.get("sha"):
        return set()
    args = ["rev-list", "--max-count=5000"]
    if b.get("since"):
        args.append(f"--since={b['since']}")
    if b.get("at") and b["id"] != "main":
        args.append(f"--until={b['at']}")
    code, out = sl._git(rev[0], *args, b["sha"])
    return set(out.split()) if code == 0 else set()


def _in(commits: set[str], sha: str | None) -> bool:
    return bool(sha) and any(c.startswith(str(sha)) for c in commits)


def _decided_in(project: Any, card: str, b: dict[str, Any]) -> bool:
    from kernel.canon import Canon

    try:
        c = Canon(project).get_card(card)
    except KeyError:
        return False
    at = str((c.get("decision") or {}).get("at") or "")
    return bool(at) and at >= str(b.get("since") or "") and (b["id"] == "main" or at <= str(b.get("at") or "~"))


NO_BUILD: dict[str, Any] = {"id": "main", "label": "No build yet", "sha": None, "at": None, "since": None, "since_said": ""}


def _fixed_in(project: Any, recs: list[dict[str, Any]], b: dict[str, Any]) -> list[dict[str, Any]]:
    """What people reported that was fixed in the build: its fixing commit in the build's window, or a Try it
    report whose change was decided in it."""
    commits = _window(project, b)
    done = [r for r in recs if r.get("status") in ("fixed", "closed")]
    return [r for r in done if _in(commits, r.get("fixed_commit"))
            or (r["source"] == "tryit" and _decided_in(project, r["id"], b))]


def _by_theme(factory: Any, project: Any, recs: list[dict[str, Any]],
              fixed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    themes = {ref: t["label"] for t in st.themes(project, factory.clock.stamp(), recs) for ref in t["refs"]}
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in sorted(fixed, key=lambda r: str(r.get("at") or ""), reverse=True)[:SHOWN]:
        groups.setdefault(themes.get(r["ref"], "other"), []).append(_row(r))
    return [{"theme": k, "items": v} for k, v in groups.items()]


def _mine(recs: list[dict[str, Any]], person: str | None) -> list[dict[str, Any]]:
    if not person:
        return []
    return [r for r in recs if r["source"] == "tryit" and (r.get("who") or "").strip() == person.strip()]


def view(factory: Any, project: Any, build: str | None = None, person: str | None = None) -> dict[str, Any]:
    """The tester's view of one build (the main line when none is named)."""
    bs = builds(project)
    b = next((x for x in bs if x["id"] == build), bs[0] if bs else NO_BUILD)
    recs = [r for r in st.records(project) if r.get("voice") == "person"]
    fixed = _fixed_in(project, recs, b)
    known = sorted((r for r in recs if r.get("status") == "open"), key=lambda r: str(r.get("at") or ""), reverse=True)
    mine = _mine(recs, person)[:20]
    git = sl.reader(project, False, mine)           # their commits and lines read once
    test_this = _judged(project, _by_theme(factory, project, recs, fixed), b["id"])
    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "builds": bs, "build": b,
            "test_this": test_this, "test_count": len(fixed), **_counts(test_this),
            "known": [_row(r) for r in known[:15]], "known_total": len(known),
            "yours": [_row(r) | {"card": r["id"], "loop": sl.stages(project, r, git=git),
                                 "verdict": r.get("verdict")} for r in mine],
            "person": person, "voices": len(recs)}


def _judged(project: Any, groups: list[dict[str, Any]], build: str) -> list[dict[str, Any]]:
    """Each item to test with the tester's verdict in this build (kernel/signal_try_verdict.py, FR-SGA1)."""
    from kernel import signal_try_verdict as tv

    return [g | {"items": [i | {"verdict": tv.latest(project, i["ref"], build)} for i in g["items"]]} for g in groups]


def _counts(groups: list[dict[str, Any]]) -> dict[str, int]:
    said = [(i.get("verdict") or {}).get("verdict") for g in groups for i in g["items"]]
    return {"confirmed": said.count("confirmed"), "reopened": said.count("reopened")}


def _row(r: dict[str, Any]) -> dict[str, Any]:
    return {k: r.get(k) for k in ("ref", "id", "text", "area", "kind", "at", "status", "fixed_commit", "source",
                                  "label", "who")}


__all__ = ["builds", "view"]
