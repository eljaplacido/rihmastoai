"""The decisions area's scorecard and fixes (FR-SCO1, FR-FIX1, FR-DEC1): what waits on a person in each project, now
against what it should be.

One row per project, Rihmasto's own records included (its proposals are decided like any card). Five columns, read
from the queue (kernel/decide_queue.py), never computed a second way:

- **Blocking work** (``blocking``): ok at none; failing when one has waited past the inbox target (work stands
  still), needs a look otherwise;
- **Waiting** (``waiting``): what waits on a person (cards, agent actions, asks, assumptions that block), with the
  oldest wait: ok within the target, needs a look past it;
- **Rihma can settle** (``settle``): how many of them, and of the project's repository proposals, Rihma's rules can
  decide for the person (the triage's assumptions and deferrals, low-risk agent actions, the alignment's own
  advice): suggested, with the fix that applies them in one signed batch;
- **Repository proposals** (``repo``): an adopted project's alignment items to decide: not measured, with the fix
  that reads the repository, when it was never read; needs a look with their count; ok at none; not applicable to a
  project Rihmasto builds itself;
- **Standing rules** (``rules``): whether decisions are only audited (every one waits for a person) or applied by a
  rule (a standing approval for agent actions, a delegated card kind), and, when the agent actions' load says so,
  the balanced rule suggested as a fix.

The same rules are the area's fixes (``provide``): ``decide.proposals`` (apply Rihma's proposals: operation
``apply_decisions``), ``decide.align_scan`` (read a repository never read for alignment: ``align_scan``) and
``decide.standing_rule`` (a balanced rule where agent actions pile up: ``approval_rules``). Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel import approval_rules, decide_queue, fixes
from kernel.scorecard import Cell, Column, Provider, href

AREA = "decide"
COLUMNS = (
    Column("blocking", "Blocking work", "decisions the next step waits on", ("product_owner", "business_owner")),
    Column("waiting", "Waiting", "what waits on a person, and for how long", ("business_owner", "product_owner")),
    Column("settle", "Rihma can settle", "what Rihma's rules can decide for you in one batch", ("business_owner",)),
    Column("repo", "From its own plans", "an adopted project's own plans and tests to accept, defer or reject",
           ("product_owner", "developer")),
    Column("rules", "Standing rules", "audit and trace only, or apply by a rule", ("it", "developer")),
)
FIX_PROPOSALS = "decide.proposals"
FIX_ALIGN = "decide.align_scan"
FIX_RULE = "decide.standing_rule"


def columns(project: Any) -> list[Column]:
    return list(COLUMNS)


def _triage(pid: str) -> str:
    return href(pid, decide_queue.page_of(pid))


def _blocking(pid: str, items: list[dict[str, Any]]) -> Cell:
    rows = [i for i in items if i["blocking"]]
    if not rows:
        return Cell("ok", count=0, label="none", why="nothing blocks work", evidence_href=_triage(pid))
    late = [i for i in rows if (i["wait_h"] or 0) > decide_queue.TARGET_HOURS]
    first = max(rows, key=lambda i: i["wait_h"] or 0)
    why = f"{first['ref']} has waited {first['wait_said']}: {first['why']}"
    return Cell("failing" if late else "look", count=len(rows), label=f"{len(rows)} blocking", why=why,
                evidence_href=_triage(pid))


def _waiting(pid: str, s: dict[str, Any]) -> Cell:
    if not s["open"]:
        return Cell("ok", count=0, label="none", why="nothing waits on a person", evidence_href=_triage(pid))
    late = s["oldest_h"] is not None and s["oldest_h"] > decide_queue.TARGET_HOURS
    why = (f"{s['open']} wait; the oldest {s['oldest_said']}"
           + (f", past the {decide_queue.TARGET_HOURS:.0f} h target" if late else ", within the target"))
    return Cell("look" if late else "ok", count=s["open"], label=f"{s['open']} · {s['oldest_said']}", why=why,
                evidence_href=_triage(pid))


def _settle(pid: str, items: list[dict[str, Any]]) -> Cell:
    take = [i for i in items if i["proposal"]]
    n = sum(i["count"] for i in take)
    if not n:
        stays = sum(i["count"] for i in items if not i["proposal"])
        return Cell("ok", count=0, label="nothing" if not stays else "none: a person decides",
                    why="nothing Rihma's rules could decide here" if not stays else
                    ("the 1 item left needs a person" if stays == 1 else f"each of the {stays} items left needs a "
                                                                          "person"), evidence_href=_triage(pid))
    return Cell("suggested", count=n, label=f"{n} to settle",
                why=f"Rihma's rules can decide {n} for you in one signed batch{decide_queue.stays_said(items)}",
                evidence_href=_triage(pid), fix=FIX_PROPOSALS)


def _repo(pid: str, s: dict[str, Any]) -> Cell:
    if s["repo_state"] == "na":
        return Cell("na", why="Rihmasto builds it itself: it has no plans of its own to align with")
    if s["repo_state"] == "unread":
        return Cell("not_measured", why="its own files were never read for alignment, so what they ask to decide is "
                                        "not known", evidence_href=href(pid, "align"), fix=FIX_ALIGN)
    if not s["repo"]:
        return Cell("ok", count=0, label="none", why="every proposal from its own plans is decided",
                    evidence_href=href(pid, "align"))
    many = s["repo"] != 1
    return Cell("look", count=s["repo"], label=f"{s['repo']} to decide",
                why=f"{s['repo']} proposal{'s' if many else ''} from its own plans, tests and Rihmasto's conventions "
                    f"wait{'' if many else 's'}",
                evidence_href=href(pid, "align"))


def _rules(pid: str, s: dict[str, Any], advise: bool) -> Cell:
    r = s["rules"]
    if r["mode"] == "apply":
        bits = ([f"agent actions up to {r['max_risk']} risk by rule {r['id']} until {str(r['until'])[:10]}"]
                if r["active"] else []) + [f"{', '.join(d['kinds'])} by {d['id']}" for d in r["delegations"]]
        return Cell("ok", label="apply by rule", why="decided by rule: " + "; ".join(bits),
                    evidence_href=_triage(pid))
    if advise:
        return Cell("suggested", label="audit · rule suggested",
                    why="agent actions pile up while every one waits for a person: a balanced rule approves the "
                        "low-risk ones at once, in your name", evidence_href=_triage(pid), fix=FIX_RULE)
    return Cell("ok", label="audit and trace", why="every decision waits for a person; nothing is decided by a rule",
                evidence_href=_triage(pid))


def _advise_rule(project: Any) -> bool:
    load = approval_rules.load(project)
    return any(a.get("kind") == "preset" for a in load.get("advice") or [])


def cells(project: Any) -> dict[str, Cell]:
    items, head = decide_queue.project_items(project.factory, project)
    s = decide_queue.summary(project, items, head)
    pid = project.pid
    return {"blocking": _blocking(pid, items), "waiting": _waiting(pid, s), "settle": _settle(pid, items),
            "repo": _repo(pid, s), "rules": _rules(pid, s, s["rules"]["mode"] == "audit" and _advise_rule(project))}


# -- the area's fixes ------------------------------------------------------------------------------------------

def _per_project(factory: Any, project: Any) -> list[tuple[Any, list[dict[str, Any]], dict[str, Any]]]:
    out = []
    for p in ([project] if project is not None else factory.projects()):
        try:
            items, head = decide_queue.project_items(factory, p)
        except (OSError, ValueError, KeyError):
            continue
        out.append((p, items, decide_queue.summary(p, items, head)))
    return out


def _proposals_fix(rows: list[tuple[Any, list[dict[str, Any]], dict[str, Any]]]) -> fixes.Fix | None:
    args, total, late = {}, 0, False
    for p, items, _ in rows:
        take = [i for i in items if i["proposal"]]
        if take:
            args[p.pid] = {"project": p.pid, "keys": [decide_queue.key_of(i) for i in take]}
            total += sum(i["count"] for i in take)
            late = late or any((i["wait_h"] or 0) > decide_queue.TARGET_HOURS and i["source"] != "repo" for i in take)
    if not args:
        return None
    n = len(args)
    return fixes.Fix(id=FIX_PROPOSALS, area=AREA, kind="proposals", title="Let Rihma settle what its rules can decide",
                     op="apply_decisions", projects=list(args), args=args, priority="P2" if late else "P3",
                     cause="decisions_waiting",
                     writes={pid: [f"projects/{pid}: each decision in its own record and ledger (the project's own "
                                   "files are never written)"] for pid in args},
                     evidence={"said": _settle_said(total, n, rows), "count": total, "href": "#/decide"})


def _settle_said(total: int, n: int, rows: list[tuple[Any, list[dict[str, Any]], dict[str, Any]]]) -> str:
    """The proposals fix's evidence: how many, in how many projects, and what stays only when something blocks."""
    return (f"{total} decision{'s' if total != 1 else ''} in {n} project{'s' if n != 1 else ''} can be settled by rule"
            + decide_queue.stays_said([i for _, items, _ in rows for i in items]))


