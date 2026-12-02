"""What happened, in one shape (F6): every run and every recorded act, read the same way by every timeline.

The records stay as they were written. This module reads a ledger record and answers, without rewriting history,
in the one shape the trace, the swarm's lanes, the automations' run timeline, the health trend and the signals'
operations source all read:

- ``who``: who acted (kernel/devtrace.py ``actor``): a person with their persona, Rihma in a role, an agent with
  its harness and operator, an **automation** (with the person whose rights it ran with as its operator), or the
  system;
- ``kind``, ``project`` and ``part`` (a part of the project, kernel/project_parts.py, when the record names one);
- ``machine``: where it ran, when the record says (an automation's run and a check's run record it from now on;
  older records say nothing, and nothing is guessed);
- ``started`` and ``ended``: a run's span (its recorded start, or its seconds counted back from when it was
  recorded); an act that is no run starts and ends at once;
- ``outcome``: one of OUTCOMES for a run (an automation's run, a check, a builder round, a gate, a release, a
  probe), None for an act that is no run;
- ``refs``: the ids it names (automation, run, check, cause, card, task, incident, feedback, commit...), so one
  thing can be followed across records. ``follow`` goes from a report (``FB-0001``) to the commit that fixed it,
  and on to the CI run and the release of that commit.

An automation's run (``automation_ran``) carries its run id (``AU-003-12``: the automation and its run's number)
and the ledger range it wrote (``wrote``): ``written`` reads those records back. A run recorded before run ids has
neither, and none of its neighbours' records are claimed for it.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from kernel.devboard import _d

OUTCOMES = ("ok", "failed", "look", "refused", "not_measured", "nothing", "would", "escalated")
# A verdict as a run's outcome: a check's, a gate's, a suite's, or the verdict an automation's action reported.
VERDICT = {"passed": "ok", "pass": "ok", "ok": "ok", "merged": "ok", "done": "ok", "success": "ok",
           "failed": "failed", "fail": "failed", "rejected": "failed", "error": "failed", "failure": "failed",
           "not measured": "not_measured", "not_measured": "not_measured", "escalated": "escalated"}
# What an automation's action said it did (kernel/automations_actions.py).
SAID = {"done": "ok", "ok": "ok", "delivered": "ok", "failed": "failed", "error": "failed", "refused": "refused",
        "nothing": "nothing", "would": "would"}
VERDICT_KINDS = ("check_ran", "gate", "automation_suite", "console_ran")
# Records that are a run's end by their kind alone.
ENDED = {"release_done": "ok", "release_failed": "failed", "probe_failed": "failed", "upstream_sync_failed": "failed",
         "apparatus_failure": "failed", "runner_refused": "refused", "confidential_refused": "refused",
         "infra_check_failed": "failed", "watch_check_failed": "failed"}
REF_KEYS = ("run", "automation", "check", "cause", "card", "task", "change", "question", "assumption", "decision",
            "requirement", "criterion", "incident", "signal", "source", "feedback", "release", "environment",
            "branch", "subscription", "suggestion", "comment", "event_seq", "commit", "head", "base", "revision",
            "before", "id")
COMMIT_KEYS = ("commit", "head", "base", "revision", "before")
# An ``id`` names what it is by its prefix; the longer prefixes first.
PREFIXES = (("AU-", "automation"), ("FB-", "feedback"), ("SRC-", "source"), ("I-", "incident"), ("C-", "card"),
            ("T-", "task"), ("Q-", "question"), ("A-", "assumption"), ("D-", "decision"), ("S-", "signal"))
MIN_COMMIT = 7                # a commit is matched by a prefix of at least this many characters
FACTORY = "_factory"


# -- one record ------------------------------------------------------------------------------------------------------

def outcome_of(kind: str, pl: dict[str, Any]) -> str | None:
    """How a run ended, as one of OUTCOMES; None for a record that is no run."""
    if kind in ENDED:
        return ENDED[kind]
    if kind == "automation_ran":
        said = SAID.get(str(pl.get("outcome") or "").lower())
        return VERDICT.get(str(pl.get("verdict") or "").lower(), said) if said == "ok" else said
    if kind == "cell_ran":
        if pl.get("escalated"):
            return "escalated"
        failed = pl.get("bucket") == "apparatus_failure" or pl.get("code") not in (0, None)
        return "failed" if failed else "ok"
    if kind == "check_ran":        # by its cause, as Health reads it: a setup gap or a value to look at never failed
        from kernel.health_causes import run_outcome

        return run_outcome(pl)
    if kind in VERDICT_KINDS:
        return VERDICT.get(str(pl.get("verdict") or "").lower())
    return None


def _scalar(value: Any) -> bool:
    return isinstance(value, (str, int)) and not isinstance(value, bool) and value != "" and len(str(value)) <= 120


def _named(key: str, value: Any) -> str:
    if key != "id":
        return key
    return next((name for prefix, name in PREFIXES if str(value).startswith(prefix)), "id")


def refs_of(kind: str, pl: dict[str, Any]) -> dict[str, Any]:
    """The ids a record names, under what they are; an automation's run also its ``wrote`` range."""
    out: dict[str, Any] = {}
    for key, value in [*pl.items(), *_d(pl.get("refs")).items()]:
        if key in REF_KEYS and _scalar(value):
            out.setdefault(_named(key, value), value)
    via = str(pl.get("via") or "")
    if via.startswith("automation "):
        out.setdefault("automation", via.split(" ", 1)[1].strip())
    if kind == "automation_ran" and _scalar(pl.get("id")):
        out["automation"] = pl["id"]
    if isinstance(pl.get("wrote"), dict):
        out["wrote"] = dict(pl["wrote"])
    return out


