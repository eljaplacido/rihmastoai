"""Connect all, in one signed batch (FR-SWM2-AC-4): every swarm fix across projects as one plan.

The swarm offers a fix per tool and per case (kernel/scorecard_swarm.py: Connect Claude Code or Cursor, where its
sessions cannot hear or before the first one; kernel/scorecard_swarm_more.py: Set up Codex, OpenCode, the Antigravity
CLI). ``all_fixes`` merges them into one plan: every fix id, every project it fits (archived projects left out), what
each writes per project, and the count per tool and project. ``proposal`` is one ``apply_fixes`` a person confirms
once; kernel/fixes.py applies each fix only where it fits, in one batch on Jobs. Reading only here.
"""

from __future__ import annotations

from typing import Any

from kernel.agent_sessions import plural


def _fixes(factory: Any, project: Any = None) -> list[Any]:
    from kernel import scorecard_swarm, scorecard_swarm_more

    return list(scorecard_swarm.provide(factory, project)) + list(scorecard_swarm_more.provide(factory, project))


def all_fixes(factory: Any, project: Any = None) -> dict[str, Any]:
    """Every swarm fix as one plan, for one project or every project."""
    from kernel.project_archive import is_archived

    ids: list[str] = []
    pids: list[str] = []
    writes: dict[str, list[str]] = {}
    rows: list[dict[str, Any]] = []
    sessions = 0
    for fix in _fixes(factory, project):
        mine = [pid for pid in fix.projects if not is_archived(factory.project(pid))]
        if not mine:
            continue
        ids.append(fix.id)
        sessions += int((fix.evidence or {}).get("sessions") or 0)
        for pid in mine:
            if pid not in pids:
                pids.append(pid)
            writes.setdefault(pid, []).extend((fix.writes or {}).get(pid) or [])
            title = factory.project(pid).meta.get("title") or pid
            rows.append({"project": pid, "title": title, "fix": fix.id, "tool": fix.kind.removeprefix("connect_"),
                         "label": fix.title, "writes": (fix.writes or {}).get(pid) or []})
    said = (f"{plural(len(rows), 'connection')} to make in {plural(len(pids), 'project')}" if rows else
            "Nothing to connect: every coding agent Rihma sees hears a nudge, or none works in its folder yet")
    return {"fixes": ids, "projects": pids, "writes": writes, "rows": rows, "sessions": sessions, "said": said}


def proposal(factory: Any, persona: str, project: Any = None, plan: dict[str, Any] | None = None
             ) -> dict[str, Any] | None:
    """One ``apply_fixes`` holding every swarm fix id and project, or None when nothing is to connect."""
    from kernel import assistant_ops

    plan = plan or all_fixes(factory, project)
    if not plan["fixes"]:
        return None
    where = (project.meta.get("title") or project.pid) if project is not None else plural(len(plan["projects"]),
                                                                                          "project")
    return assistant_ops.proposal(factory, "apply_fixes", {"fixes": plan["fixes"], "projects": plan["projects"]},
                                  persona=persona, project=project,
                                  summary=f"Connect all agents: {plural(len(plan['rows']), 'connection')} in {where}")


__all__ = ["all_fixes", "proposal"]
