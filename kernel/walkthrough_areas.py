"""The area tours (FR-WLK2-AC-1..3): a walkthrough per area of the cockpit, each stop read from the real state of the
project in scope, ending in the area's fix as a proposal (kernel/walkthrough.py, docs/guides/walkthroughs.md).

An ``AreaTour`` is a list of stops. Each stop says what the place shows for this project now (the counts, the worst
item and why, from the area's own reader or its scorecard cells), takes the person there (``navigate``: the route and
the control to highlight) and offers Next and Back. A stop whose state has a fix carries it as a proposal: the same
signed operation as the button there (kernel/assistant_ops.py ``OPS``), checked for the persona first, written only
when the person presses Confirm (cockpit/walkthrough_routes.py carries an ``act`` through the operation's own route).

The project in scope is the one the person named when starting the tour (its title in what they said), else the newest
project. With no project the tour says so and points to New project. The tours themselves are in
kernel/walkthrough_areas_more.py; each reads only.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from kernel import walkthrough as wk
from kernel import walkthrough_flows as wf
from kernel.ask_records import _title as title  # a project's title, else its id
from kernel.insights.lines import count as plural  # "3 items", "1 item"

Said = dict[str, Any]          # {text, route, control, proposal?}
Reader = Callable[[wk.Ctx, Any], Said]


def project_in_scope(ctx: wk.Ctx) -> Any:
    """The project the tour is about: the one named in what the person said first, else the newest one."""
    from kernel.learn import FACTORY_PID

    made = [p for p in ctx.factory.projects() if p.pid != FACTORY_PID and not p.pid.startswith("_")]
    if not made:
        return None
    pid = ctx.data.get("pid")
    if pid:
        return next((p for p in made if p.pid == pid), None)
    chosen = _named(ctx, made) or made[-1]
    ctx.data["pid"] = chosen.pid
    return chosen


def _named(ctx: wk.Ctx, made: list[Any]) -> Any:
    """The project whose title the person said, if any."""
    said = " ".join(str(m.get("text") or "") for m in ctx.w.get("messages") or [] if m.get("from") == "person").lower()
    return next((p for p in made if str(p.meta.get("title") or "").lower() in said and p.meta.get("title")), None)


def _cells(grid: dict[str, Any]) -> tuple[list[Any], list[Any]]:
    """The grid's cells that apply, and those that need a person, worst first."""
    from kernel.scorecard import STATES

    cells = [(k, c) for r in grid.get("rows") or [] for k, c in (r.get("cells") or {}).items()
             if c.get("state") != "na"]
    rank = list(STATES)
    bad = sorted((x for x in cells if x[1].get("state") in ("failing", "look", "gap")),
                 key=lambda x: rank.index(x[1]["state"]) if x[1]["state"] in rank else 99)
    return cells, bad


def _worst(cell: tuple[str, dict[str, Any]], labels: dict[str, str]) -> dict[str, Any]:
    from kernel.scorecard import STATES

    k, c = cell
    return {"key": k, "label": labels.get(k, k), "state": c["state"], "word": STATES[c["state"]]["word"],
            "why": c.get("why") or "", "fix": c.get("fix"), "href": c.get("evidence_href")}


def area_state(factory: Any, area: str, project: Any) -> dict[str, Any]:
    """The area's cells on the project (kernel/scorecard_kept.py): how many need a person, the worst with its why and
    fix, how many are not measured (never counted as failing)."""
    from kernel import scorecard_kept

    try:
        grid = scorecard_kept.recent(factory, area=area, project=project.pid)
    except (KeyError, ValueError, OSError) as exc:
        return {"measured": False, "why": str(exc), "cells": 0, "problems": 0, "not_measured": 0, "worst": None}
    labels = {c["key"]: c["label"] for c in grid.get("columns") or []}
    cells, bad = _cells(grid)
    worst = _worst(bad[0], labels) if bad else None
    fixable = next((c.get("fix") for _, c in bad if c.get("fix")), None)
    return {"measured": bool(cells), "cells": len(cells), "problems": len(bad), "worst": worst, "fix": fixable,
            "not_measured": sum(1 for _, c in cells if c.get("state") == "not_measured")}


def area_line(st: dict[str, Any], what: str) -> str:
    """The area's counts in one sentence: problems first, not measured said apart (never as failing)."""
    if not st["measured"]:
        return f"Nothing of {what} is measured on this project yet."
    nm = f"; {st['not_measured']} not measured yet" if st["not_measured"] else ""
    if not st["problems"] and st["not_measured"] >= st["cells"]:
        return f"None of the {plural(st['cells'], 'thing')} {what} checks is measured yet (not counted as failing)."
    if not st["problems"]:
        if not nm:
            return f"Every one of the {plural(st['cells'], 'thing')} {what} checks is fine."
        fine = st["cells"] - st["not_measured"]
        return f"{plural(fine, 'measured thing')} of {st['cells']} in {what} {'is' if fine == 1 else 'are'} fine{nm}."
    w = st["worst"]
    return (f"{plural(st['problems'], 'thing')} of {st['cells']} in {what} need you{nm}; the worst: {w['label']} "
            f"({w['word']}){': ' + w['why'][:160] if w['why'] else ''}.")


