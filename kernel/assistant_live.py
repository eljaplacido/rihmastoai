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
from kernel import devboard, local_agents, native_sources, wip

COMMITS_SHOWN = 8
CHANNEL_SHOWN = 8
NATIVE_SHOWN = 8
HANDOFF_LIMIT = 1200
HANDOFF_PATHS = ("docs/agents/HANDOFF.md", "HANDOFF.md", "docs/HANDOFF.md")
CLOSED_FINDINGS = frozenset(("closed", "fixed", "resolved", "done", "wontfix"))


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
        return {"measured": False, "why": "work in progress could not be read"}
    if not w.get("measured"):
        return {"measured": False, "why": w.get("why")}
    return {"measured": True, "path": str(w.get("path") or ""), "branch": w.get("branch"), "said": w.get("said"),
            "changed": (w.get("work") or {}).get("total", 0),
            "areas": [a["area"] for a in (w.get("areas") or [])[:5]]}


def _local_agents_part(project: Any) -> dict[str, Any]:
    try:
        la = local_agents.scan(project)
    except (OSError, ValueError, RuntimeError):
        return {"measured": False, "sessions": [], "cannot_see": ["local IDE/terminal traces could not be read"]}
    keys = ("harness_label", "active", "last_active_at", "branch", "title", "last_prompt", "tools", "files_touched")
    compact = [{k: s.get(k) for k in keys if s.get(k) not in (None, [], {})} for s in (la.get("sessions") or [])[:5]]
    return {"measured": bool(la.get("measured")), "working_copy": la.get("working_copy"),
            "active_count": la.get("active_count", 0), "harnesses": la.get("harnesses") or {},
            "sessions": compact, "cannot_see": la.get("cannot_see") or []}


def _native_part(project: Any) -> dict[str, Any]:
    if not native_sources.applies(project):
        return {"applies": False}
    mapped = native_sources.active(project)
    if not mapped:
        return {"applies": True, "mapped": 0,
                "note": "project's own sources (roadmap, issues, tests) are not mapped yet in Sources"}
    last = native_sources.latest_read(project) or {}
    tasks = last.get("tasks") or []
    open_tasks = [t for t in tasks if not t.get("done")]
    findings = [f for f in (last.get("findings") or []) if str(f.get("status") or "").lower() not in CLOSED_FINDINGS]
    return {"applies": True, "mapped": len(mapped), "read_at": last.get("at"),
            "tasks_total": len(tasks), "tasks_open": len(open_tasks),
            "open_tasks": [{"ref": t.get("ref"), "title": str(t.get("title") or "")[:120], "status": t.get("status"),
                            "path": t.get("path")} for t in open_tasks[:NATIVE_SHOWN]],
            "open_findings": len(findings),
            "findings": [{"id": f.get("id"), "title": str(f.get("title") or "")[:120], "severity": f.get("severity"),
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
        return {"tracked": 0, "pipelines": pipes["detected"], "note": "deployment destinations could not be read"}
    items = v.get("items") or []
    active = [{"label": i.get("label"), "group": i.get("group"), "environment": i.get("environment"),
               "state": i.get("state"), "url": i.get("url")}
              for i in items if i.get("state") in ("delivered", "healthy", "failing", "configured")]
    if not active:
        return {"tracked": 0, "total_planned": len(items), "pipelines": pipes["detected"],
                "local_preview": "Available via local-process road or localhost preview before any cloud endpoint.",
                "note": "no live cloud target or runtime probe is attached yet; offer local preview/emulation on "
                        "localhost or attaching a cloud road/probe (AWS, Azure, GCP, GitHub Actions, Azure DevOps)"}
    return {"tracked": len(active), "pipelines": pipes["detected"], "destinations": active[:6]}


def _gaps(project: Any, w: dict[str, Any], la: dict[str, Any], nat: dict[str, Any],
          commits: list[dict[str, Any]], channel: list[dict[str, Any]], dep: dict[str, Any]) -> list[str]:
    gaps: list[str] = []
    if not commits and native_sources.applies(project):
        gaps.append("no commits read from the project repository yet")
    if not w.get("measured") and w.get("why"):
        gaps.append(f"cannot see uncommitted local work: {w['why']}")
    for item in la.get("cannot_see") or []:
        if item not in gaps:
            gaps.append(item)
    if nat.get("applies") and nat.get("mapped") == 0:
        gaps.append("project's own roadmap/issues/test files are not mapped yet (map them in Sources so Rihmasto "
                    "tracks them on the Board)")
    if not channel:
        gaps.append("no agent channel progress posts recorded yet")
    if dep.get("tracked", 0) == 0 and dep.get("note"):
        gaps.append(dep["note"])
    return gaps


def _origin_refs(project: Any, w: dict[str, Any], nat: dict[str, Any],
                 dep: dict[str, Any], handoff: dict[str, Any] | None) -> list[str]:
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


def gather(project: Any) -> dict[str, Any]:
    """Live context block attached to ``snap['project']`` for Ask Rihma's AI model."""
    commits = _commits(project)
    channel = _channel(project)
    w = _wip_part(project)
    la = _local_agents_part(project)
    nat = _native_part(project)
    dep = _deployment_part(project)
    handoff = _repo_handoff(project)
    gaps = _gaps(project, w, la, nat, commits, channel, dep)
    out: dict[str, Any] = {"recent_commits": commits, "channel_recent": channel, "wip": w,
                           "local_agents": la, "native_sources": nat, "deployment_reach": dep,
                           "origin_refs": _origin_refs(project, w, nat, dep, handoff),
                           "visibility_gaps": gaps}
    if handoff is not None:
        out["repo_handoff"] = handoff
    return out


__all__ = ["gather"]
