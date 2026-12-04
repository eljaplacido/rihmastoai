"""Rihma's proposed decisions, applied in one signed batch with live progress per item (FR-DEC1).

The owner (2026-11-25): "I got 50 decisions. Can you prioritize those that block work? And assume me the answers."
The queue (kernel/decide_queue.py) says, by rule, which waiting decisions Rihma could settle: an open question goes
on with its perspective's suggested answer, a change or an update is deferred until it matters (kernel/triage.py),
a low-risk agent action is approved (kernel/action_gate.py), and an adopted project's repository proposals are
deferred, rejected as stale or accepted from current sources as its alignment advises (kernel/alignment_triage.py).
``apply`` does them, once a person confirms:

- each through its own module, as a click there would, so each is recorded where it lives (the canon's decision
  and ``triage_assumed``, ``action_approval_decided``, ``alignment_deferred`` ...), signed by the person with the
  persona that item needs among those they hold (``sign`` answers it, and refuses one they may not decide);
- one ``decisions_applied`` record per project and one for the batch on the factory's own ledger, naming what was
  applied and what was left with why (Rihmasto's own items are in the batch's record: a second record there would
  read as a second batch with the same id);
- what blocks work is never in it (it has no proposal), a critical agent action neither (it has none), and the
  person may leave any item out (``skip``); an item the queue no longer proposes is left, said, not fatal;
- each item a step of a live progress (kernel/progress.py), with what it did and the link to it, so the Jobs page
  shows a batch across projects item by item while it runs.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from kernel import decide_queue
from kernel.canon import DecisionRefused
from kernel.people import is_person

Signer = Callable[[str, list[str]], str]
NOT_OFFERED = "not in Rihma's proposal now: decided already, it blocks work, or there is nothing to propose"


def _batch_id(factory: Any) -> str:
    from kernel.learn import factory_project

    return f"DCB-{len(factory_project(factory).ledger().of_kind('decisions_applied')) + 1:04d}"


def _proposed(factory: Any, project: str | None) -> list[tuple[Any, dict[str, Any]]]:
    """Every row Rihma proposes now, in one project or every project, with its key."""
    projects = [factory.project(project)] if project else list(factory.projects())
    rows: list[tuple[Any, dict[str, Any]]] = []
    for p in projects:
        try:
            items, _ = decide_queue.project_items(factory, p)
        except (OSError, ValueError, KeyError):
            continue
        rows += [(p, i | {"key": decide_queue.key_of(i)}) for i in items if i["proposal"]]
    return rows


def _chosen(factory: Any, project: str | None, keys: Iterable[str] | None,
            skip: Iterable[str]) -> tuple[list[tuple[Any, dict[str, Any]]], list[dict[str, str]]]:
    """The proposal's items to apply, read now, and those asked for that are not offered, with why."""
    rows = _proposed(factory, project)
    left_out = set(skip or ())
    wanted = None if keys is None else set(keys)
    offered = {r["key"] for _, r in rows}
    take = [(p, r) for p, r in rows if r["key"] not in left_out and (wanted is None or r["key"] in wanted)]
    gone = [_said_of(k, NOT_OFFERED) for k in sorted(wanted or ()) if k not in offered and k not in left_out]
    held = [_said_of(k, "left out by the person") for k in sorted(left_out & offered)]
    return take, gone + held


def _said_of(key: str, why: str) -> dict[str, str]:
    """An item that is not applied, by its key ("<project>|<id>"), with why."""
    pid, _, ref = key.partition("|")
    return {"key": key, "project": pid, "ref": ref or key, "why": why,
            "href": f"#/p/{pid}/{decide_queue.page_of(pid)}" if ref else ""}


def _plan(rep: Any, take: list[tuple[Any, dict[str, Any]]]) -> None:
    from kernel import progress as kprogress

    groups: dict[str, dict[str, Any]] = {}
    for p, r in take:
        g = groups.setdefault(p.pid, {"label": r["project_title"], "steps": []})
        g["steps"].append(kprogress.step(r["key"], f"{r['title'][:120]}"))
    rep.plan([kprogress.group(pid, g["label"], g["steps"]) for pid, g in groups.items()])
    rep.links = {r["key"]: r["href"] for _, r in take}


