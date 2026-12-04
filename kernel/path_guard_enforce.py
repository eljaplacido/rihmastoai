"""The path guard enforced, at the agent and at the gate (FR-PTH1): not only a report after the fact.

kernel/path_guard.py keeps a project's declared allowed and forbidden path globs. Here they act:

- **at the agent**: ``write_cache`` keeps ``<project>/path_guard.json`` (the globs and the project's folders on this
  computer), the small file Rihmasto's live hook reads on each Claude Code tool call with json, os and fnmatch only
  (kernel/agent_hook_fast.py). An Edit, Write, MultiEdit or NotebookEdit of a forbidden path is denied before it runs
  ("ask a person for an escalation in the agent channel"); one outside the allowed paths is asked of the person.
  ``record`` puts ``path_guard_blocked`` on the ledger (the glob and the session, never the file's content). A hook
  that cannot read the guard lets the edit run: a hook never stands in the agent's way, and ``enforced`` says which
  folders have the hook (a folder connected before the hook existed says 'reconnect to enforce');
- **at the gate**: ``at_gate`` adds a ``path_guard`` violation to Rihmasto's gate (kernel/gate_external.py) when the
  change base..head touches a forbidden glob, the same as a protected path, unless an approved enforcement card names
  that commit.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

FILE = "path_guard.json"
EVENT = "PreToolUse"


def _roots(project: Any) -> list[str]:
    from kernel import project_origin

    try:
        return [str(f["path"]) for f in project_origin.folders(project) if f.get("here")]
    except (OSError, ValueError, KeyError):
        return []


def write_cache(project: Any) -> Path | None:
    """Keep the hook's cache in step with the policy (removed when nothing is declared); its path or None."""
    from kernel import path_guard

    pol = path_guard.policy(project)
    path = project.path(FILE)
    if not pol["configured"]:
        path.unlink(missing_ok=True)
        return None
    doc = {"allowed": pol["allowed_paths"], "forbidden": pol["forbidden_paths"], "roots": _roots(project)}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc), encoding="utf-8")
    os.replace(tmp, path)
    return path


def record(home: str | Path, pid: str, session: str, decision: str, glob: str) -> None:
    """The ledger's record of an edit the guard answered at the agent: the glob and the session, never content."""
    from kernel.store import Factory

    Factory(home).project(pid).log("path_guard_blocked", {"decision": decision, "glob": str(glob)[:200],
                                                          "session": str(session or "")[:36]})


def enforced(project: Any) -> dict[str, Any]:
    """Whether the guard is enforced on the connected sessions: per folder on this computer, whether Rihmasto's
    before-a-tool-call hook is there."""
    from kernel import ide_connect, path_guard

    pol = path_guard.policy(project)
    folders = [{"folder": r, "enforced": EVENT in ide_connect.live_events(Path(r), project.pid)}
               for r in _roots(project)]
    on = [f for f in folders if f["enforced"]]
    if not pol["configured"]:
        said = "No path guard is declared: nothing to enforce."
    elif not folders:
        said = "Not measured: the project's folders are not on this computer, so no hook here can enforce it."
    elif len(on) == len(folders):
        said = "Enforced on connected sessions: an edit of a forbidden path is denied before it runs."
    else:
        said = (f"Reconnect to enforce: {len(folders) - len(on)} of {len(folders)} folders have no before-a-tool-call "
                "hook (Connect it again; a session started after that is guarded).")
    every = bool(pol["configured"] and folders and len(on) == len(folders))
    return {"configured": pol["configured"], "enforced": every,
            "folders": folders, "said": said, "cache": project.path(FILE).is_file()}


def forbidden_hits(project: Any, changed: list[str]) -> list[dict[str, str]]:
    """The changed paths that hit a forbidden glob, each with the glob."""
    from kernel import path_guard

    pol = path_guard.policy(project)
    out = []
    for f in changed:
        rel = str(f).replace("\\", "/").lstrip("./")
        hit = next((g for g in pol["forbidden_paths"] if path_guard._matches_any(rel, [g])), None)
        if hit:
            out.append({"path": rel, "glob": hit})
    return out


def _approved_for(project: Any, head: str) -> str | None:
    from kernel.canon import Canon

    short = str(head)[:12]
    for c in Canon(project).cards(state=None, kind="enforcement"):
        text = json.dumps([c.get("title"), c.get("refs")], ensure_ascii=False)
        if short in text and (c.get("decision") or {}).get("verdict") == "approve":
            return str(c["id"])
    return None


def at_gate(project: Any, work: Path, base: str, head: str, result: Any) -> Any:
    """Rihmasto's gate with the path guard: a forbidden path changed in base..head is a violation (re-concluded),
    unless an approved enforcement card names the commit."""
    from kernel.attach import git
    from kernel.gate import Signal, _conclude

    changed = git(work, "diff", "--name-only", base, head, check=False).splitlines()
    hits = forbidden_hits(project, changed)
    if not hits:
        return result
    card = _approved_for(project, head)
    paths = ", ".join(f"{h['path']} ({h['glob']})" for h in hits[:10])
    if card:
        result.signals.append(Signal("path_guard", "passed", {"paths": hits, "card": card},
                                     f"forbidden paths changed, approved by {card}: {paths}"))
    else:
        result.signals.append(Signal("path_guard", "violation", {"paths": hits},
                                     "the change touches paths the project's path guard forbids: " + paths))
    result.objections = []
    return _conclude(result)


__all__ = ["FILE", "at_gate", "enforced", "forbidden_hits", "record", "write_cache"]
