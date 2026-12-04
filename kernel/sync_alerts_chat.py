"""Ask Rihma about the live sync alerts (FR-SAL1, FR-SYN1, FB-0004), by rule and without a model.

"What are my sync alerts?", "alerts for Shop", "is Shop in sync?", "what is out of sync?", "which project has the
most alerts?", "show only CI alerts", "is deploy in sync?", "is production behind?", "what is failing where?": the
answer reads the kept investigation (kernel/agent_drift.py ``investigate_sync``, read again at most once a minute
while the records stand, FR-PRF1) through kernel/sync_alerts.py, so it says what the top bar's bell says:

- inside a project, or with a project named (its title or id), that project's alerts only; else every project's,
  grouped per project, worst first, each with its count;
- each alert with what it is, its route and its control as a step (Take me there), and the question its own ask
  names as a follow-up; when the alerts were read;
- the next step from real state: the first critical alert's place, and Investigate now (``investigate_sync``),
  which the person confirms, signed. With none: "synced and calm", with when it was read; a project never read is
  not said to be calm.

Not its questions: "is it in sync with origin?" (FR-RPJ1, kernel/upstream_chat.py), a coding agent's, the Board's,
a plan's or a vault's sync, what to monitor, "is <a name that is no project> in sync?", and writes ("set up",
"log", "record an alert"): those fall through to their own answers. Across projects, each project's count is over
all its alerts, past the investigation's first 30 too (kernel/sync_alerts.py ``grouped``).
"""

from __future__ import annotations

import re
from typing import Any

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "investigate_sync": ("Investigate the project's sync now", "POST", "/api/projects/{pid}/investigate/sync", (),
                         (), "sync_alerts_investigate"),
}
ASKS = re.compile(
    r"\b(?:live\s+|my\s+|the\s+)?(?:sync|deploy(?:ment)?|ci|ci/cd)\s+alerts?\b|\balerts?\s+(?:for|in|on|per)\b"
    r"|\bwhat\s+are\s+(?:my|the|our)\s+alerts\b|\bwhich\s+projects?\s+(?:has|have)\s+the\s+most\s+alerts\b"
    r"|\bshow\s+(?:me\s+)?(?:only\s+)?(?:the\s+)?[\w/ -]{0,20}alerts\b"
    r"|\bis\s+(?:the\s+)?(?:deploy(?:ment)?|production|prod|staging)\s+(?:in\s+sync|behind|up\s+to\s+date)\b"
    r"|\bdeploy(?:ment)?\s+(?:in\s+sync|sync|behind)\b|\bwhat\s+is\s+failing\s+where\b|\bdev[- ]to[- ]deploy\b",
    re.IGNORECASE)
# "What is out of sync?" and "is Shop in sync?" are the alerts' only when no other answerer's subject is named, and
# "is <name> in sync?" only when the name is a project's (``_named``).
OUT_OF_SYNC = re.compile(r"\bout\s+of\s+sync\b", re.IGNORECASE)
NAMED = re.compile(r"\bis\s+(?P<named>[\w .'-]{2,60}?)\s+in\s+sync\b", re.IGNORECASE)
# Another answerer's subject: upstream code (FR-RPJ1), a coding agent's sync and rules (FR-LND2, AGR1), the Board
# and the plan, a vault, what to monitor.
OTHERS = re.compile(r"\b(?:upstream|origin|remote|github|agents?|claude|codex|cursor|copilot|board|plan|vault"
                    r"|monitor\w*|what\s+to\s+watch|keep\s+track)\b", re.IGNORECASE)
DEPLOY = re.compile(r"\b(?:deploy\w*|production|prod|staging|failing\s+where|behind)\b", re.IGNORECASE)
# "set up alerts for failing checks" is an automation's; "log a monitoring alert on checkout" a signal's (SIG1).
WRITES = re.compile(r"\b(?:set\s*up|create|add|configure|subscribe|turn\s+(?:on|off)|enable|disable|mute|notify"
                    r"|send|log|record|raise|file|report|post)\b", re.IGNORECASE)
