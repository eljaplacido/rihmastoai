"""Health's checks run again as one job, followed on Jobs item by item (FR-HLT2).

Health ran checks one at a time from the browser: Enable & run recommended and Run all checks now looped one request
per check, a cause's row had no Run again, and none of it appeared on Jobs, so nothing could be followed or stopped.
Here a batch of (project, check) pairs runs inside the cockpit and reports through a progress reporter
(kernel/progress.py), so Jobs lists it (kernel/batch_jobs.py kind ``checks``):

- ``pairs_for(factory, cause=, failing=, projects=, checks=, pairs=)``: which checks: a cause's members on Health's
  cause board, every check not ok, each project's enabled checks (of the kinds named), or the pairs given; enabled
  ones only, archived projects left out, deduplicated, at most ``MAX_PAIRS``;
- ``enable_ready(...)``: first, when asked, the kinds recommended for each project's type that can be enabled as they
  are, as Enable & run recommended did (every day, nothing on a failure), signed;
- ``authorise(...)``: before anything runs, the signer is a person in a persona; each project is signed on and each
  check's rule asked. A project where the signer does not hold the persona (access enforced), or a check that persona
  may not run (a test suite runs the project's own code), is not run: its item fails with the kernel's words and the
  others run. When nothing at all may run, the batch is refused before it starts;
- ``run(...)``: one progress group per project, one step per check; each step runs the check (``via="batch"``) and
  says its verdict and cause in words; a check already running is skipped with why; a person's Stop is honoured
  between two checks. It ends with one ``checks_batch_ran`` record on the factory's ledger: the batch, how many ran,
  passed, failed, were not measured, refused or skipped, the cause, the projects, who and how it ended.
"""

from __future__ import annotations

from typing import Any

KIND = "checks"
RECORD = "checks_batch_ran"
MAX_PAIRS = 200
OUTCOMES = ("passed", "failed", "not_measured", "refused", "skipped")


class BatchRefused(ValueError):
    """A batch with nothing to run, or one asked of something that is not there (400)."""


def _project(factory: Any, pid: str) -> Any:
    try:
        return factory.project(pid)
    except KeyError:
        raise BatchRefused(f"no project {pid}") from None


def _live(factory: Any, pids: list[str] | None) -> list[Any]:
    if pids:
        return [_project(factory, p) for p in pids]
    return [p for p in factory.projects() if not p.pid.startswith("_")]


def _from_board(factory: Any, cause: str | None, failing: bool, pids: list[str] | None) -> list[tuple[str, str]]:
    from kernel import health_causes
    from kernel.checks import store as cstore

    out = []
    for g in health_causes.board(factory):
        if (cause and g["id"] != cause) or (failing and g["realness"] == "noise"):
            continue
        for m in g["projects"]:
            if (not pids or m["project"] in pids) and m["check"] in cstore.enabled(_project(factory, m["project"])):
                out.append((m["project"], m["check"]))
    return out


def _enabled(factory: Any, projects: list[str] | None, checks: list[str] | None) -> list[tuple[str, str]]:
    """Each project's enabled checks, of the kinds (or keys) named when any are."""
    from kernel.checks import store as cstore

    named = list(checks or [])
    kinds = {str(k).split(":")[0] for k in named}
    return [(p.pid, k) for p in _live(factory, projects) for k in sorted(cstore.enabled(p))
            if not kinds or k.split(":")[0] in kinds or k in named]


def pairs_for(factory: Any, *, cause: str | None = None, failing: bool = False, projects: list[str] | None = None,
              checks: list[str] | None = None, pairs: list[Any] | None = None) -> list[tuple[str, str]]:
    """The (project, check) pairs a batch runs, in order, deduplicated and capped."""
    from kernel.checks import store as cstore

    if pairs:
        found = [(str(p[0]), str(p[1])) for p in pairs if isinstance(p, (list, tuple)) and len(p) == 2]
    elif cause or failing:
        found = _from_board(factory, cause, failing, projects)
    else:
        found = _enabled(factory, projects, checks)
    out: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for pid, key in found:
        project = _project(factory, pid)
        if (pid, key) in seen or project.meta.get("archived") or key not in cstore.enabled(project):
            continue
        seen.add((pid, key))
        out.append((pid, key))
    return out[:MAX_PAIRS]


def enable_ready(factory: Any, pids: list[str], *, person: str, persona: str) -> dict[str, list[str]]:
    """The recommended kinds that can be enabled as they are, enabled on each project (every day), signed."""
    from kernel.canon import DecisionRefused
    from kernel.checks import store as cstore
    from kernel.checks.recommend import for_project

    done, refused = [], []
    for project in _live(factory, pids):
        try:
            cstore.sign_on(project, person, persona)        # with access enforced, held on the project first
        except (DecisionRefused, ValueError) as exc:
            refused.append(f"{project.pid}: {exc}")
            continue
        for kind in for_project(project, cstore.enabled(project))["ready"]:
            try:
                cstore.enable(project, kind, person=person, persona=persona, config={}, every="1d", on_fail=[])
                done.append(f"{project.pid}/{kind}")
            except (DecisionRefused, ValueError) as exc:
                refused.append(f"{project.pid}/{kind}: {exc}")
    return {"enabled": done, "refused": refused}