def _cards(project: Any, rows: list[dict[str, Any]], who: dict[str, Any], rep: Any) -> None:
    """Cards, per persona that signs them, through the triage's own confirm (one ``triage_assumed`` each)."""
    from kernel import triage

    done, left = who["applied"], who["left"]
    by_persona: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        try:
            by_persona.setdefault(who["sign"](project.pid, r["deciders"]), []).append(r)
        except (DecisionRefused, PermissionError, ValueError) as exc:
            left.append(_fail(rep, r, str(exc)))
    for persona, mine in by_persona.items():
        for r in mine:
            rep.start(r["key"], f"{r['proposal']['verdict']}: {r['title'][:100]}")
        try:
            out = triage.confirm(project, person=who["person"], persona=persona, cards=[r["ref"] for r in mine])
        except (DecisionRefused, triage.TriageRefused, ValueError, KeyError) as exc:
            left += [_fail(rep, r, str(exc)) for r in mine]
            continue
        why = {x["card"]: x["why"] for x in out["left"]}
        for r in mine:
            if r["ref"] in why:
                left.append(_fail(rep, r, why[r["ref"]]))
                continue
            said = "assumed: " + r["proposal"]["said"] if r["ref"] in out["assumed"] else "deferred until it matters"
            done.append(_ok(rep, r, said, persona))


def _actions(project: Any, rows: list[dict[str, Any]], who: dict[str, Any], rep: Any) -> None:
    """Low-risk agent actions, approved together (kernel/action_gate.py ``decide_many``: never a critical one)."""
    from kernel import action_gate

    done, left = who["applied"], who["left"]
    if not rows:
        return
    try:
        persona = who["sign"](project.pid, [])
    except (DecisionRefused, PermissionError, ValueError) as exc:
        left += [_fail(rep, r, str(exc)) for r in rows]
        return
    for r in rows:
        rep.start(r["key"], f"approve: {r['title'][:100]}")
    out = action_gate.decide_many(project, [r["ref"] for r in rows], verdict="approve", person=who["person"],
                                  persona=persona, note=f"Rihma's proposal, confirmed in batch {who['batch']}")
    why = {s["id"]: s["why"] for s in out["skipped"]}
    for r in rows:
        if r["ref"] in why:
            left.append(_fail(rep, r, why[r["ref"]]))
        else:
            done.append(_ok(rep, r, "approved: the agent goes on", persona))


def _repo(project: Any, rows: list[dict[str, Any]], who: dict[str, Any], rep: Any) -> None:
    """An adopted project's alignment proposals, one triage action each, on exactly the items read just now."""
    from kernel import alignment_triage
    from kernel.alignment_records import AlignRefused

    done, left = who["applied"], who["left"]
    for r in rows:
        try:
            persona = who["sign"](project.pid, r["deciders"])
            rep.start(r["key"], f"{r['title'][:100]}")
            out = alignment_triage.act(project, r["proposal"]["verdict"], person=who["person"], persona=persona,
                                       items=list(r.get("items") or []))
        except (AlignRefused, DecisionRefused, PermissionError, ValueError, KeyError) as exc:
            left.append(_fail(rep, r, str(exc)))
            continue
        done.append(_ok(rep, r, out["said"], persona))


def _ok(rep: Any, r: dict[str, Any], said: str, persona: str) -> dict[str, Any]:
    rep.done(r["key"], {"applied": r["count"]}, said=said)
    return {"key": r["key"], "project": r["project"], "ref": r["ref"], "title": r["title"], "count": r["count"],
            "did": said, "persona": persona, "href": r["href"], "project_title": r.get("project_title")}


def _fail(rep: Any, r: dict[str, Any], why: str) -> dict[str, Any]:
    try:
        rep.failed(r["key"], why)
    except KeyError:
        pass
    return {"key": r["key"], "project": r["project"], "ref": r["ref"], "why": why[:400], "href": r["href"]}