PREFIX = re.compile(r"^\[UI focus[^\]]*\]\s*")
CONTROL = "sync_alerts"
SHOWN_PROJECTS = 6
SHOWN_ALERTS = 3


def asks(question: str) -> bool:
    """Whether the words ask about the live sync alerts: never a write, and "is it in sync?" stays the upstream
    answer's (kernel/upstream_chat.py)."""
    from kernel import upstream_chat

    q = question or ""
    if WRITES.search(q) or upstream_chat.ASKS.search(q):
        return False
    return bool(ASKS.search(q)) or bool((OUT_OF_SYNC.search(q) or NAMED.search(q)) and not OTHERS.search(q))


def _takes(factory: Any, question: str) -> bool:
    return asks(question) and not question.lstrip().startswith("[UI focus") and _names_project(factory, question)


def _names_project(factory: Any, question: str) -> bool:
    """For "is <name> in sync?" alone: the name is a project's, by its title or its id."""
    if ASKS.search(question) or OUT_OF_SYNC.search(question):
        return True
    found = NAMED.search(question)
    return found is not None and _named(factory, found.group("named")) is not None


def _named(factory: Any, question: str) -> Any | None:
    """The project the words name, by its title or its id (the longest name found), or None."""
    low = f" {question.lower()} "
    best = None
    for p in factory.projects():
        if p.pid.startswith("_") or p.meta.get("archived"):
            continue
        for name in {str(p.meta.get("title") or ""), p.pid}:
            if len(name) >= 3 and re.search(rf"(?<![\w-]){re.escape(name.lower())}(?![\w-])", low):
                if best is None or len(name) > best[0]:
                    best = (len(name), p)
    return best[1] if best else None


def _scope(factory: Any, question: str, project: Any) -> Any | None:
    named = _named(factory, question)
    if named is not None:
        return named
    return project if project is not None and not project.pid.startswith("_") else None


def _category(question: str) -> set[str] | None:
    from kernel import sync_alerts

    if DEPLOY.search(question):
        return {"deploy", "deploy_drift"}
    cat = sync_alerts.category_of(question) if re.search(r"\balerts?\b", question, re.IGNORECASE) else None
    return {cat} if cat else None


def followup(alert: dict[str, Any]) -> str:
    """The question an alert's own ask names, without its focus prefix."""
    return PREFIX.sub("", str(alert.get("ask_prompt") or "")).strip()


def _step(alert: dict[str, Any]) -> dict[str, Any]:
    from kernel import sync_alerts

    return {"text": f"{alert['title']}: {alert.get('detail') or ''}".strip().rstrip(":"),
            "navigate": {"route": alert["route"], "control": sync_alerts.control_of(alert)},
            "label": alert.get("project_title") or alert["project"], "do": f"{alert['project']}:{alert['category']}"}


def _project_lines(groups: list[dict[str, Any]], across: bool) -> list[str]:
    lines = []
    for g in groups[:SHOWN_PROJECTS]:
        if across:
            lines.append(f"{g['title']}: {g['count']} alert(s), the worst {g['worst']}")
        for a in g["alerts"][:SHOWN_ALERTS]:
            blocks = ", blocks work" if a.get("blocking") else ""
            lines.append(f"- [{a['severity']}{blocks}] {a['title']}: {a.get('detail') or ''}".rstrip(": "))
        shown = min(len(g["alerts"]), SHOWN_ALERTS)
        if g["count"] > shown:
            lines.append(f"- and {g['count'] - shown} more in the bell")
    if len(groups) > SHOWN_PROJECTS:
        lines.append(f"And {len(groups) - SHOWN_PROJECTS} more project(s) with alerts: open the bell.")
    return lines


