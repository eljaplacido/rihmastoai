"""Fixes and batch apply (F2, FR-FIX1): what Rihma suggests to fix, in one shape for every area, and one signed way
to apply it to one project or to many.

The owner (2026-11-30): set-up is led from the chat, and a suggestion that fits twenty projects is confirmed once,
not twenty times. Each area of the cockpit (Health, Automations, the Square's signals, the agent swarm, Insights)
knows what is missing or failing in its own records; it says so as **fixes** through a provider registered here,
and nothing else in the kernel has to learn its words:

- a ``Fix`` names its area and kind, what it is in words (``title``), the evidence with its numbers (``evidence``:
  ``said``, ``count``, ``href`` to where it shows), a priority (P1 a real failure, P2 a gap that hides one, P3 an
  improvement), the cockpit operation that fixes it (``op``, one of kernel/assistant_ops.py ``OPS``) with its
  arguments per project (``args``), the projects it fits (``projects``), what it writes there (``writes``: files
  and folders, for the confirmation to list), whether it is ``critical``, the ``cause`` it removes (two fixes of
  the same cause on the same project are one: kernel/fixes_hub.py keeps the first in rank) and, when a person may
  say "not here", the operation that dismisses it on one project (``dismiss``, kernel/fixes_dismiss.py);
- ``register(area, provider)`` adds an area's provider: ``provider(factory, project)`` yields the area's fixes,
  for one project or (``project`` None) for every project; a provider that fails is noted and never hides the
  others' fixes;
- ``apply(...)`` applies fixes: one signature for the batch, each project's operation run as a click on its own
  route would run it (``run``, given by the cockpit, checks the person's rights on that project again), one ledger
  record per project applied (``fix_applied``) and one for the batch on the factory's own ledger
  (``fixes_applied``). A person may leave any item out (``skip``); a refused item is said and does not stop the
  others; a critical fix is never applied in a batch (the rule of kernel/action_gate.py ``decide_many``): it is
  applied on its own, one project at a time. Each item is a step of a live progress (kernel/progress.py); a
  ``guard`` (the cockpit's write lock) is held around each item, never across the batch, so a batch that runs in
  the background never holds up another write for long.

Nothing here decides what to fix: the providers say, a person confirms.
"""

from __future__ import annotations

import contextlib
import re
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import PERSONAS, is_person

PRIORITIES = ("P1", "P2", "P3")
PRIORITY_WORDS = {"P1": "a real failure", "P2": "a gap that hides one", "P3": "an improvement"}
_ID = re.compile(r"[a-z0-9][a-z0-9_.:-]{0,80}\Z")
_PID = re.compile(r"[a-z0-9_][a-z0-9-]{0,80}\Z")
CRITICAL_ALONE = "a critical fix is applied on its own, one project at a time, never in a batch"
LEFT_OUT = "left out by the person"
BATCH_OPS = ("apply_fixes", "dismiss_fixes")       # a batch of fixes is never one item of another batch


class FixRefused(Exception):
    """One project's operation was refused (no right there, archived, not found): said, the batch goes on."""


@dataclass
class Fix:
    """One suggested fix: what it is, why (with numbers), how it is done, and where it fits."""

    id: str
    area: str
    kind: str
    title: str
    op: str
    projects: list[str]
    args: dict[str, dict[str, Any]] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)
    priority: str = "P2"
    critical: bool = False
    cause: str = ""
    writes: dict[str, list[str]] = field(default_factory=dict)
    dismiss: str = ""

    def __post_init__(self) -> None:
        if not _ID.match(str(self.id)):
            raise ValueError(f"a fix id is lower-case letters, digits and . _ : - ({self.id!r})")
        if self.priority not in PRIORITIES:
            raise ValueError(f"a fix's priority is one of {', '.join(PRIORITIES)}")
        if not str(self.title).strip():
            raise ValueError(f"{self.id}: a fix says what it is")
        self.projects = list(dict.fromkeys(str(p) for p in self.projects if _PID.match(str(p))))
        self.cause = self.cause or self.kind

    def args_for(self, pid: str) -> dict[str, Any]:
        """The operation's arguments on one project."""
        return dict(self.args.get(pid) or {})

    def only(self, pids: Iterable[str]) -> Fix:
        """The same fix on these of its projects only."""
        keep = [p for p in self.projects if p in set(pids)]
        return Fix(**{**asdict(self), "projects": keep, "args": {p: a for p, a in self.args.items() if p in keep},
                      "writes": {p: w for p, w in self.writes.items() if p in keep}})

    def as_dict(self) -> dict[str, Any]:
        return asdict(self) | {"priority_said": PRIORITY_WORDS[self.priority]}