def _one_project(project: Any, rows: list[dict[str, Any]], who: dict[str, Any], rep: Any) -> None:
    """One project's items, cards first; one ``decisions_applied`` record there for what was done and left."""
    done, left = who["applied"], who["left"]
    mark = (len(done), len(left))
    try:
        for run, source in ((_cards, "card"), (_actions, "action"), (_repo, "repo")):
            run(project, [r for r in rows if r["source"] == source], who, rep)
    finally:     # a cancel stops between two items: what is done here is still recorded here
        mine, theirs = done[mark[0]:], left[mark[1]:]
        if (mine or theirs) and project.pid != who["home"]:   # Rihmasto's own: the batch's record says it
            project.log("decisions_applied", {"batch": who["batch"], "person": who["person"],
                                              "persona": who["persona"], "applied": [d["ref"] for d in mine],
                                              "left": [x["ref"] for x in theirs]})


def _run(take: list[tuple[Any, dict[str, Any]]], who: dict[str, Any], rep: Any) -> str:
    """Each project's items in turn; how the batch ended (done, or cancelled by a person between two items)."""
    from kernel.progress import Cancelled

    by_project: dict[str, tuple[Any, list[dict[str, Any]]]] = {}
    for p, r in take:
        by_project.setdefault(p.pid, (p, []))[1].append(r)
    try:
        for p, rows in by_project.values():
            _one_project(p, rows, who, rep)
    except Cancelled:     # a person stopped it: what is done stays done and recorded, the rest is held back
        seen = {x["key"] for x in who["applied"] + who["left"]}
        who["left"] += [_said_of(r["key"], "cancelled before it started") for _, r in take if r["key"] not in seen]
        return "cancelled"
    return "done"


def apply(factory: Any, *, person: str, persona: str, sign: Signer, project: str | None = None,
          keys: Iterable[str] | None = None, skip: Iterable[str] = (), progress: Any = None) -> dict[str, Any]:
    """Apply Rihma's proposals (all of them, those of one ``project``, or the ``keys`` named, less ``skip``), signed
    by ``person``; ``sign(pid, deciders)`` names the persona that signs an item, or refuses it. Returns the batch's
    id, what was applied (with what each did and where), what was left with why, and one sentence."""
    from kernel import progress as kprogress
    from kernel.learn import factory_project

    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a decision is applied by a named person")
    take, left = _chosen(factory, project, keys, skip)
    if not take:
        raise ValueError("nothing to apply: " + ("; ".join(f"{x['key']}: {x['why']}" for x in left[:5])
                                                 or "Rihma has no proposal here now"))
    applied: list[dict[str, Any]] = []
    who = {"person": person.strip(), "persona": persona, "sign": sign, "batch": _batch_id(factory),
           "applied": applied, "left": left, "home": factory_project(factory).pid}
    rep = progress if progress is not None else kprogress.SILENT
    _plan(rep, take)
    end = _run(take, who, rep)
    factory_project(factory).log("decisions_applied", {
        "batch": who["batch"], "person": who["person"], "persona": persona,
        "projects": sorted({p.pid for p, _ in take}),
        "applied": [a["key"] for a in applied], "decisions": sum(a["count"] for a in applied),
        "left": [x["key"] for x in left], "ended": end})
    rep.finish(end if end == "cancelled" else "done" if applied or not left else "failed",
               result={"applied": len(applied), "left": len(left), "batch": who["batch"]})
    return {"batch": who["batch"], "applied": applied, "left": left, "said": said(applied, left), "ended": end}


def said(applied: list[dict[str, Any]], left: list[dict[str, Any]]) -> str:
    n = sum(a["count"] for a in applied)
    per: dict[str, int] = {}
    for a in applied:      # the count per project, the largest first (FR-ASK1-AC-32)
        title = str(a.get("project_title") or a["project"])
        per[title] = per.get(title, 0) + a["count"]
    each = ", ".join(f"{t} {c}" for t, c in sorted(per.items(), key=lambda x: (-x[1], x[0]))[:6])
    head = (f"{n} decision{'s' if n != 1 else ''} settled in {len(per)} project{'s' if len(per) != 1 else ''}"
            f"{f' ({each})' if each else ''}, each signed and recorded where it lives")
    if left:
        head += f"; {len(left)} left ({left[0]['ref']}: {left[0]['why']})"
    return head + "."


__all__ = ["NOT_OFFERED", "apply", "said"]