def _calm(data: dict[str, Any], target: Any, kinds: set[str] | None) -> str:
    what = "deploy alerts" if kinds and kinds <= {"deploy", "deploy_drift"} else "alerts of that kind" if kinds \
        else "alerts"
    if not data.get("checked_projects"):
        return "There is no project to check yet, so nothing is said to be in sync: add or adopt one first."
    if target is not None:
        title = target.meta.get("title") or target.pid
        return f"{title} looks synced and calm: no {what} (read {data.get('at')})."
    return f"All {data['checked_projects']} project(s) look synced and calm: no {what} (read {data.get('at')})."


def _proposal(factory: Any, target: Any, persona: str) -> list[dict[str, Any]]:
    from kernel import assistant_ops

    if target is None:
        return []
    found = assistant_ops.proposal(factory, "investigate_sync", {"project": target.pid}, persona=persona,
                                   project=target, summary=f"Investigate {target.meta.get('title') or target.pid} now")
    return [found | {"why": "Read its IDE, CI/CD, deploy and people-in-the-loop sync again now"}] if found else []


def _kept(data: dict[str, Any], kinds: set[str] | None) -> list[dict[str, Any]]:
    """Every group, each counted over all its alerts (past the list's first 30 too); with kinds asked for, only
    those kinds, each group recounted from the list, and a group left with none dropped."""
    if kinds is None:
        return list(data["projects"])
    out = []
    for g in data["projects"]:
        rows = [a for a in g["alerts"] if kinds is None or a["category"] in kinds]
        if rows:
            out.append(g | {"alerts": rows, "count": len(rows)})
    return out


def _read_line(data: dict[str, Any], kinds: set[str] | None) -> str:
    """When the alerts were read; with kinds asked for and the list cut to its first 30, that only those were
    filtered (each project's count with every kind is over all its alerts)."""
    listed = sum(len(g["alerts"]) for g in data["projects"])
    counted = sum(int(r.get("count") or 0) for r in data["by_project"].values())
    cut = " Only the first 30 alerts were filtered: the bell filters every one." if kinds and counted > listed else ""
    return f"Read {data.get('at')}.{cut}"


def _head(target: Any, data: dict[str, Any]) -> str:
    return (f"{target.meta.get('title') or target.pid}: " if target is not None else "") + str(data["headline"])


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Ask Rihma's answer about the live sync alerts, by rule; None when the words ask something else."""
    q = question or ""
    if not _takes(factory, q):
        return None
    from kernel import sync_alerts

    target = _scope(factory, q, project)
    kinds = _category(q)
    data = sync_alerts.grouped(factory, target, persona=persona)
    groups = _kept(data, kinds)
    alerts = [a for g in groups for a in g["alerts"]]
    if not alerts:
        return _out(_calm(data, target, kinds), {"route": _home(target), "control": CONTROL}, [], [], [])
    first = next((a for a in alerts if a["severity"] == "critical"), alerts[0])
    lines = [_head(target, data), *_project_lines(groups, target is None), _read_line(data, kinds),
             f"Next: {first['title']} ({first['route']})."]
    asks_next = list(dict.fromkeys(filter(None, map(followup, alerts[:SHOWN_ALERTS]))))
    nav = {"route": first["route"], "control": sync_alerts.control_of(first)}
    propose = _proposal(factory, target or factory.project(first["project"]), persona)
    return _out("\n".join(lines), nav, [_step(a) for a in alerts[:SHOWN_ALERTS]], propose, asks_next,
                alerts=sum(g["count"] for g in groups), projects=[g["project"] for g in groups])


def _home(target: Any) -> str:
    return f"#/p/{target.pid}/overview" if target is not None else "#/home"


def _out(text: str, nav: dict[str, Any], steps: list, propose: list, asks_next: list, **more: Any) -> dict[str, Any]:
    return {"answer": text, "navigate": nav, "steps": steps, "propose": propose, "followups": asks_next,
            "dropped": [], "sources": [], "by": "rule", "matches": ["sync_alerts"], "sync_alerts": more}


__all__ = ["OPS", "answer", "asks", "followup"]
