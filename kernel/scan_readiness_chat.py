"""Ask Rihma, by rule, how ready a project is, how far a scan is, and the sources a scan proposes (FR-STA1-AC-23..25).

- "is <project> ready?", "what should be fixed first on <project>?": the readiness rows (kernel/project_readiness.py,
  now against what it should have, platform default or the project's own) and the first fix as a proposal (an
  operation that exists, signed on Confirm); what was never read is said not measured, never failed;
- "accept the proposed sources", "accept the sources the scan found": ``accept_scan_sources`` with every key the
  scan proposes (kernel/scan_proposals.py ``sources``), one signature;
- "how far is the scan?": the running scan's steps in words, from its live progress (kernel/progress.py), or that
  no scan is running.

Nothing runs unasked: every act is a proposal a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

READY = re.compile(r"\bis\b[^?.!]{0,40}\b(?:ready|production[- ]ready)\b|\bhow ready\b|\bwhat should (?:be fixed|i fix)"
                   r" first\b|\bfix(?:ed)? first\b|\breadiness\b|\bonko\b[^?.!]{0,30}\bvalmis\b", re.I)
ACCEPT = re.compile(r"\baccept\b[^?.!]{0,30}\b(?:proposed |found )?sources\b|\baccept\b[^?.!]{0,20}\bsource "
                    r"proposals\b|\bhyväksy\b[^?.!]{0,20}\blähteet\b", re.I)
HOW_FAR = re.compile(r"\bhow far (?:is|along is) (?:the |my )?scan\b|\bis the scan (?:done|still running|finished)\b|"
                     r"\bscan(?:'s)? progress\b|\bmissä skannaus menee\b", re.I)
OPS = {"accept_scan_sources": ("Accept the sources the scan proposes", "POST", "/api/projects/{pid}/scan/accept",
                               ("keys",), ("keys",), "scan_accept")}
WORD = {"ok": "ok", "look": "look at it", "failing": "failing", "not_measured": "not measured"}
AREA_WORDS = (
    ("security", re.compile(r"\bsecurity\b", re.I)),
    ("tests", re.compile(r"\btests?\b", re.I)),
    ("ci", re.compile(r"\bci\b", re.I)),
    ("deploy", re.compile(r"\bdeploy(?:ment)?\b", re.I)),
    ("docs", re.compile(r"\b(?:documents?|docs?)\b", re.I)),
    ("structure", re.compile(r"\bstructure\b", re.I)),
)


def _named_area(q: str) -> str | None:
    return next((aid for aid, pat in AREA_WORDS if pat.search(q)), None)


def _fix(factory: Any, p: Any, persona: str, row: dict[str, Any] | None) -> list[Any]:
    from kernel import assistant_ops

    fix = (row or {}).get("fix")
    if not fix:
        return []
    args = dict(fix.get("args") or {})
    if fix["op"] == "map_source":
        from kernel import scan_proposals

        keys = [s["key"] for s in scan_proposals.sources(p)]
        if not keys:
            return []
        return [assistant_ops.proposal(factory, "accept_scan_sources", {"keys": keys}, persona=persona, project=p,
                                       summary=f"Accept {len(keys)} proposed source(s)")]
    return [assistant_ops.proposal(factory, fix["op"], args, persona=persona, project=p,
                                   summary=f"{fix['label']}: {row['label'] if row else ''}")]


def _ready(factory: Any, p: Any, persona: str, q: str = "") -> dict[str, Any]:
    from kernel import project_readiness
    from kernel.status_chat import _out, _title

    r = project_readiness.readiness(p)
    lines = [f"{_title(p)} ({r['maturity']}), now against what it should have:"]
    for a in r["areas"]:
        lines.append(f"- {a['label']}: {WORD[a['now']['state']]}: {a['now']['line']}; should: {a['should']['line']} "
                     f"({a['should']['said']})")
    named = _named_area(q)
    picked = next((a for a in r["areas"] if a["id"] == named and a.get("fix")), None) if named else None
    first = picked or next((a for a in r["areas"] if a["id"] == r["first"]), None)
    fix_word = first["fix"]["label"] if first and first.get("fix") else "look at it"
    lines.append(f"Fix first: {first['label']}, {fix_word}."
                 if first else "Nothing to fix first: every area measured is ok.")
    return _out("\n".join(lines), f"#/p/{p.pid}/overview", "readiness_fix", _fix(factory, p, persona, first))


def _accept(factory: Any, p: Any, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops, scan_proposals
    from kernel.status_chat import _out, _title

    found = scan_proposals.sources(p)
    if not found:
        return _out(f"No source is waiting to be accepted on {_title(p)}: detection proposes none that is not mapped.",
                    f"#/p/{p.pid}/overview", "scan_accept")
    said = "; ".join(f"{s['kind']} {s.get('glob') or ''}".strip() for s in found[:8])
    prop = assistant_ops.proposal(factory, "accept_scan_sources", {"keys": [s["key"] for s in found]},
                                  persona=persona, project=p, summary=f"Accept {len(found)} proposed source(s)")
    return _out(f"{_title(p)}: {len(found)} source(s) proposed: {said}. Confirm below and they are mapped with one "
                "signature, read now and on every scan.", f"#/p/{p.pid}/overview", "scan_accept", [prop])


def _how_far(p: Any) -> dict[str, Any]:
    from kernel import progress as kprogress
    from kernel.status_chat import _out, _title

    rep = kprogress.live(kprogress.key_for(p, "scan"))
    got = rep.since(0) if rep is not None else None
    if not got:
        return _out(f"No scan of {_title(p)} is running now (none since the cockpit started).", f"#/p/{p.pid}/overview",
                    "scan_progress")
    now = got.get("now") or ""
    state = "running" if got["state"] == "running" else got["state"]
    return _out(f"The scan of {_title(p)} is {state}: {got['steps_done']} of {got['steps_total']} steps done, "
                f"{round(float(got.get('elapsed_s') or 0))} s" + (f"; now: {now}" if now else "") + ".",
                f"#/p/{p.pid}/overview", "scan_progress")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Readiness, accepting the proposed sources, or how far the scan is; None when the question is not these."""
    from kernel.status_chat import _project

    q = " ".join(str(question or "").split())
    kind = "far" if HOW_FAR.search(q) else "accept" if ACCEPT.search(q) else "ready" if READY.search(q) else None
    if kind is None or (kind == "ready" and re.search(r"\b(?:release|pilot ready|cut a release)\b", q, re.I)):
        return None
    p = _project(factory, project, q)
    if p is None:
        return None
    return _how_far(p) if kind == "far" else _accept(factory, p, persona) if kind == "accept" else \
        _ready(factory, p, persona, q)


__all__ = ["OPS", "answer"]
