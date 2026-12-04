"""Live project reality for Ask Rihma's AI snapshot (kernel/assistant_snapshot.py).

Gives the assistant model a true picture of what is happening right now in a project — commits, recent agent channel
posts, uncommitted work in progress, local IDE/terminal agent sessions (Claude Code, Cursor, Codex), the project's
own mapped sources (issues, roadmap tasks, test runs), and a compact excerpt of the repository's own handoff file —
along with an explicit ``visibility_gaps`` list whenever Rihmasto cannot reach an IDE, working copy, or repo source.
Read-only; nothing is written.
"""

from __future__ import annotations

import subprocess
from typing import Any

from kernel import agent_channel as ch
from kernel import agent_sessions, devboard, finding_state, native_sources, wip

COMMITS_SHOWN = 8
CHANNEL_SHOWN = 8
NATIVE_SHOWN = 8
HANDOFF_LIMIT = 1200
HANDOFF_PATHS = ("docs/agents/HANDOFF.md", "HANDOFF.md", "docs/HANDOFF.md")


def _commits(project: Any) -> list[dict[str, Any]]:
    got = devboard.commits(project)
    if not got.get("measured"):
        return []
    return [{"sha": c["short"], "at": c["at"], "author": c["author"], "subject": c["subject"][:140]}
            for c in (got.get("items") or [])[:COMMITS_SHOWN]]


def _channel(project: Any) -> list[dict[str, Any]]:
    rows = ch.read(project).get("messages") or []
    out = []
    for m in rows[-CHANNEL_SHOWN:]:
        who = m.get("author") or {}
        name = who.get("name") or who.get("role") or who.get("kind") or "unknown"
        text = " ".join(str(m.get("text") or "").split())[:280]
        out.append({"id": m.get("id"), "at": m.get("at"), "who": name, "harness": who.get("harness"),
                    "kind": m.get("kind"), "text": text})
    return out


def _wip_part(project: Any) -> dict[str, Any]:
    try:
        w = wip.read(project)
    except (OSError, ValueError, RuntimeError):
        return {"measured": False, "why": "unreadable"}
    if not w.get("measured"):
        return {"measured": False, "why": w.get("why")}
    return {"measured": True, "path": str(w.get("path") or ""), "branch": w.get("branch"), "said": w.get("said"),
            "changed": (w.get("work") or {}).get("total", 0),
            "areas": [a["area"] for a in (w.get("areas") or [])[:5]]}


def _local_agents_part(project: Any) -> dict[str, Any]:
    la = agent_sessions.project_view(project)      # the source the Swarm reads
    keys = ("harness_label", "active", "last_active_at", "branch", "title", "last_prompt", "tools", "files_touched")
    compact = [{k: s.get(k) for k in keys if s.get(k) not in (None, [], {})} for s in (la.get("sessions") or [])[:5]]
    out: dict[str, Any] = {"measured": bool(la.get("measured"))}
    if la.get("active_count"):
        out["active_count"] = la["active_count"]
    if la.get("working_copy"):
        out["working_copy"] = la["working_copy"]
    if compact:
        out["sessions"] = compact
    if la.get("cannot_see"):
        out["cannot_see"] = la["cannot_see"][:2]
    return out


def _native_part(project: Any) -> dict[str, Any]:
    if not native_sources.applies(project):
        return {}
    mapped = native_sources.active(project)
    if not mapped:
        return {"mapped": 0}
    last = native_sources.latest_read(project) or {}
    tasks = last.get("tasks") or []
    open_tasks = [t for t in tasks if not t.get("done")]
    findings = finding_state.open_of(last.get("findings"))
    return {"mapped": len(mapped), "read_at": last.get("at"), "tasks_total": len(tasks), "tasks_open": len(open_tasks),
            "open_tasks": [{"ref": t.get("ref"), "title": str(t.get("title") or "")[:100], "status": t.get("status"),
                            "path": t.get("path")} for t in open_tasks[:NATIVE_SHOWN]],
            "open_findings": len(findings),
            "findings": [{"id": f.get("id"), "title": str(f.get("title") or "")[:100], "severity": f.get("severity"),
                          "status": f.get("status")} for f in findings[:NATIVE_SHOWN]]}