def span_of(at: Any, pl: dict[str, Any]) -> tuple[str | None, str | None]:
    """(started, ended) of a record: ended when it was recorded; started as recorded, or its seconds counted back."""
    ended = str(at) if at else None
    if isinstance(pl.get("started"), str) and pl["started"]:
        return pl["started"], ended
    seconds = pl.get("seconds")
    if not ended or isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or seconds <= 0:
        return ended, ended
    try:
        start = dt.datetime.fromisoformat(ended.replace("Z", "+00:00")) - dt.timedelta(seconds=float(seconds))
    except ValueError:
        return ended, ended
    return start.replace(microsecond=0).isoformat().replace("+00:00", "Z"), ended


def normalise(record: Any, ledger: str | None = None) -> dict[str, Any] | None:
    """One ledger record in the one shape; None for a line that is no record. ``ledger`` is the project whose
    ledger it is in (the factory's own when None)."""
    from kernel.devtrace import actor, line

    event = _d(_d(record).get("event"))
    kind = str(event.get("kind") or "")
    if not kind:
        return None
    pl = _d(event.get("payload"))
    where = ledger or FACTORY
    project = pl.get("project") if where.startswith("_") else where
    started, ended = span_of(event.get("at"), pl)
    return {"id": f"{where}:L-{_d(record).get('seq')}", "ledger": where, "seq": _d(record).get("seq"), "kind": kind,
            "who": actor(kind, pl), "project": project if isinstance(project, str) and project else None,
            "part": pl.get("part") if isinstance(pl.get("part"), str) else None,
            "machine": pl.get("machine") if isinstance(pl.get("machine"), str) else None,
            "started": started, "ended": ended, "outcome": outcome_of(kind, pl), "refs": refs_of(kind, pl),
            "what": line(kind, pl)}


# -- many records ----------------------------------------------------------------------------------------------------

def _wanted(ev: dict[str, Any], since: str | None, kinds: tuple[str, ...] | None, runs_only: bool) -> bool:
    return ((not since or str(ev.get("ended") or "") > since) and (not kinds or ev["kind"] in kinds)
            and (not runs_only or ev["outcome"] is not None))


def events(project: Any, *, since: str | None = None, kinds: tuple[str, ...] | None = None,
           runs_only: bool = False) -> list[dict[str, Any]]:
    """A project's records in the one shape, oldest first (``since`` an ISO time; ``runs_only``: runs alone)."""
    out = []
    for record in project.ledger().records():
        ev = normalise(record, project.pid)
        if ev is not None and _wanted(ev, since, kinds, runs_only):
            out.append(ev)
    return out


def _copy(ev: dict[str, Any]) -> bool:
    """An automation's run on a project is recorded in the factory's ledger and in the project's: the project's is
    kept, as kernel/heal_wiring.py keeps it."""
    return ev["ledger"].startswith("_") and ev["kind"] == "automation_ran" and bool(ev["project"])