Provider = Callable[[Any, Any], Iterable[Fix]]
_PROVIDERS: dict[str, Provider] = {}


def register(area: str, provider: Provider) -> None:
    """Add (or replace) an area's provider of fixes."""
    _PROVIDERS[str(area)] = provider


def unregister(area: str) -> None:
    _PROVIDERS.pop(str(area), None)


def areas() -> list[str]:
    """Every area that offers fixes. An area's module registers its provider when it is imported; the scorecard's
    areas (kernel/scorecard.py AREAS) are imported first, so an area registered there offers its fixes too."""
    from kernel import scorecard

    scorecard.providers()
    return sorted(_PROVIDERS)


def _usable(fix: Any) -> str | None:
    """Why a provider's fix cannot be offered, or None: its operation must be a cockpit write that names a project."""
    from kernel import assistant_ops

    if not isinstance(fix, Fix):
        return "not a Fix"
    if fix.op not in assistant_ops.OPS or fix.op in BATCH_OPS:
        return f"{fix.id}: {fix.op!r} is not an operation a fix can run"
    if fix.dismiss and (fix.dismiss not in assistant_ops.OPS or fix.dismiss in BATCH_OPS):
        return f"{fix.id}: {fix.dismiss!r} is not an operation that dismisses it"
    if not assistant_ops.needs_project(fix.op) and "project" not in assistant_ops.OPS[fix.op][4]:
        return f"{fix.id}: {fix.op} does not act on a project"
    return None


def _load_areas(problems: list[str]) -> None:
    """Import every area's module (kernel/scorecard.py AREAS), so an area that registers its fixes beside its
    scorecard provider offers them before anyone opened its page."""
    from kernel import scorecard

    try:
        scorecard.providers()
    except Exception as exc:   # an area that cannot load is named, never hides the others
        problems.append(f"areas: {type(exc).__name__}: {exc}"[:300])


def collect(factory: Any, project: Any = None) -> tuple[list[Fix], list[str]]:
    """Every area's fixes (on one project, when given) and what could not be read: (fixes, problems). An archived
    project takes none: each would be refused there (FR-SWO1)."""
    fixes: list[Fix] = []
    problems: list[str] = []
    if project is not None and project.meta.get("archived"):
        return fixes, problems
    _load_areas(problems)
    for area in areas():
        try:
            found = list(_PROVIDERS[area](factory, project) or [])
        except Exception as exc:   # a provider's bug never hides the other areas' fixes: it is named instead
            problems.append(f"{area}: {type(exc).__name__}: {exc}"[:300])
            continue
        for fix in found:
            why = _usable(fix)
            if why:
                problems.append(f"{area}: {why}")
                continue
            if project is not None:
                fix = fix.only([project.pid])
            if fix.projects:
                fixes.append(fix)
    return fixes, problems


def join(have: dict[str, Fix], fix: Fix) -> None:
    """Add ``fix`` to ``have``: a fix with the same id there takes this one's projects, arguments and writes too."""
    was = have.get(fix.id)
    if was is None:
        have[fix.id] = fix
        return
    have[fix.id] = Fix(**{**asdict(was), "projects": was.projects + [p for p in fix.projects if p not in was.projects],
                          "args": {**was.args, **fix.args}, "writes": {**was.writes, **fix.writes}})


def _on(factory: Any, pids: Iterable[str]) -> dict[str, Fix]:
    """The fixes the providers say now on these projects only, each fix once across them (FR-PRF1: applying a fix
    on two projects never measures the other twenty)."""
    have: dict[str, Fix] = {}
    for pid in dict.fromkeys(str(p) for p in pids):
        try:
            project = factory.project(pid)
        except KeyError:
            continue
        for fix in collect(factory, project)[0]:
            join(have, fix)
    return have


def find(factory: Any, ids: Iterable[str], projects: Iterable[str] | None = None) -> list[Fix]:
    """The fixes with these ids, as the providers say them now (on these ``projects`` only, when named); an id no
    provider says any more is refused."""
    wanted = [str(i) for i in ids if str(i or "").strip()]
    if not wanted:
        raise ValueError("name the fixes to apply")
    have = _on(factory, projects) if projects else {f.id: f for f in collect(factory)[0]}
    gone = [i for i in wanted if i not in have]
    if gone:
        raise ValueError(f"no such fix now: {', '.join(gone)} (it may be fixed already; ask again what to fix)")
    return [have[i] for i in dict.fromkeys(wanted)]