def authorise(factory: Any, pairs: list[tuple[str, str]], person: str, persona: str) -> dict[tuple[str, str], str]:
    """Each pair the signer may not run, with why (its item fails, the others run), found before anything runs;
    refused as a whole when nothing may run."""
    from kernel.canon import DecisionRefused
    from kernel.checks import store as cstore
    from kernel.people import PERSONAS, is_person

    if not is_person(person) or persona not in PERSONAS:
        raise cstore.ChecksRefused(f"{person!r} as {persona!r}: checks are run by a named person in a persona")
    if not pairs:
        raise BatchRefused("no enabled check fits: nothing to run")
    held: dict[str, str | None] = {}
    for pid in dict.fromkeys(p for p, _ in pairs):
        try:
            cstore.sign_on(_project(factory, pid), person, persona)
            held[pid] = None
        except (DecisionRefused, ValueError) as exc:
            held[pid] = str(exc)
    refused = {}
    for pid, key in pairs:
        try:
            if held[pid]:
                raise DecisionRefused(held[pid])
            cstore.may(_project(factory, pid), key, person, persona)
        except (DecisionRefused, ValueError) as exc:
            refused[(pid, key)] = str(exc)
    if len(refused) == len(pairs):
        raise cstore.ChecksRefused("none of these checks is yours to run: " + next(iter(refused.values())))
    return refused


def sid_of(pid: str, key: str) -> str:
    return f"{pid}|{key}"


def plan(factory: Any, rep: Any, pairs: list[tuple[str, str]]) -> None:
    """One group per project, one step per check, each linking to its Explain."""
    from kernel import progress as kprogress
    from kernel.checks import catalogue

    cat = catalogue()
    groups: dict[str, list[dict[str, Any]]] = {}
    for pid, key in pairs:
        known = cat.get(key.split(":")[0])
        groups.setdefault(pid, []).append(kprogress.step(sid_of(pid, key), f"{known.label if known else key} ({key})"))
    rep.plan([kprogress.group(pid, str(_project(factory, pid).meta.get("title") or pid), steps)
              for pid, steps in groups.items()])
    rep.links = {sid_of(p, k): f"#/p/{p}/checks?explain={k}" for p, k in pairs}


def said(row: dict[str, Any], project: Any = None) -> tuple[str, str]:
    """A run's outcome key and its words: 'passed', 'failed: <cause>', 'not measured: <why>'."""
    from kernel import health_causes, health_timeline

    state = health_timeline.state_of(project, row)
    cause = health_causes.of(row.get("cause"))
    words = cause.title if cause else str(row.get("summary") or "")[:160]
    if state == "passed":
        return "passed", "passed" + (f" ({words})" if cause else "")
    if state == "not_measured":
        return "not_measured", f"not measured: {words}"
    return "failed", f"{'failed' if state == 'real' else 'needs a look'}: {words}"


def _one(factory: Any, rep: Any, pid: str, key: str, refused: dict[tuple[str, str], str], who: tuple[str, str],
         tally: dict[str, Any]) -> None:
    from kernel.checks import store as cstore

    sid, project = sid_of(pid, key), _project(factory, pid)
    rep.start(sid, f"Running {key} on {project.meta.get('title') or pid}")
    if (pid, key) in refused:
        rep.failed(sid, refused[(pid, key)])
        tally["refused"] += 1
        tally["left"].append(f"{pid}/{key}: {refused[(pid, key)]}"[:300])
        return
    try:
        row = cstore.run(project, key, person=who[0], persona=who[1], via="batch")
    except (cstore.ChecksRefused, ValueError) as exc:
        skipped = isinstance(exc, cstore.ChecksRefused)
        (rep.skip if skipped else rep.failed)(sid, str(exc))
        tally["skipped" if skipped else "refused"] += 1
        tally["left"].append(f"{pid}/{key}: {exc}"[:300])
        return
    outcome, words = said(row, project)
    tally[outcome] += 1
    tally["items"].append(f"{pid}/{key}")
    rep.done(sid, counts={outcome: 1}, said=words)


def run(factory: Any, pairs: list[tuple[str, str]], *, person: str, persona: str, progress: Any,
        refused: dict[tuple[str, str], str] | None = None, cause: str | None = None) -> dict[str, Any]:
    """Run the pairs one after another, as planned on ``progress``; one ``checks_batch_ran`` record at the end."""
    from kernel import batch_jobs
    from kernel import progress as kprogress
    from kernel.learn import factory_project

    home = factory_project(factory)
    bid = batch_jobs.batch_id(kprogress.key_for(home, KIND))
    tally: dict[str, Any] = {k: 0 for k in OUTCOMES} | {"items": [], "left": []}
    ended = "done"
    try:
        for pid, key in pairs:
            progress.check()                 # a person's Stop on Jobs, honoured between two checks
            _one(factory, progress, pid, key, refused or {}, (person, persona), tally)
    except kprogress.Cancelled:
        ended = "cancelled"
    counts = {k: tally[k] for k in OUTCOMES}
    out = {"batch": bid, "n": len(pairs), "ran": len(tally["items"]), "outcomes": counts, "cause": cause,
           "ended": ended, "projects": sorted({p for p, _ in pairs}), "failed": counts["failed"],
           "items": tally["items"], "left": tally["left"]}
    home.log(RECORD, {**out, "person": person, "persona": persona})
    progress.finish("cancelled" if ended == "cancelled" else "done", "stopped by a person" if ended == "cancelled"
                    else "", result=out)
    return out


def summary(pairs: list[tuple[str, str]]) -> str:
    """'Running 4 checks again on 2 projects'."""
    n, m = len(pairs), len({p for p, _ in pairs})
    return f"Running {n} check{'s' if n != 1 else ''} again on {m} project{'s' if m != 1 else ''}"


__all__ = ["BatchRefused", "KIND", "MAX_PAIRS", "RECORD", "authorise", "enable_ready", "pairs_for", "plan", "run",
           "said", "sid_of", "summary"]
