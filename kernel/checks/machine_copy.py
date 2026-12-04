"""The ``official_copy`` check (FR-MCH1-AC-6, FR-CHK1): was the project's official copy read lately, where it lives?

- not a project brought in from a folder or a machine (built here, adopted from a remote address): **not
  measured**, it does not apply;
- on this computer: its working copy there is a git working copy (passed), or it is gone or not git (failed, why);
- on another machine: it is read now through the one throttled read (kernel/machine_fetch.py ``refresh``, which
  shares the polls' fetch): read within ``within_hours`` (default 24) passed; the machine does not answer: **not
  measured**, with the verdict, when it was tried and when the machine was last seen, never failed; the machine
  answered and the folder is gone, is not a git copy, or its history is another repository's: failed, with the fix.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel.checks import Check, Ctx, not_measured, result

WITHIN_HOURS = 24


def _hours(ctx: Ctx) -> float:
    try:
        return float(ctx.config.get("within_hours") or WITHIN_HOURS)
    except (TypeError, ValueError):
        return WITHIN_HOURS


NOT_HERE = "the official copy check applies to a project brought in from a folder or a machine"


def _here(ctx: Ctx) -> dict[str, Any]:
    from kernel import machine_copy, wip

    if not machine_copy.official(ctx.project)["path"]:      # built here, or adopted from an address: nothing to read
        return not_measured(NOT_HERE, [NOT_HERE])
    path, why = wip.working_copy(ctx.project)
    if path is not None:
        return result("passed", f"its official copy is on this computer, a git working copy at {path}")
    return result("failed", f"its official copy on this computer cannot be read: {why}", [str(why)])


def _age_h(at: Any, now: dt.datetime) -> float | None:
    try:
        return (now - dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))).total_seconds() / 3600
    except ValueError:
        return None


def run(ctx: Ctx) -> dict[str, Any]:
    from kernel import machine_copy, machine_fetch

    if machine_copy.on_machine(ctx.project) is None:
        return _here(ctx)
    machine_fetch.refresh(ctx.project)
    st = machine_fetch.state(ctx.project)
    lines = [st["said"], *(f"fix: {s}" for s in st.get("fix") or [])]
    if st["state"] == "broken":
        return result("failed", f"{st['machine']} answered, but {st.get('verdict_words')}", lines,
                      machine=st["machine"], machine_verdict=st.get("verdict"))
    if st["state"] in ("unreachable", "never"):
        return not_measured(f"{st['machine']} did not answer ({st.get('verdict_words') or 'not read yet'}); last "
                            f"seen {st.get('last_seen') or 'never'}", lines, machine=st["machine"],
                            tried=st.get("tried"), last_seen=st.get("last_seen"))
    age = _age_h(st.get("at"), ctx.project.factory.clock.now())
    if age is not None and age <= _hours(ctx):
        return result("passed", f"read from {st['machine']} {round(age, 1)} hour(s) ago", lines, machine=st["machine"])
    return not_measured(f"the last read from {st['machine']} is older than {_hours(ctx):g} hours", lines,
                        machine=st["machine"])


CHECKS = (Check("official_copy", "Official copy read", "the project's official copy on its machine was read within "
                "its window", run, options=("within_hours",), every="6h"),)