def _align_fix(rows: list[tuple[Any, list[dict[str, Any]], dict[str, Any]]]) -> fixes.Fix | None:
    pids = [p.pid for p, _, s in rows if s["repo_state"] == "unread"]
    if not pids:
        return None
    return fixes.Fix(id=FIX_ALIGN, area=AREA, kind="align_scan",
                     title="Read the project's own files for what they ask to decide",
                     op="align_scan", projects=pids, args={pid: {} for pid in pids}, priority="P2",
                     cause="alignment_unread",
                     writes={pid: [f"projects/{pid}/alignment/scan.json (Rihmasto's own record; the project's own "
                                   "files are only read)"] for pid in pids},
                     evidence={"said": f"{len(pids)} adopted project{'s' if len(pids) != 1 else ''} never read for "
                                       "alignment: what their own plans and tests ask you to decide is not known",
                               "count": len(pids), "href": "#/decide"})


def _rule_fix(rows: list[tuple[Any, list[dict[str, Any]], dict[str, Any]]]) -> fixes.Fix | None:
    pids = [p.pid for p, _, s in rows if s["rules"]["mode"] == "audit" and _advise_rule(p)]
    if not pids:
        return None
    return fixes.Fix(id=FIX_RULE, area=AREA, kind="standing_rule", title="Approve low-risk agent actions by rule",
                     op="approval_rules", projects=pids,
                     args={pid: {"preset": "balanced", "reason": "agent actions piled up past the inbox target"}
                           for pid in pids}, priority="P3", cause="approval_load",
                     writes={pid: [f"projects/{pid}/approval_rules.json (a balanced rule for 30 days, in your name)"]
                             for pid in pids},
                     evidence={"said": "agent actions wait past the target while every one waits for a person",
                               "count": len(pids), "href": "#/decide"})


def provide(factory: Any, project: Any = None) -> list[fixes.Fix]:
    """The decisions area's fixes, across every project (or one)."""
    rows = _per_project(factory, project)
    return [f for f in (_proposals_fix(rows), _align_fix(rows), _rule_fix(rows)) if f is not None]


PROVIDER = Provider(area=AREA, title="Decisions", columns=columns, cells=cells, href=_triage,
                    personas=("business_owner", "product_owner", "developer"))
fixes.register(AREA, provide)

__all__ = ["AREA", "COLUMNS", "FIX_ALIGN", "FIX_PROPOSALS", "FIX_RULE", "PROVIDER", "cells", "columns", "provide"]