def across(factory: Any, *, since: str | None = None, kinds: tuple[str, ...] | None = None,
           runs_only: bool = False) -> list[dict[str, Any]]:
    """Every project's records and the factory's own in the one shape, each run once, oldest first."""
    from kernel.learn import factory_project

    projects = {p.pid: p for p in factory.projects()}
    home = factory_project(factory, create=False)
    if home is not None:
        projects.setdefault(home.pid, home)
    out = []
    for project in projects.values():
        try:
            found = events(project, since=since, kinds=kinds, runs_only=runs_only)
        except (OSError, ValueError):
            continue                       # an unreadable ledger is left out, never stops the others
        out += [ev for ev in found if not _copy(ev)]
    return sorted(out, key=lambda ev: (str(ev.get("ended") or ""), ev["id"]))


def written(factory: Any, run: dict[str, Any]) -> list[dict[str, Any]]:
    """The records an automation's run wrote, from the range it recorded; none for a run without one."""
    from kernel.learn import factory_project

    wrote = _d(_d(run.get("refs")).get("wrote"))
    pid, lo, hi = wrote.get("project"), wrote.get("from_seq"), wrote.get("to_seq")
    if not isinstance(pid, str) or not isinstance(lo, int) or not isinstance(hi, int):
        return []
    project = factory_project(factory, create=False) if pid.startswith("_") else factory.project(pid)
    if project is None:
        return []
    keep = [r for r in project.ledger().records() if isinstance(r, dict) and lo <= int(r.get("seq", -1)) <= hi]
    return [ev for r in keep if (ev := normalise(r, project.pid)) is not None]


def _commit(value: str, wanted: str) -> bool:
    short = min(len(value), len(wanted))
    return short >= MIN_COMMIT and value[:short].lower() == wanted[:short].lower()


def names(ev: dict[str, Any], wanted: set[str]) -> bool:
    """Whether an event names any of ``wanted``: an id exactly, a commit by a prefix of seven or more."""
    for key, value in ev["refs"].items():
        if not _scalar(value):
            continue
        text = str(value)
        if text in wanted or (key in COMMIT_KEYS and any(_commit(text, w) for w in wanted)):
            return True
    return False


def follow(factory: Any, ref: str, *, hops: int = 2) -> list[dict[str, Any]]:
    """Everything recorded about ``ref`` (a report, a card, a run, a commit), oldest first, following the commits
    and runs those records name for ``hops`` steps: a report's fix names its commit, and the CI run and the release
    of that commit are found from it."""
    every, wanted, found = across(factory), {str(ref).strip()}, {}
    for _ in range(max(0, hops) + 1):
        new = [ev for ev in every if ev["id"] not in found and names(ev, wanted)]
        if not new:
            break
        found.update({ev["id"]: ev for ev in new})
        wanted |= {str(v) for ev in new for k, v in ev["refs"].items() if k in (*COMMIT_KEYS, "run") and _scalar(v)}
    return sorted(found.values(), key=lambda ev: (str(ev.get("ended") or ""), ev["id"]))


# -- recording a run -------------------------------------------------------------------------------------------------

def this_machine() -> str:
    """The name of the machine this runs on (kernel/reach.py), recorded with each run."""
    from kernel.reach import this_machine as here

    return here()


def runs_so_far(factory: Any, aid: str) -> int:
    """How many runs an automation has recorded in the factory's ledger: where its run numbers go on from, once,
    for an automation that ran before run ids."""
    from kernel.learn import factory_project

    home = factory_project(factory, create=False)
    if home is None:
        return 0
    return sum(1 for r in home.ledger().of_kind("automation_ran") if _d(_d(r["event"]).get("payload")).get("id") == aid)


@contextmanager
def watching(factory: Any, pid: str | None) -> Iterator[dict[str, Any]]:
    """Around one run: when it started and the range of the ledger it wrote (the project's it ran on, else the
    factory's own), filled in when the run ends as ``started`` and ``wrote`` (None when it wrote nothing)."""
    from kernel.learn import factory_project

    project = factory.project(pid) if pid else factory_project(factory)
    before = len(project.ledger().records())
    span: dict[str, Any] = {"started": factory.clock.stamp()}
    try:
        yield span
    finally:
        after = len(project.ledger().records())
        span["wrote"] = ({"project": project.pid, "from_seq": before, "to_seq": after - 1} if after > before
                         else None)


__all__ = ["OUTCOMES", "across", "events", "follow", "names", "normalise", "outcome_of", "refs_of", "runs_so_far",
           "span_of", "this_machine", "watching", "written"]
