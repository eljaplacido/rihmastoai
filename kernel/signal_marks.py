"""A person's marks on a collected signal (FR-SGA1): the reporter was told, the signal reopened, a noise mark undone.

The loop from report to running (kernel/signal_loop.py) ended at running, and "said back" was only a count on the
Square's flow strip. Here a person records what the records cannot know, signed and in the project's ledger, kept in
``signal_marks.json`` among Rihmasto's own records of the project (never in the project's folder):

- ``told``: the person who reported it was told, by whom and how ("replied in the issue"): ``signal_told``;
- ``reopen``: a fixed or closed record still happens: it reads open again, with who said so and why, until its source
  names a newer fixing commit than the one it had then: ``signal_reopened``;
- ``unmark_noise``: a signal marked noise is not noise after all: the mark leaves signal_themes.json and the old mark
  stays in the ledger (``signal_unmarked``), so its history is never lost.

``told_step`` is the loop's sixth step, **Told** ("Said back"), by rule and never assumed: ok when a person marked it
told, when the reporter gave their own verdict on their own Try it report (kernel/signal_try_verdict.py: a verdict by
someone else tells the reporter nothing), or when GitHub closed the
issue (GitHub notifies its author); look for a fixed report about Rihmasto (shown on Your feedback, not confirmed
read) or a decided Try it report (shown in the tester's own reports); waiting while it is not fixed; not measured
otherwise, with what would measure it.
"""

from __future__ import annotations

from typing import Any

from kernel import signal_sources as ss
from kernel.store import updating_json

FILE = "signal_marks.json"
DONE = ("fixed", "closed")
HOW_MAX = 200
EMPTY: dict[str, Any] = {"told": {}, "reopened": {}}


def store(project: Any) -> dict[str, Any]:
    got = project.read(FILE, None) or {}
    return {"told": dict(got.get("told") or {}), "reopened": dict(got.get("reopened") or {})}


def _record(project: Any, ref: str) -> dict[str, Any]:
    """The collected record as its source says it (before any reopen), noise included; KeyError when none."""
    from kernel import signal_themes as st

    rec = next((r for r in st.records(project, with_noise=True, marked=False) if r["ref"] == ref), None)
    if rec is None:
        raise KeyError(f"no signal {ref} on {project.pid}")
    return rec


def _said(text: Any, what: str, limit: int) -> str:
    said = str(text or "").strip()
    if not said:
        raise ss.SignalRefused(what)
    if len(said) > limit:
        raise ss.SignalRefused(f"keep it to {limit} characters (it has {len(said)})")
    return said


def told(factory: Any, project: Any, ref: str, *, person: str, persona: str, how: str) -> dict[str, Any]:
    """Record that the person who reported ``ref`` was told, by whom and how; signed."""
    ss._signer(person, persona)
    _record(project, ref)
    said = _said(how, "say how they were told (\"replied in the issue\", \"told them on the call\")", HOW_MAX)
    mark = {"by": person.strip(), "persona": persona, "how": said, "at": factory.clock.stamp()}
    with updating_json(project.path(FILE), dict(EMPTY)) as doc:
        doc.setdefault("told", {})[ref] = mark
    project.log("signal_told", {"signal": ref, "how": said, "person": person.strip(), "persona": persona})
    return {"signal": ref, "told": mark}


def reopen(factory: Any, project: Any, ref: str, *, person: str, persona: str, why: str) -> dict[str, Any]:
    """A fixed or closed signal still happens: it reads open again until a newer fix is named; signed."""
    ss._signer(person, persona)
    rec = _record(project, ref)
    if rec.get("status") not in DONE:
        raise ss.SignalRefused(f"{ref} is {rec.get('status') or 'without a status'}, not fixed or closed: nothing "
                               "to reopen")
    held = store(project)["reopened"].get(ref)
    if held and _holds(held, rec):
        raise ss.SignalRefused(f"{ref} was reopened already by {held['by']}: {held['why']}")
    said = _said(why, "say what still happens: the reopen is kept with your name", 300)
    mark = {"by": person.strip(), "persona": persona, "why": said, "at": factory.clock.stamp(),
            "fixed_commit_then": rec.get("fixed_commit"), "status_then": rec.get("status")}
    with updating_json(project.path(FILE), dict(EMPTY)) as doc:
        doc.setdefault("reopened", {})[ref] = mark
    project.log("signal_reopened", {"signal": ref, "why": said, "fixed_commit_then": rec.get("fixed_commit"),
                                    "person": person.strip(), "persona": persona})
    return {"signal": ref, "reopened": mark}


def unmark_noise(factory: Any, project: Any, ref: str, *, person: str, persona: str, why: str) -> dict[str, Any]:
    """A signal marked noise counts again; the old mark stays in the ledger; signed."""
    from kernel import signal_themes as st

    ss._signer(person, persona)
    _record(project, ref)
    old = st.store(project)["noise"].get(ref)
    if old is None:
        raise ss.SignalRefused(f"{ref} is not marked noise: it counts already")
    said = _said(why, "say why it is not noise: the change is kept with your name", 300)
    with updating_json(project.path(st.FILE), {"changes": {}, "noise": {}}) as doc:
        doc.setdefault("noise", {}).pop(ref, None)
    project.log("signal_unmarked", {"signal": ref, "why": said, "was": old, "person": person.strip(),
                                    "persona": persona})
    return {"signal": ref, "unmarked": True, "was": old, "why": said}