def _skips(skip: Iterable[Any]) -> set[tuple[str, str]]:
    """The items a person left out: {"fix", "project"} objects, or "fix@project" words."""
    out = set()
    for s in skip or ():
        if isinstance(s, dict):
            out.add((str(s.get("fix") or ""), str(s.get("project") or "")))
        elif isinstance(s, str) and "@" in s:
            fid, _, pid = s.partition("@")
            out.add((fid, pid))
    return out


def plan(fixes: list[Fix], projects: Iterable[str] | None = None,
         skip: Iterable[Any] = ()) -> tuple[list[tuple[Fix, str]], list[dict[str, str]]]:
    """The items a batch runs, in order, and those it does not with why (left out, or critical in a batch)."""
    only = None if projects is None else {str(p) for p in projects}
    left = _skips(skip)
    items, held = [], []
    for fix in fixes:
        for pid in fix.projects:
            if only is not None and pid not in only:
                continue
            if (fix.id, pid) in left:
                held.append({"fix": fix.id, "project": pid, "why": LEFT_OUT})
            else:
                items.append((fix, pid))
    if len(items) > 1:
        held += [{"fix": f.id, "project": p, "why": CRITICAL_ALONE} for f, p in items if f.critical]
        items = [(f, p) for f, p in items if not f.critical]
    return items, held


APPLIED = ("fix_applied", "fixes_applied", "applied")        # (each project's record, the batch's, its word)


def _batch_id(factory: Any, kind: str = "fixes_applied") -> str:
    from kernel.learn import factory_project

    head = "FXB" if kind == "fixes_applied" else "FXD"
    return f"{head}-{len(factory_project(factory).ledger().of_kind(kind)) + 1:04d}"


def _progress(progress: Any, items: list[tuple[Fix, str]]) -> Any:
    from kernel import progress as kprogress

    rep = progress if progress is not None else kprogress.SILENT
    rep.plan([kprogress.group("apply", "Applying the fixes",
                              [kprogress.step(f"{f.id}@{p}", f"{f.title}: {p}") for f, p in items])])
    return rep


def _one(factory: Any, fix: Fix, pid: str, run: Callable[..., Any], who: dict[str, str]) -> dict[str, Any]:
    """Apply one fix on one project and record it there; FixRefused when the project or its operation refuses."""
    try:
        project = factory.project(pid)
    except KeyError:
        raise FixRefused(f"no project {pid}") from None
    try:
        out = run(fix.op, pid, fix.args_for(pid), who["person"], who["persona"])
    except (ValueError, PermissionError, KeyError) as exc:     # a refusal of the operation's own route
        raise FixRefused(str(exc.args[0] if exc.args else exc)) from None
    project.log(who.get("kind") or "fix_applied", {"fix": fix.id, "area": fix.area, "kind": fix.kind, "op": fix.op,
                                "args": fix.args_for(pid), "batch": who["batch"], "person": who["person"],
                                "persona": who["persona"], "evidence": str(fix.evidence.get("said") or "")[:300]})
    return {"fix": fix.id, "project": pid, "op": fix.op, "result": out if isinstance(out, dict) else {}}