def act(factory: Any, project: Any, persona: str, op: str, args: dict[str, Any], label: str,
        lines: list[str]) -> tuple[dict[str, Any] | None, str]:
    """A proposal to Confirm in the tour: the operation, checked for the persona as Ask Rihma checks it; when it may
    not be offered, (None, whose act it is)."""
    from kernel import assistant_ops

    full = {"op": op, **args}
    why = assistant_ops.check(factory, project, persona, full)
    if why:
        return None, why
    return {"action": "act", "label": label, "lines": lines,
            "args": {"op": op, "args": args, "project": project.pid if project is not None else None}}, ""


def fix_stop(ctx: wk.Ctx, project: Any, area: str, what: str, route: str, control: str,
             fix_control: str = "fixes_apply") -> Said:
    """The last stop of an area tour: the area's first fix, proposed as Rihma's fix (apply_fixes, the same signed
    batch as "Rihma suggests"), or that nothing needs fixing."""
    st = area_state(ctx.factory, area, project)
    if not st.get("fix"):
        return {"text": f"Nothing in {what} has a fix Rihma can apply here now. " + area_line(st, what), "route": route,
                "control": control}
    from kernel import fixes_hub

    found = next((f for f in fixes_hub.suggest(ctx.factory, project) if f["id"] == st["fix"]), None)
    label = found["title"] if found else "Apply Rihma's fix"
    prop, why = act(ctx.factory, project, ctx.persona, "apply_fixes", {"fixes": [st["fix"]], "projects": [project.pid]},
                    label, [area_line(st, what), (found or {}).get("evidence", {}).get("said") or ""])
    text = f"The fix for {what}: {label}. Nothing is done until you press Confirm, signed with your name."
    if prop is None:
        text = f"The fix for {what} is {label}, but {why}."
    return {"text": text, "route": route, "control": fix_control, "proposal": prop}


class AreaTour(wf.Flow):
    """A tour of one area: ``stops`` are (step, reader); each reader says the stop from the project's real state."""

    stops: tuple[tuple[str, Reader], ...] = ()
    area = ""

    @property
    def steps(self) -> tuple[str, ...]:   # type: ignore[override]
        return (*(s for s, _ in self.stops), "done")

    @property
    def first(self) -> str:   # type: ignore[override]
        return self.stops[0][0]

    def untick(self, ctx: wk.Ctx, exclude: list[str]) -> None:
        ctx.say("There is no folder in this tour.")

    def __getattr__(self, name: str) -> Any:
        for prefix, make in (("ask_", self._ask), ("take_", self._take), ("done_", self._done)):
            step = name[len(prefix):] if name.startswith(prefix) else None
            if step and any(s == step for s, _ in type(self).stops):
                return lambda *a, _s=step, _m=make: _m(_s, *a)
        raise AttributeError(name)

    def _ask(self, step: str, ctx: wk.Ctx) -> dict[str, Any]:
        project = project_in_scope(ctx)
        n = [s for s, _ in self.stops].index(step) + 1
        last = n == len(self.stops)
        options = [{"id": "next", "label": "Finish" if last else "Next"}]
        if project is None:
            return ctx.say(f"{n} of {len(self.stops)}. There is no project yet: New project or Plug in an existing "
                           "project starts one, and this tour reads it then.", go="#/projects",
                           navigate={"route": "#/projects", "control": "new_project"}, options=options)
        said = dict(self.stops)[step](ctx, project)
        route = said["route"].replace("{pid}", project.pid)
        return ctx.say(f"{n} of {len(self.stops)}. {title(project)}: {said['text']}", go=route,
                       navigate={"route": route, "control": said.get("control")}, options=options,
                       proposal=said.get("proposal"))

    def _take(self, step: str, ctx: wk.Ctx, reply: dict[str, Any]) -> str | None:
        names = [s for s, _ in self.stops]
        if wf.pick(ctx, reply, wk.offered(ctx.w)) == "next" or wf.yes_no(reply.get("text")):
            i = names.index(step)
            return names[i + 1] if i + 1 < len(names) else "done"
        if reply.get("text"):
            ctx.say("Nothing is done until you press Confirm on the proposal, signed with your name. Next goes on.")
        return None

    def _done(self, step: str, ctx: wk.Ctx, prop: dict[str, Any], result: dict[str, Any]) -> str:
        said = result.get("said") or result.get("summary") or "done"
        ctx.say(f"Done, signed with your name: {str(said)[:300]}")
        names = [s for s, _ in self.stops]
        i = names.index(step)
        return names[i + 1] if i + 1 < len(names) else "done"

    def ask_done(self, ctx: wk.Ctx) -> dict[str, Any]:
        from kernel.walkthrough_areas_more import FLOWS

        others = ", ".join(f.label for n, f in FLOWS.items() if n != self.name)
        return ctx.say(f"That is the tour “{self.label}”. The other area tours: {others}; ask Rihma for any "
                       "of them.", final=True)


__all__ = ["AreaTour", "act", "area_line", "area_state", "fix_stop", "project_in_scope"]