def _holds(mark: dict[str, Any], rec: dict[str, Any]) -> bool:
    """Whether a reopen still stands: the source names no newer fixing commit than it had when it was reopened."""
    now = rec.get("fixed_commit")
    return not now or now == mark.get("fixed_commit_then")


def apply(project: Any, recs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The records as people marked them: a reopened one reads open (with ``reopened``) while the reopen stands, and a
    told one carries ``told``; a Try it report carries the tester's latest verdict (``verdict``)."""
    marks = store(project)
    verdicts = _verdicts(project)
    if not (marks["told"] or marks["reopened"] or verdicts):
        return recs
    out = []
    for r in recs:
        extra: dict[str, Any] = {}
        held = marks["reopened"].get(r["ref"])
        if held and _holds(held, r):
            extra.update(status="open", reopened=held, status_said=r.get("status"))
        if r["ref"] in marks["told"]:
            extra["told"] = marks["told"][r["ref"]]
        if r["ref"] in verdicts:
            extra["verdict"] = verdicts[r["ref"]]
        out.append(r | extra if extra else r)
    return out


def _verdicts(project: Any) -> dict[str, dict[str, Any]]:
    """The tester's latest verdict per Try it report, when kernel/signal_try_verdict.py kept any."""
    try:
        from kernel import signal_try_verdict as tv
    except ImportError:          # read defensively: the loop never fails for want of the verdicts' module
        return {}
    return tv.latest_by_ref(project)


def _step(state: str, said: str, plain: str, at: str | None = None, href: str | None = None) -> dict[str, Any]:
    return {"id": "told", "label": "Told", "plain_label": "Said back", "state": state, "said": said, "plain": plain,
            "at": at, "href": href}


VERDICT_SAID = {"confirmed": "{by} confirmed the fix in {build}", "reopened": "{by} said it is still broken in {build} "
                "({card})"}


def own_verdict(rec: dict[str, Any]) -> dict[str, Any] | None:
    """The verdict that tells the reporter: on a Try it report, given by the person who filed it. A verdict by anyone
    else on any other record tells nobody who reported it."""
    verdict = rec.get("verdict") or {}
    by, who = str(verdict.get("by") or "").strip().casefold(), str(rec.get("who") or "").strip().casefold()
    if rec.get("source") != "tryit" or not by or by != who or verdict.get("verdict") not in VERDICT_SAID:
        return None
    return verdict


def told_step(project: Any, rec: dict[str, Any], *, own: bool = False) -> dict[str, Any]:
    """The sixth step of the loop: whether the person who reported it was told (see the module's docstring)."""
    mark = rec.get("told") or (store(project)["told"].get(rec["ref"]) if project is not None and rec.get("ref")
                               else None)
    if mark:
        said = f"told by {mark['by']}: {mark['how']}"
        return _step("ok", said, said, at=mark.get("at"))
    verdict = own_verdict(rec)
    if verdict:
        said = VERDICT_SAID[verdict["verdict"]].format(by=verdict["by"], build=verdict.get("build"),
                                                        card=verdict.get("card"))
        return _step("ok", said, said, at=verdict.get("at"))
    return _by_rule(project, rec, own)


NOT_RECORDED = ("nothing records that the person was told: Mark as told records who told them and how")


def _by_rule(project: Any, rec: dict[str, Any], own: bool) -> dict[str, Any]:
    done = rec.get("status") in DONE
    if done and _github(project, rec):
        said = "closed on GitHub, which notifies its author"
        return _step("ok", said, "yes: the issue was closed where they wrote it, which tells them")
    if done and (own or rec.get("family") == "rihmasto"):
        return _step("look", "shown on Your feedback, not confirmed read", "shown to them on Your feedback, not "
                     "confirmed read", href="#/feedback")
    if done and rec.get("source") == "tryit":
        return _step("look", "shown in the tester's own reports on Try it, not confirmed read",
                     "shown in their own reports on Try it, not confirmed read")
    if not done:
        return _step("waiting", "after it is fixed (or Mark as told says what they were told meanwhile)",
                     "after it is fixed")
    return _step("not_measured", NOT_RECORDED, "nobody has recorded telling them yet: Mark as told says who told "
                 "them and how")


def _github(project: Any, rec: dict[str, Any]) -> bool:
    if project is None or not str(rec.get("source") or "").startswith("SS-"):
        return False
    try:
        return ss.get(project, rec["source"]).get("adapter") == "github_issues"
    except KeyError:
        return False


def history(project: Any, ref: str) -> list[dict[str, Any]]:
    """Every mark of the signal in the project's ledger, oldest first: noise, not noise, told, reopened."""
    kinds = {"signal_marked": "marked noise", "signal_unmarked": "not noise after all", "signal_told": "told",
             "signal_reopened": "reopened"}
    out = []
    for r in project.ledger().records():
        e = r.get("event") or {}
        p = e.get("payload") or {}
        if e.get("kind") in kinds and p.get("signal") == ref:
            out.append({"what": kinds[e["kind"]], "by": p.get("person"), "why": p.get("why") or p.get("how"),
                        "at": r.get("at") or e.get("at")})
    return out


__all__ = ["FILE", "apply", "history", "own_verdict", "reopen", "store", "told", "told_step", "unmark_noise"]
