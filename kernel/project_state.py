"""One answer to "is this project healthy, or at risk?" (FR-PST1): the rule every surface reads.

A sweep of a real home found four readers answering it four ways: the project header's Track pill counted only
blocking cards, Insights and the project's health read neither the incidents nor Health's checks, and Ask Rihma
called any open incident "not healthy", the confidentiality guard refusing a hosted model as intended among them.
Now ``judge`` is the one rule and ``state`` the one reading: the header pill and the Track view
(kernel/track.py), the project's health (kernel/status.py ``health``), Insights' At risk tile, Ask's status line
(kernel/ask_health_line.py) and "is it healthy?" (kernel/health_chat.py) read it.

By rule, from the records:

- **the plan** (kernel/track.py's figures): a stopped build, cards that waited too long, assumptions past due, the
  gate's trend, scope grown since the baseline, the budget, the posture, checkpoints due, an autopilot whose time
  is up, approvals gone stale, a release that stopped, an adopted baseline whose tests fail;
- **the cards** that say the work fell short (an escalation, a holdout ruling, an incident card), open: at risk;
- **Health's checks**, each at its current cause-aware standing (kernel/checks/health.py): a real failure is at
  risk; a value that needs a look is a notice, not a failure; a check that could not measure is a setup gap, never
  failed;
- **the incidents** open on the project (kernel/incidents.py): at risk, except one that records a policy working as
  intended (``POLICY_KINDS``: a notice) and a check's own incident, which its check's standing says once.

An archived project is not listed (kernel/store.py ``projects``), so no count of projects includes it.
"""

from __future__ import annotations

from typing import Any

from kernel.say_join import clause, short

# Open cards that say the work fell short of its plan: at risk whatever their age.
FAILING_KINDS = ("escalation", "holdout_ruling", "incident")
# An incident that records a policy doing what it is for (a confidential project refusing a hosted model): a notice.
POLICY_KINDS = ("confidential_refused",)
RISKY = ("at_risk", "off_track")


def reason(level: str, key: str, why: str) -> dict[str, str]:
    return {"level": level, "figure": key, "why": why}


def checks(project: Any) -> dict[str, Any]:
    """Health's checks at their current standing: failing, to look at, not measured, and whether any measured."""
    from kernel.checks.health import LOOK, project_health, standing

    try:
        h = project_health(project)
    except (OSError, ValueError, KeyError):
        h = {"checks": [], "line": "the checks could not be read"}
    rows = [r for r in h.get("checks") or [] if isinstance(r, dict)]
    said = {id(r): standing(r) for r in rows}
    return {"failing": [r for r in rows if said[id(r)] == "failed"], "look": [r for r in rows if said[id(r)] == LOOK],
            "gaps": [r for r in rows if said[id(r)] in ("not measured", "not run yet")], "enabled": len(rows),
            "measured": any(said[id(r)] in ("passed", "failed", LOOK) for r in rows), "line": h.get("line") or "",
            "health": h}


