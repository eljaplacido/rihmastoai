"""Reading a project's data source again (FR-DAT2-AC-1): which signed operation reads each source, what it reads,
from where, and what it writes, so the confirmation says it before anything is done.

``REREAD`` names the operation per source (kernel/assistant_ops.py ``OPS``) and its button's words; kernel/
data_sources.py reads it for each row's ``reread`` and ``fix``. Besides the code, its structure, its own plans and
its assessment, two sources are read again here:

- **the folder map** (material.json): ``reread_material`` reads the project's code again where it lives (an adopted
  project's repository as last fetched, an attached repository's branch, else the folder it was scanned from) by the
  same rules as the first scan, keeps the new map with its revision, and records ``material_scanned`` signed. A
  folder not on this computer is said as not measured, never as failed;
- **the AI tool conventions** (agent_context.json): ``record_agent_rules`` (kernel/agent_rules_view.py) records the
  rules the coding agents read from the code now.

Both are taken once, so they are offered as a fix only when the code moved on since they were read (``BEHIND_ONLY``).
Nothing is sent to a model.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

# source -> (the signed operation that reads it again, the button's words)
REREAD: dict[str, tuple[str, str]] = {
    "repository": ("sync_upstream", "Sync its code now"),
    "structure": ("align_scan", "Read its code's structure again"),
    "own_plans": ("read_sources", "Read its own plans again"),
    "assessment": ("run_assessment", "Assess its code again"),
    "material": ("reread_material", "Read its folder map again"),
    "conventions": ("record_agent_rules", "Read its AI tool rules again"),
}
# Sources taken once (kernel/data_sources.py ``taken_once``): a fix only when the code moved on since.
BEHIND_ONLY = ("material", "conventions")
READS = {
    "repository": "its code, fetched from where it lives (main is not moved)",
    "structure": "the structure of its code: specs, tasks, decisions, contracts, tests and CI",
    "own_plans": "its own plans and results, from the sources mapped for it",
    "assessment": "its code, reviewed by the assessment's rules",
    "material": "every file of its code by the scan's rules: read, summarised, listed or skipped (secrets never read)",
    "conventions": "the instructions, skills and tool servers its code gives coding agents",
}
WRITES = {
    "repository": ["repo.git (the upstream fetched again)", "adopted.json (last sync)"],
    "structure": ["alignment/scan.json"], "own_plans": ["native_read.json"], "assessment": ["assessments/AS-<n>.json"],
    "material": ["material.json", "material.md", "agent_context.json (when its code gives coding agents rules)"],
    "conventions": ["agent_context.json"],
}


def _rev(root: Path, ref: str) -> str | None:
    from kernel.material_git import git

    out = git(root, "rev-parse", "--verify", "-q", ref + "^{commit}")
    return out.strip() if out and out.strip() else None


def _attached(project: Any) -> dict[str, Any] | None:
    info = project.meta.get("attached") or {}
    root, branch = Path(str(info.get("repo") or "")), str(info.get("branch") or "HEAD")
    rev = _rev(root, branch) if root.is_dir() else None
    return {"kind": "git", "root": root, "rev": rev,
            "said": f"the attached repository's {branch} at {rev[:12]}"} if rev else None


def _adopted(project: Any) -> dict[str, Any] | None:
    if not project.path("repo.git").exists():
        return None
    a = project.read("adopted.json", {}) or {}
    bare = project.path("repo.git")
    branch = a.get("default_branch") or a.get("branch") or "main"
    rev = _rev(bare, f"refs/remotes/upstream/{branch}") or _rev(bare, str(a.get("baseline") or "main"))
    return {"kind": "git", "root": bare, "rev": rev,
            "said": f"its repository as last fetched ({branch} at {rev[:12]})"} if rev else None


def where_from(project: Any) -> dict[str, Any]:
    """Where the project's code is read from now: {kind, root, rev, said}; ``rev`` None for a plain folder.
    ValueError (said as not measured) when no copy of it is on this computer."""
    kind = project.meta.get("source_kind")
    found = _attached(project) if kind == "attached" else _adopted(project) if kind == "adopted" else None
    if found:
        return found
    mp = project.read("material.json", None) or {}
    folder = Path(str(mp.get("folder") or "")) if isinstance(mp, dict) and mp.get("folder") else None
    if folder is not None and folder.is_dir():
        return {"kind": "folder", "root": folder, "rev": None, "said": f"the folder {folder}"}
    raise ValueError(NOT_HERE)


NOT_HERE = ("not measured: the folder it was read from is not on this computer, and it has no repository here; "
            "bring its code in (sync, attach or adopt) to read it again")


def _said_from(project: Any) -> str | None:
    """Where its code is read from, by its records alone (no git call: every source row says it), or None."""
    kind = project.meta.get("source_kind")
    if kind == "attached":
        info = project.meta.get("attached") or {}
        return f"the attached repository's {info.get('branch') or 'HEAD'}"
    if kind == "adopted" and project.path("repo.git").exists():
        a = project.read("adopted.json", {}) or {}
        return f"its repository as last fetched ({a.get('default_branch') or a.get('branch') or 'main'})"
    mp = project.read("material.json", None) or {}
    folder = str(mp.get("folder") or "") if isinstance(mp, dict) else ""
    return f"the folder {folder}" if folder and Path(folder).is_dir() else None


def describe(sid: str, project: Any) -> dict[str, Any]:
    """What reading the source again does, for its confirmation: what is read, from where, what is written."""
    out: dict[str, Any] = {"reads": READS.get(sid, ""), "writes": [f"projects/{project.pid}/{w}"
                                                                    for w in WRITES.get(sid, [])], "model": False}
    if sid in ("material", "conventions", "structure", "assessment"):
        said = _said_from(project)
        out["from"] = said or NOT_HERE
        if said is None:
            out["not_measured"] = True
    elif sid == "repository":
        a = project.read("adopted.json", {}) or {}
        out["from"] = f"where it lives: {a.get('source') or a.get('origin') or 'its upstream'}"
    else:
        out["from"] = "the sources mapped for it"
    return out


def _signed(person: str, persona: str) -> None:
    from kernel.canon import DecisionRefused
    from kernel.people import PERSONAS, is_person

    if not is_person(person):
        raise DecisionRefused(f"refused: {person!r} is not a person; reading a source again is signed by a person")
    if persona not in PERSONAS:
        raise DecisionRefused(f"refused: persona must be one of {', '.join(PERSONAS)}")


def reread_material(project: Any, *, person: str, persona: str) -> dict[str, Any]:
    """Read the project's folder map again from where its code is now, signed: the map kept with its revision,
    material.md written, the AI tool setup refreshed when the code gives one; ``material_scanned`` recorded."""
    from kernel import material
    from kernel.material_git import GitTree
    from kernel.store import write_text

    _signed(person, persona)
    old = project.read("material.json", None)
    if not isinstance(old, dict):
        raise ValueError("no folder map was read for this project yet: plug it in or add material first")
    src = where_from(project)
    tree = GitTree(src["root"], src["rev"]) if src["kind"] == "git" else None
    mp, text, _ = material.gather(src["root"], old.get("exclude") or [], old.get("budget"), tree=tree)
    mp = {**mp, "folder": old.get("folder") or mp["folder"], "read_from": src["said"],
          **({"revision": src["rev"]} if src["rev"] else {})}
    for key in ("for",):
        if key in old:
            mp[key] = old[key]
    material.record(project, mp, person=person, persona=persona, confirmed="re-read in the cockpit, signed")
    write_text(project.path("material.md"), text + "\n" if text else "")
    if mp.get("agent_context"):
        from kernel.ide import record

        record(project, mp["agent_context"], at=src["rev"] or "")
    t = mp["totals"]
    return {"said": f"Read its folder map again from {src['said']}: {t.get('files', 0)} files, {t.get('read', 0)} "
                    f"read, {t.get('summarised', 0)} summarised, {t.get('skipped', 0)} skipped. Nothing was sent to a "
                    "model.", "tone": "good", "revision": src["rev"]}


__all__ = ["BEHIND_ONLY", "READS", "REREAD", "WRITES", "describe", "reread_material", "where_from"]
