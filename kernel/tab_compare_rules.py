"""The record tabs' own now vs should (FR-TAB1): one reader per tab, each comparing its records with an explicit
target from ``TARGETS`` (kernel/tab_compare.py says where each target is set).

Each reader returns ``[(key, label, Cell)]`` in the scorecard's one vocabulary (kernel/scorecard.py): ok, look,
gap, not_measured or na, each cell with its count, why, the records it rests on as a cockpit link and, where one
exists, the fix. Nothing measured is never failed and never 0: a project with no contract yet has its spec ``na``
with why, not "0 of 0". Reading only.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel.scorecard import Cell, href

Row = tuple[str, str, Cell]
TARGETS: dict[str, dict[str, Any]] = {
    "questions": {"oldest_days": 7, "why": "an open question waits at most a week"},
    "assumptions": {"overdue": 0, "why": "no assumption past the date it was to be checked"},
    "spec": {"untested": 0, "why": "every acceptance criterion is named by a test"},
    "tasks": {"blocked": 0, "why": "no task escalated or stopped"},
    "inbox": {"oldest_days": 3, "why": "a card waits at most three days for its decision"},
    "changes": {"oldest_days": 5, "why": "a change proposal is decided within five days"},
    "align": {"open": 0, "why": "no drift between the repository and the plan left open"},
    "track": {"blocking": 0, "why": "nothing holds the run"},
}


def _age_days(project: Any, stamp: str | None) -> float | None:
    if not stamp:
        return None
    try:
        made = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    return round((project.factory.clock.now() - made).total_seconds() / 86400, 1)


def _word(n: int, singular: str) -> str:
    return f"{n} {singular}" if n == 1 else f"{n} {singular}s"


def _waiting(project: Any, rows: list[dict[str, Any]], view: str, target_days: int, singular: str) -> list[Row]:
    ages = [a for a in (_age_days(project, r.get("created")) for r in rows) if a is not None]
    open_cell = Cell("ok", count=len(rows), label=f"{len(rows)} open", why=f"{_word(len(rows), singular)} open",
                     evidence_href=href(project.pid, view))
    if not rows:
        return [("open", "Open", open_cell), ("oldest", "Oldest wait", Cell("ok", label="none waiting",
                                                                         why=f"no {singular} waits",
                                                                         evidence_href=href(project.pid, view)))]
    oldest = max(ages) if ages else None
    if oldest is None:
        return [("open", "Open", open_cell), ("oldest", "Oldest wait", Cell(
            "not_measured", why=f"the open {singular}s carry no date", evidence_href=href(project.pid, view)))]
    late = sum(1 for a in ages if a > target_days)
    state = "ok" if not late else "look" if oldest <= 2 * target_days else "gap"
    return [("open", "Open", open_cell), ("oldest", "Oldest wait", Cell(
        state, count=late, label=f"{oldest:g} days", why=f"{late} of {len(rows)} wait past {target_days} days (the "
                                                          f"target); the oldest {oldest:g} days",
        evidence_href=href(project.pid, view)))]


def questions(project: Any) -> list[Row]:
    from kernel.canon import Canon

    c = Canon(project)
    opened, answered = c.questions("open"), [q for q in c.questions() if q.get("status") != "open"]
    rows = _waiting(project, opened, "questions", TARGETS["questions"]["oldest_days"], "question")
    return rows + [("answered", "Answered", Cell("ok" if answered or not opened else "look", count=len(answered),
                                                 label=f"{len(answered)} answered",
                                                 why=f"{len(answered)} answered or assumed",
                                                 evidence_href=href(project.pid, "questions")))]


def assumptions(project: Any) -> list[Row]:
    from kernel.canon import Canon

    c = Canon(project)
    every, overdue = c.assumptions(), c.overdue()
    opened = [a for a in every if a.get("status") == "open"]
    settled = len(every) - len(opened)
    ev = href(project.pid, "assumptions")
    return [("unconfirmed", "Unconfirmed", Cell("ok" if not opened else "look", count=len(opened),
                                                label=f"{len(opened)} open", why=f"{len(opened)} not confirmed yet, "
                                                                                 f"{settled} settled",
                                                evidence_href=ev)),
            ("overdue", "Past their date", Cell("ok" if not overdue else "gap", count=len(overdue),
                                                label=f"{len(overdue)} overdue",
                                                why=f"{len(overdue)} past the date they were to be checked "
                                                    "(target: none)", evidence_href=ev))]


def spec(project: Any) -> list[Row]:
    from kernel.status import evidence

    ev = href(project.pid, "spec")
    if not project.path("contract.json").exists():
        return [("tested", "Criteria with a test", Cell("na", why="no contract yet: criteria come with it",
                                                        evidence_href=ev))]
    rows = evidence(project)
    if not rows:
        return [("tested", "Criteria with a test", Cell("na", why="the contract has no acceptance criteria yet",
                                                        evidence_href=ev))]
    named = [r for r in rows if r.get("state") != "not_measured"]
    without = len(rows) - len(named)
    state = "ok" if not without else "look" if without * 4 <= len(rows) else "gap"
    return [("tested", "Criteria with a test", Cell(state, count=without, label=f"{len(named)} of {len(rows)}",
                                                    why=f"{len(named)} of {len(rows)} criteria are named by a test; "
                                                        f"{without} without (target: none)", evidence_href=ev))]


def tasks(project: Any) -> list[Row]:
    from kernel import track

    t = track.tasks(project)
    ev = href(project.pid, "tasks")
    if not t["measured"]:
        return [("done", "Done", Cell("na", why=t["basis"], evidence_href=ev))]
    blocked = int(t.get("escalated") or 0) + int(t.get("stopped") or 0)
    return [("done", "Done", Cell("ok", count=t["done"], label=f"{t['done']} of {t['total']}", why=t["basis"],
                                  evidence_href=ev)),
            ("blocked", "Blocked", Cell("ok" if not blocked else "gap", count=blocked, label=f"{blocked} blocked",
                                        why=f"{blocked} escalated or stopped (target: none)", evidence_href=ev))]


def _cards(project: Any, kind: str | None) -> list[dict[str, Any]]:
    from kernel.canon import Canon

    return Canon(project).cards(kind=kind)


def inbox(project: Any) -> list[Row]:
    return _waiting(project, _cards(project, None), "inbox", TARGETS["inbox"]["oldest_days"], "card")


def changes(project: Any) -> list[Row]:
    return _waiting(project, _cards(project, "change"), "changes", TARGETS["changes"]["oldest_days"],
                    "change proposal")


def align(project: Any) -> list[Row]:
    from kernel import structure_policy

    found = structure_policy.findings(project)
    n = sum(len(v) for v in found.values())
    return [("drift", "Drift open", Cell("ok" if not n else "look", count=n, label=f"{n} open",
                                         why=f"{_word(n, 'item')} where the repository and the plan differ, open "
                                             "(target: none)", evidence_href=href(project.pid, "align")))]


def track_tab(project: Any) -> list[Row]:
    from kernel import track

    b = track.blocking(project)
    ev = href(project.pid, "track")
    return [("blocking", "Holding the run", Cell("ok" if not b["value"] else "gap", count=b["value"],
                                                 label=_word(b["value"], "card"), why=b["basis"], evidence_href=ev))]


def _provider(module: str) -> Any:
    def read(project: Any) -> list[Row]:
        import importlib

        p = importlib.import_module(module).PROVIDER
        cols = p.columns(project)
        cells = p.cells(project) if cols else {}
        return [(c.key, c.label, cells.get(c.key) or Cell("not_measured", why=f"{c.label}: nothing says"))
                for c in cols]
    return read


READERS = {"questions": questions, "assumptions": assumptions, "spec": spec, "tasks": tasks, "inbox": inbox,
           "changes": changes, "align": align, "track": track_tab, "swarm": _provider("kernel.scorecard_swarm"),
           "graph": _provider("kernel.graph_score")}
