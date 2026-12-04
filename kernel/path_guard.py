"""Declared allowed_paths and forbidden_paths scope guard for AI coding agents (inspired by Squelette).

Lets developers and IT declare which repository path globs agents are allowed to edit and which sensitive
paths (e.g. ``auth/**``, ``infra/prod/**``) require explicit human escalation. Checked deterministically
using pure stdlib ``fnmatch`` with zero side effects.
"""

from __future__ import annotations

import fnmatch
from typing import Any

from kernel.canon import DecisionRefused
from kernel.people import is_person

SETTERS = ("developer", "it", "product_owner")


def _clean_globs(items: list[str] | None) -> list[str]:
    out: list[str] = []
    for raw in items or []:
        pat = str(raw or "").strip().replace("\\", "/").lstrip("./")
        if pat and len(pat) <= 200 and pat not in out:
            out.append(pat)
    return out[:40]


def policy(project: Any) -> dict[str, Any]:
    raw = project.meta.get("path_guard") if isinstance(project.meta.get("path_guard"), dict) else {}
    allowed = _clean_globs(raw.get("allowed_paths"))
    forbidden = _clean_globs(raw.get("forbidden_paths"))
    return {"configured": bool(allowed or forbidden), "allowed_paths": allowed, "forbidden_paths": forbidden}


def set_policy(project: Any, *, allowed_paths: list[str] | None = None,
               forbidden_paths: list[str] | None = None, person: str, persona: str) -> dict[str, Any]:
    """Set declared allowed/forbidden path patterns on a project."""
    if not is_person(person) or persona not in SETTERS:
        raise DecisionRefused(f"only {', '.join(SETTERS)} configure path guard rules")
    saved = {"allowed_paths": _clean_globs(allowed_paths), "forbidden_paths": _clean_globs(forbidden_paths)}
    project.update_meta(path_guard=saved)
    project.log("path_guard_set", {"allowed": len(saved["allowed_paths"]),
                                   "forbidden": len(saved["forbidden_paths"]),
                                   "person": person, "persona": persona})
    __import__("kernel.path_guard_enforce", fromlist=["x"]).write_cache(project)   # the hook's cache (FR-PTH1)
    return policy(project)


def _matches_any(rel_path: str, patterns: list[str]) -> bool:
    norm = rel_path.replace("\\", "/").lstrip("./")
    for pat in patterns:
        if fnmatch.fnmatch(norm, pat):
            return True
        if pat.endswith("/**") and norm.startswith(pat[:-2]):
            return True
    return False


def check(project: Any, touched_files: list[str]) -> dict[str, Any]:
    """Evaluate a list of touched repository paths against declared allowed/forbidden boundaries."""
    pol = policy(project)
    files = [str(f).replace("\\", "/").lstrip("./") for f in touched_files if f]
    if not pol["configured"]:
        return {"configured": False, "verdict": "unconfigured", "checked_count": len(files),
                "forbidden_hits": [], "out_of_scope": [],
                "line": "No path guard boundaries declared yet."}
    forbidden_hits = [f for f in files if _matches_any(f, pol["forbidden_paths"])]
    out_of_scope = ([f for f in files if not _matches_any(f, pol["allowed_paths"])]
                    if pol["allowed_paths"] else [])
    if forbidden_hits or out_of_scope:
        parts = []
        if forbidden_hits:
            parts.append(f"{len(forbidden_hits)} forbidden path hit(s)")
        if out_of_scope:
            parts.append(f"{len(out_of_scope)} out-of-scope edit(s)")
        return {"configured": True, "verdict": "violation", "checked_count": len(files),
                "forbidden_hits": forbidden_hits[:12], "out_of_scope": out_of_scope[:12],
                "line": "Path guard violation: " + " and ".join(parts) + "."}
    return {"configured": True, "verdict": "pass", "checked_count": len(files),
            "forbidden_hits": [], "out_of_scope": [],
            "line": f"All {len(files)} touched file(s) stayed within declared path boundaries."}


__all__ = ["check", "policy", "set_policy"]