def _signer(person: str, persona: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a fix is applied by a named person")
    if persona not in PERSONAS:
        raise DecisionRefused(f"persona must be one of {', '.join(PERSONAS)}")


def _chosen(factory: Any, fixes: Iterable[Fix | str], projects: Iterable[str] | None = None) -> list[Fix]:
    """The fixes given, an id read as the providers say that fix now (on these projects, when named)."""
    given = list(fixes)
    ids = [str(f) for f in given if not isinstance(f, Fix)]
    return [f for f in given if isinstance(f, Fix)] + (find(factory, ids, projects) if ids else [])


Guard = Callable[[], Any]


def _run_all(factory: Any, items: list[tuple[Fix, str]], run: Callable[..., Any], who: dict[str, str],
             rep: Any, guard: Guard = contextlib.nullcontext) -> tuple[list[dict[str, Any]], list[dict[str, str]],
                                                                    list[dict[str, str]]]:
    """Each item in turn, as a step of the progress, ``guard`` held around it: (applied, refused, cancelled before
    it started)."""
    from kernel.progress import Cancelled

    applied: list[dict[str, Any]] = []
    refused: list[dict[str, str]] = []
    for n, (fix, pid) in enumerate(items):
        sid = f"{fix.id}@{pid}"
        try:
            rep.start(sid, f"{fix.title} on {pid}")
        except Cancelled:       # a person stopped it: what is done stays done and recorded, the rest is held back
            return applied, refused, [{"fix": f.id, "project": p, "why": "cancelled before it started"}
                                      for f, p in items[n:]]
        try:
            with guard():
                applied.append(_one(factory, fix, pid, run, who))
            rep.done(sid, {"applied": 1})
        except FixRefused as exc:
            refused.append({"fix": fix.id, "project": pid, "why": str(exc)[:400]})
            rep.failed(sid, str(exc))
    return applied, refused, []


def _ids(rows: list[dict[str, Any]]) -> list[str]:
    return [f"{r['fix']}@{r['project']}" for r in rows]


def prepare(factory: Any, fixes: Iterable[Fix | str], *, person: str, persona: str,
            projects: Iterable[str] | None = None,
            skip: Iterable[Any] = ()) -> tuple[list[Fix], list[tuple[Fix, str]], list[dict[str, str]]]:
    """What a batch will run, checked before anything starts: (the fixes, its items, those held back). Refused as
    ``apply`` refuses: a non-person (DecisionRefused), an unknown fix or nothing to apply (ValueError)."""
    _signer(person, persona)
    projects = None if projects is None else list(projects)
    chosen = _chosen(factory, fixes, projects)
    items, held = plan(chosen, projects, skip)
    if not items:
        raise ValueError("nothing to apply: " + ("; ".join(f"{h['fix']} on {h['project']}: {h['why']}" for h in held)
                                                 or "the fixes fit none of the projects named"))
    return chosen, items, held


def apply(factory: Any, fixes: Iterable[Fix | str], *, person: str, persona: str, run: Callable[..., Any],
          projects: Iterable[str] | None = None, skip: Iterable[Any] = (), progress: Any = None,
          guard: Guard = contextlib.nullcontext, record: tuple[str, str, str] = APPLIED) -> dict[str, Any]:
    """Apply fixes (or their ids) on their projects (only these ``projects``, when given), signed once by ``person``
    as ``persona``. ``run(op, pid, args, person, persona)`` runs one operation on one project as its own cockpit
    route would, and raises on a refusal; ``guard()`` is held around each item. ``record`` names the records it
    writes (each project's, the batch's and the word for what it did: a dismissal is recorded as one,
    kernel/fixes_dismiss.py). Returns what was applied, refused and held back, with the batch's id."""
    chosen, items, held = prepare(factory, fixes, person=person, persona=persona, projects=projects, skip=skip)
    from kernel.learn import factory_project

    who = {"person": person.strip(), "persona": persona, "batch": _batch_id(factory, record[1]), "kind": record[0]}
    rep = _progress(progress, items)
    applied, refused, cancelled = _run_all(factory, items, run, who, rep, guard)
    held += cancelled
    with guard():
        factory_project(factory).log(record[1], {
            "batch": who["batch"], "fixes": [f.id for f in chosen], "person": who["person"], "persona": persona,
            record[2]: _ids(applied), "refused": _ids(refused), "held": _ids(held)})
    rep.finish("done" if applied or not refused else "failed",
               result={"applied": len(applied), "refused": len(refused), "held": len(held), "batch": who["batch"]})
    return {"batch": who["batch"], "applied": applied, "refused": refused, "held": held,
            "said": said(applied, refused, held, record[2])}


def said(applied: list[Any], refused: list[Any], held: list[Any], word: str = "applied") -> str:
    """The batch's outcome in one sentence."""
    parts = [f"{len(applied)} {word}"]
    if refused:
        parts.append(f"{len(refused)} refused ({refused[0]['project']}: {refused[0]['why']})")
    if held:
        parts.append(f"{len(held)} held back")
    return ", ".join(parts) + "."


__all__ = ["APPLIED", "CRITICAL_ALONE", "Fix", "FixRefused", "PRIORITIES", "PRIORITY_WORDS", "apply", "areas",
           "collect", "find", "join", "plan", "prepare", "register", "unregister"]