def _repo_handoff(project: Any) -> dict[str, Any] | None:
    if not native_sources.applies(project):
        return None
    try:
        repo, rev = native_sources.where(project)
    except (OSError, ValueError, RuntimeError):
        return None
    for rel in HANDOFF_PATHS:
        try:
            done = subprocess.run(["git", "--git-dir", str(repo), "show", f"{rev}:{rel}"], capture_output=True,
                                  text=True, encoding="utf-8", errors="replace", timeout=5, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
        if done.returncode == 0 and done.stdout.strip():
            body = done.stdout.strip()
            return {"path": rel, "revision": rev[:12],
                    "excerpt": body[:HANDOFF_LIMIT] + ("..." if len(body) > HANDOFF_LIMIT else "")}
    return None


def _deployment_part(project: Any) -> dict[str, Any]:
    """Upward reach: where this capability runs, external CI/CD pipelines, and local preview options."""
    from kernel import mycelium

    pipes = mycelium.ci_pipelines(project)
    try:
        from kernel import destinations

        v = destinations.view(project)
    except (OSError, ValueError, RuntimeError):
        return {"tracked": 0}
    items = v.get("items") or []
    active = [{"label": i.get("label"), "group": i.get("group"), "environment": i.get("environment"),
               "state": i.get("state"), "url": i.get("url")}
              for i in items if i.get("state") in ("delivered", "healthy", "failing", "configured")]
    out: dict[str, Any] = {"tracked": len(active)}
    if pipes["detected"]:
        out["pipelines"] = pipes["detected"]
    if active:
        out["destinations"] = active[:6]
    return out


def _gaps(project: Any, w: dict[str, Any], la: dict[str, Any], nat: dict[str, Any],
          commits: list[dict[str, Any]], dep: dict[str, Any]) -> list[str]:
    gaps: list[str] = []
    if not commits and native_sources.applies(project):
        gaps.append("no repo commits read yet")
    if not la.get("measured"):
        gaps.append("no local checkout for IDE/WIP tracing")
    elif not la.get("sessions"):
        gaps.append("no local IDE sessions found")
    if nat.get("mapped") == 0:
        gaps.append("repo roadmap/issues not mapped in Sources")
    if dep.get("tracked", 0) == 0:
        gaps.append("no cloud target yet (local preview or probe available)")
    return gaps


def _origin_refs(project: Any, w: dict[str, Any], dep: dict[str, Any],
                 handoff: dict[str, Any] | None) -> list[str]:
    """Origin file paths and URLs Rihma can cite directly so every reference traces back to its source."""
    refs: list[str] = []
    if w.get("measured") and w.get("path"):
        refs.append(f"working_copy:{w['path']}")
    if handoff and handoff.get("path"):
        refs.append(f"handoff:{handoff['path']}")
    for p in (dep.get("pipelines") or [])[:4]:
        for fp in (p.get("files") or [])[:2]:
            refs.append(f"ci:{fp}")
    for d in (dep.get("destinations") or [])[:4]:
        if d.get("url"):
            refs.append(f"endpoint:{d['url']}")
    for s in native_sources.active(project)[:4]:
        if s.get("glob"):
            refs.append(f"source:{s['glob']}")
    return refs[:16]


def _finding_item(c: dict[str, Any]) -> dict[str, Any]:
    from kernel.assess_headline import said

    ev = [str(e.get("file") or e.get("fact") or "")[:90] for e in (c.get("evidence") or [])[:2]
          if isinstance(e, dict)]
    return {"id": c.get("id"), "severity": c.get("severity"), "perspective": c.get("perspective"),
            "title": str(c.get("title") or "")[:100], "said": said(c)[:160],
            "summary": str(c.get("summary") or "")[:160],
            "suggestion": str(c.get("suggestion") or "")[:140], "evidence": [x for x in ev if x]}


def _open_rows(project: Any) -> list[dict[str, Any]]:
    """The latest assessment's failed checks and proposals, not marked not relevant, as the assessment keeps them."""
    try:
        from kernel.assess_cards import view as assessment_view

        latest = assessment_view(project).get("latest")
    except (OSError, ValueError, RuntimeError, KeyError):
        return []
    if not isinstance(latest, dict):
        return []
    return [c for c in (latest.get("checks") or []) + (latest.get("proposals") or [])
            if isinstance(c, dict) and c.get("verdict") == "failed" and not c.get("dismissed")]


def _assessment_part(project: Any) -> list[dict[str, Any]]:
    """Top open assessment findings so Ask Rihma can explain impact, relevance, and recommend decisions."""
    return [_finding_item(c) for c in _open_rows(project)[:8]]


def open_findings(project: Any) -> list[dict[str, Any]]:
    """Every open finding of the latest assessment: first those its headline says to act on, in its priority order
    as Start here and the Board name them, then the rest most severe first (FR-ASK1, SW-ask-do-6)."""
    from kernel.start_here import SEVERITY
    from kernel.start_here_facts import _headline

    try:
        act = list(_headline(project)[0].get("act_ids") or [])
    except (OSError, ValueError, RuntimeError, KeyError):
        act = []
    rows = sorted(_open_rows(project), key=lambda c: (act.index(c.get("id")) if c.get("id") in act else len(act),
                                                      SEVERITY.get(str(c.get("severity") or "").lower(), 5)))
    return [_finding_item(c) for c in rows]


def _gate_reason(last: dict[str, Any], gate: dict[str, Any]) -> str:
    """Why the last round failed: the gate's objections, else its signals that did not pass, else the round's reason."""
    objections = [str(o) for o in (gate.get("objections") or []) if str(o).strip()]
    if objections:
        return "; ".join(objections)
    bad = [s for s in (gate.get("signals") or []) if isinstance(s, dict) and s.get("verdict") not in (None, "passed")]
    if bad:
        return "; ".join(f"{s.get('name')}: {s.get('detail') or s.get('verdict')}" for s in bad)
    return str(last.get("reason") or "")


def _blocked_row(tid: str, t: dict[str, Any], title: str, esc: dict[str, Any]) -> dict[str, Any]:
    rounds = t.get("rounds") or []
    last: dict[str, Any] = rounds[-1] if rounds and isinstance(rounds[-1], dict) else {}
    raw_gate = last.get("gate")
    gate: dict[str, Any] = raw_gate if isinstance(raw_gate, dict) else {}
    return {
        "task": tid, "title": title[:90], "status": t.get("status"),
        "rounds": len(rounds), "last_gate": gate.get("verdict"),
        "reason": _gate_reason(last, gate)[:160],
        "card": t.get("card") or esc.get("id"), "verdicts": list(esc.get("verdicts") or [])[:5],
    }


def _task_titles(project: Any) -> dict[str, str]:
    """Each task's title by its id, from the contract (which keeps no task's state)."""
    tasks = (project.read("contract.json", None) or {}).get("tasks") or []
    return {str(t.get("id") or ""): str(t.get("title") or "") for t in tasks if isinstance(t, dict)}


def _escalations(project: Any) -> dict[str, dict[str, Any]]:
    from kernel.canon import Canon

    return {str((c.get("refs") or {}).get("task") or ""): c
            for c in Canon(project).cards(state="open") if c.get("kind") == "escalation"}


def _blocked_tasks_part(project: Any) -> list[dict[str, Any]]:
    """Escalated or failing tasks with their failure reason and open escalation card details (M-022). A task's
    state lives in tasks.json keyed by its id (kernel/dispatch.py); the contract gives its title only."""
    state = project.read("tasks.json", {}) or {}
    if not isinstance(state, dict):
        return []
    blocked = [(str(tid), t) for tid, t in state.items()
               if isinstance(t, dict) and t.get("status") in ("escalated", "stopped", "failed")]
    if not blocked:
        return []
    titles, by_task = _task_titles(project), _escalations(project)
    blocked.reverse()  # tasks.json keeps the order the tasks were first built in: the latest first
    return [_blocked_row(tid, t, titles.get(tid, ""), by_task.get(tid) or {}) for tid, t in blocked[:5]]


def gather(project: Any) -> dict[str, Any]:
    """Live context block attached to ``snap['project']`` for Ask Rihma's AI model."""
    commits = _commits(project)
    channel = _channel(project)
    w = _wip_part(project)
    la = _local_agents_part(project)
    nat = _native_part(project)
    dep = _deployment_part(project)
    handoff = _repo_handoff(project)
    findings = _assessment_part(project)
    blocked = _blocked_tasks_part(project)
    refs = _origin_refs(project, w, dep, handoff)
    gaps = _gaps(project, w, la, nat, commits, dep)
    out: dict[str, Any] = {}
    if commits:
        out["recent_commits"] = commits
    if channel:
        out["channel_recent"] = channel
    if w.get("measured"):
        out["wip"] = w
    if la.get("measured") or la.get("sessions"):
        out["local_agents"] = la
    if nat:
        out["native_sources"] = nat
    if findings:
        out["assessment_findings"] = findings
    if blocked:
        out["blocked_tasks"] = blocked
    if dep.get("tracked") or dep.get("pipelines"):
        out["deployment_reach"] = dep
    if refs:
        out["origin_refs"] = refs
    if handoff is not None:
        out["repo_handoff"] = handoff
    if gaps:
        out["visibility_gaps"] = gaps
    return out


__all__ = ["gather"]
