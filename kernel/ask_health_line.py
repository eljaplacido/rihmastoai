"""The one health line Ask Rihma says (FR-ASK1, FR-PST1): the project's one state (kernel/project_state.py), the
same the header's Track pill, the Track view, Insights and "is it healthy?" read, so "status?" never says "on track"
beside a failing check or an open incident, nor "at risk" for a policy that worked as intended.

- at risk or off track: that state with its first reasons (the plan, the cards, Health's failing checks, the open
  incidents, each named);
- else, no check enabled: not measured, as Health and "is it healthy?" say it;
- else, every enabled check could not measure: not measured, with the first setup gap and its fix;
- else nothing at risk with its notices (a check to look at, a policy refusal) said as notices, never as failures
  and never as on track; with none, on track.
"""

from __future__ import annotations

from typing import Any


def _gap(rows: list[dict[str, Any]]) -> str:
    """"CI/CD status, Secret scan: No code yet. Fix: attach the project's code" for the first cause of the gaps."""
    cause = rows[0].get("cause") or {}
    same = [r for r in rows if (r.get("cause") or {}).get("id") == cause.get("id")]
    fix = str(cause.get("fix") or "run them again").rstrip(".")
    return f"{', '.join(str(r.get('label')) for r in same[:4])}: {cause.get('title') or 'not measured'}. Fix: {fix}"


def said(project: Any) -> str:
    """"Health: at risk (...)." for the project, from its one state."""
    from kernel import project_state

    st = project_state.state(project)
    if st["risky"]:
        why = "; ".join(r["why"] for r in st["reasons"][:3])
        return f"Health: {st['state'].replace('_', ' ')} ({why})."
    c = project_state.checks(project)
    notes = "; ".join(n["why"] for n in st["notices"][:2])
    if not c["enabled"]:
        return "Health: not measured: no check is enabled (the Health tab turns the suggested ones on)."
    if not c["measured"]:
        return f"Health: not measured: no enabled check could measure anything yet ({_gap(c['gaps'])})."
    return f"Health: nothing at risk; {notes}." if notes else "Health: on track."   # a look is never "on track"
