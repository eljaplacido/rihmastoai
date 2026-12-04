"""The AI architect's question "Do agent runs converge, or keep going round?" (FR-INS2-AC-8; kernel/insights_lens.py).

Read from the same gate events Insights' QA figures count (kernel/insights/qa.py, 30 days): per task the highest round
it reached, how many passed in the first round, how many needed 3 or more rounds, the rounds where the verifier and the
tests disagreed and the flaky reruns. With no gate event in the window it says not measured, with how to measure it:
never 0. Each task that needed 2 or more rounds is a row, worst first, opening its task. The action is agent
operations' own fix for retries when a fixes provider offers one, else agent operations. Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel.work_structures import plural

ASK = "Do agent runs converge, or keep going round?"
MANY = 3        # as kernel/agentops_optimise.py MANY_ROUNDS: three rounds or more is going round
WINDOW = "30d"
IMPACT = "every round after the first spends the tokens again"


def _lens() -> Any:
    from kernel import insights_lens

    return insights_lens


def rounds(factory: Any, pid: str | None, window: str = WINDOW) -> dict[str, Any]:
    """The gate's rounds in the window: ``tasks`` {(pid, task): rounds}, ``first`` tasks passed in round 0,
    ``disagree`` rounds where the tests and the verifier differed, ``reruns``, ``why`` per task, ``titles``."""
    from kernel.insights import qa
    from kernel.insights.base import Scope

    scope = Scope(factory, pid=pid, window=window)
    gates = qa._gates(scope)
    tasks = qa._rounds(gates)
    first = {(g["project"].pid, g["task"]) for g in gates if g["round"] == 0 and g["verdict"] == "passed"}
    pair = ("passed", "failed")
    why: dict[tuple, set[str]] = {}
    disagree = 0
    for g in gates:
        s = g["signals"]
        if s.get("tests") in pair and s.get("verifier") in pair and s["tests"] != s["verifier"]:
            disagree += 1
            why.setdefault((g["project"].pid, g["task"]), set()).add("the verifier disagreed with the tests")
    reruns = 0
    for p, _, pl, _ in scope.events("reflex_retry"):
        reruns += 1
        why.setdefault((p.pid, pl.get("task")), set()).add("a flaky rerun")
    return {"gates": len(gates), "tasks": tasks, "first": first & set(tasks), "disagree": disagree,
            "reruns": reruns, "why": why, "titles": {p.pid: scope.title(p) for p in scope.projects}}


def _action(ctx: Any) -> dict[str, Any]:
    L = _lens()
    fix = next((f for f in ctx.fixes if "retr" in f["id"] or f.get("cause") == "retries"), None)
    if fix and (ctx.pid is None or ctx.pid in fix["projects"]):
        return L._fix_action(fix)
    return L._link(f"#/p/{ctx.pid}/agentops" if ctx.pid else "#/agentops", "Open agent operations")


def q_converge(ctx: Any) -> dict[str, Any]:
    """Whether agent runs pass their gate in the first round, by rule from the gate events (30 days)."""
    from kernel.insights.qa import HOW_GATE

    L = _lens()
    r = rounds(ctx.factory, ctx.pid)
    if not r["tasks"]:
        return L._q("converge", ASK, "Not measured: no build ran through Rihmasto's gate in 30 days (an adopted "
                    f"project's own CI is not counted here). To measure it: {HOW_GATE}.", state="not_measured",
                    impact=IMPACT, action=L._link(f"#/p/{ctx.pid}/agentops" if ctx.pid else "#/agentops",
                                                  "Open agent operations"))
    n, first = len(r["tasks"]), len(r["first"])
    many = sorted(((v, k) for k, v in r["tasks"].items() if v >= MANY), key=lambda x: (-x[0], x[1]))
    rows = [L._row(f"{r['titles'].get(pid, pid)} {task}", plural(v, "round"), state="look" if v >= MANY else "gap",
                   why="; ".join(sorted(r["why"].get((pid, task), ()))) or "passed after a retry",
                   href=f"#/p/{pid}/tasks/{task}", project=pid, task=task)
            for (pid, task), v in sorted(r["tasks"].items(), key=lambda kv: (-kv[1], kv[0])) if v >= 2]
    said = f"{first} of {plural(n, 'task')} passed the gate in the first round"
    if many:
        most, (pid, task) = many[0]
        title = r["titles"].get(pid, pid)
        said += f"; {len(many)} needed {MANY} or more rounds (most: {task} of {title}, {most} rounds)"
    else:
        said += f"; none needed {MANY} or more rounds"
    said += f"; the verifier disagreed with the tests in {plural(r['disagree'], 'round')}; " \
            f"{plural(r['reruns'], 'flaky rerun')}."
    state = "ok" if not many and not r["disagree"] else "look"
    return L._q("converge", ASK, said, state=state, impact=IMPACT if state != "ok" else "",
                figure={"value": first, "of": n}, rows=rows, action=_action(ctx) if state != "ok" else None)


__all__ = ["ASK", "q_converge", "rounds"]