def incidents(project: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """The open incidents that put the project at risk, and those that are notices (a policy working)."""
    from kernel import incidents as inc

    try:
        open_ = [i for i in inc.incidents(project.factory, pid=project.pid, limit=100_000)
                 if i["state"] not in inc.DONE]
    except (OSError, ValueError, KeyError):
        return [], []
    own = [i for i in open_ if not inc.per_check(str(i.get("kind")), str(i.get("where") or ""))]
    return [i for i in own if i.get("kind") not in POLICY_KINDS], [i for i in own if i.get("kind") in POLICY_KINDS]


def _cards(project: Any, named: set[str]) -> list[dict[str, str]]:
    """Open cards that say the work fell short, those the plan's blocking figure names already left out."""
    from kernel.canon import Canon

    return [reason("at_risk", "cards", f"{c['id']}: {c['title']}") for c in Canon(project).cards()
            if c["kind"] in FAILING_KINDS and c["id"] not in named]


def _names(rows: list[dict[str, Any]]) -> str:
    return ", ".join(str(r.get("label") or r.get("check")) for r in rows[:4])


def beside(project: Any, named: set[str] | None = None,
           c: dict[str, Any] | None = None) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """What the cards, Health and the incidents hold against the project (reasons), and its notices."""
    c = c if c is not None else checks(project)
    risk, policy = incidents(project)
    reasons = _cards(project, named or set())
    if c["failing"]:
        n = len(c["failing"])
        reasons.append(reason("at_risk", "checks", f"{n} check{'s' if n != 1 else ''} failing: {_names(c['failing'])}"))
    if risk:
        reasons.append(reason("at_risk", "incidents", f"{len(risk)} incident{'s' if len(risk) != 1 else ''} open: "
                              + ", ".join(f"{i['id']} ({clause(short(i.get('summary') or i.get('kind'), 80))})"
                                          for i in risk[:3])))
    notices = []
    if c["look"]:
        notices.append(reason("notice", "checks", f"{len(c['look'])} check{'s' if len(c['look']) != 1 else ''} to "
                              f"look at (not a failure): {_names(c['look'])}"))
    notices += [reason("notice", "incidents", f"{i['id']}: {str(i.get('summary') or '').rstrip('.')} (a policy "
                       "working as intended, not a failure)") for i in policy[:3]]
    return reasons, notices


def judge(project: Any, figures: dict[str, Any], cps: dict[str, Any],
          held: dict[str, Any] | None) -> tuple[str, list[dict[str, str]], list[dict[str, str]]]:
    """The one rule: (state, reasons, notices) from the plan's figures, the cards, Health and the incidents."""
    from kernel.track import watch_reasons, work_reasons

    if project.meta.get("archived"):     # read-only: no card of it waits on anyone, so it is not tracked (SW-health-2)
        return "not_measured", [], []
    named = {c["card"] for c in figures["blocking"]["cards"] if c["kind"] in FAILING_KINDS}
    c = checks(project)
    mine, notices = beside(project, named, c)
    reasons = work_reasons(figures) + watch_reasons(figures, cps, held) + mine
    levels = {r["level"] for r in reasons}
    unmeasured = not c["enabled"] or not c["measured"]     # no check enabled, or none measured: never on track
    if unmeasured and not levels and figures["baseline"]["measured"]:
        notices.append(reason("notice", "checks", "no check is enabled (the Health tab turns the suggested ones on)"
                              if not c["enabled"] else f"no enabled check could measure anything yet ({c['line']})"))
    state = "off_track" if "off_track" in levels else "at_risk" if levels else \
        "on_track" if figures["baseline"]["measured"] and not unmeasured else "not_measured"
    return state, reasons, notices


def state(project: Any) -> dict[str, Any]:
    """The project's one state with its reasons and notices, as every surface reads it."""
    from kernel.track import track

    t = track(project)
    return {"project": project.pid, "title": t["title"], "state": t["state"], "reasons": t["reasons"],
            "notices": t["notices"], "basis": t["basis"], "risky": t["state"] in RISKY}


def health_status(st: dict[str, Any]) -> str:
    """The state as the project's health says it: not measured stays not measured, never on track (FR-PST1-AC-7)."""
    return str(st["state"])


def _kept(project: Any, row: dict[str, Any], at: str | None) -> dict[str, Any]:
    """A check's result as the check kept it (with its evidence) for a ledger record of it, found by when it ran."""
    from kernel.checks import store as cstore

    if not at or not row.get("check"):
        return row
    try:
        near = [(abs(_seconds(r.get("at")) - _seconds(at)), i, r)
                for i, r in enumerate(cstore.results(project, str(row["check"]), 60))]
    except (OSError, ValueError, KeyError, TypeError):
        near = []
    kept = min(near, default=None, key=lambda x: (x[0], x[1]))
    return {"kind": row.get("kind"), "check": row["check"], **kept[2]} if kept and kept[0] <= 60 else row


def _seconds(at: Any) -> float:
    """A record's time in seconds (a check's kept result and its ledger record can differ by a second or two)."""
    import datetime as dt

    return dt.datetime.fromisoformat(str(at).replace("Z", "+00:00")).timestamp()


def real_failure(project: Any, row: dict[str, Any], at: str | None = None) -> bool:
    """Whether a check's recorded result (a ``check_ran`` payload, ``at`` when it ran) or an incident's opening is a
    real failure, by Health's cause (the record's own, else named by rule now from the result the check kept): a
    setup gap, judged noise and a value that needs a look are not; a failure no rule names is."""
    from kernel import health_causes

    cause = row.get("cause") if isinstance(row.get("cause"), str) else None
    if cause is None and row.get("verdict") is not None:
        try:
            cause = health_causes.classify(project, _kept(project, row, at))
        except (AttributeError, LookupError, OSError, TypeError, ValueError):
            cause = None
    known = health_causes.of(cause)
    return known is None or known.realness == "real"
