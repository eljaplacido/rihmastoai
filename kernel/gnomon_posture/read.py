"""Where a project's Gnomon files are, and what they declare (FR-GNP1).

The files read are `.gnomon/config.toml` and `.gnomon/policy.toml`, each at most 256 KB, parsed as TOML; of the
rest of `.gnomon/` only the names of its folders are looked at (``skills``, ``trials``, ``loops``). They are read
from the project's local working copy when it has one (an attached repository's folder, or the folder an adopted
project came from), else from the main branch of Rihmasto's own copy of the repository; a clone behind its fetched
origin is read at the origin's head in Rihmasto's copy, and says so (kernel/origin_ahead.py). No other file is opened,
nothing is run in the repository and nothing is written.
"""

from __future__ import annotations

import subprocess
import tomllib
from pathlib import Path
from typing import Any

from kernel import origin_ahead

FILES = ("config.toml", "policy.toml")
FOLDERS = ("skills", "trials", "loops")
MAX_BYTES = 256 * 1024
SURFACE_COMMIT = "The kernel's own .gnomon/ surface over the adopted baseline"


def _git(cwd: Path, *args: str) -> str:
    """git's answer in ``cwd``, or "" (no hooks, nothing prompted, nothing fetched)."""
    from kernel.agent_context import _git as safe_git

    try:
        return safe_git(cwd, *args).decode("utf-8", "replace")
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
        return ""


def where(project: Any) -> dict[str, Any]:
    """The project's working copy folder, its repository copy, and what kind of project it is."""
    kind = project.meta.get("source_kind")
    folder: Path | None = None
    if kind == "attached":
        repo = (project.meta.get("attached") or {}).get("repo")
        folder = Path(repo) if repo else None
    elif kind == "adopted":
        adopted = project.read("adopted.json", {}) or {}
        if adopted.get("source_kind") in (None, "path"):
            source = str(adopted.get("source") or project.meta.get("upstream") or "")
            folder = Path(source) if source and "://" not in source and not source.startswith("git@") else None
    bare = project.path("repo.git")
    return {"kind": kind, "folder": folder if folder is not None and folder.is_dir() else None,
            "bare": bare if Path(bare).is_dir() else None}


def _parse(text: str, name: str) -> tuple[dict[str, Any] | None, str | None]:
    if len(text.encode("utf-8")) > MAX_BYTES:
        return None, f"{name} is larger than {MAX_BYTES // 1024} KB, so it was not read"
    try:
        return tomllib.loads(text), None
    except tomllib.TOMLDecodeError as exc:
        return None, f"{name} is not TOML Rihmasto can read ({exc})"


def _from_folder(folder: Path) -> dict[str, Any] | None:
    root = folder / ".gnomon"
    if not root.is_dir():
        return None
    out: dict[str, Any] = {"source": "folder", "at": str(folder), "files": {}, "problems": [], "folders": []}
    for name in FILES:
        path = root / name
        if path.is_file():
            try:
                too_big = path.stat().st_size > MAX_BYTES
            except OSError:
                continue
            if too_big:
                out["files"][name] = None
                out["problems"].append(f"{name} is larger than {MAX_BYTES // 1024} KB, so it was not read")
                continue
            parsed, problem = _parse(path.read_text(encoding="utf-8", errors="replace"), name)
            out["files"][name] = parsed
            if problem:
                out["problems"].append(problem)
    out["folders"] = [n for n in FOLDERS if (root / n).is_dir()]
    return out


def _bare_ref(bare: Path, rev: str | None = None) -> str | None:
    """The commit to read in Rihmasto's bare copy: skip the kernel's own synthetic `.gnomon/` surface commit."""
    ref = rev or next((r for r in ("main", "HEAD") if _git(bare, "rev-parse", "--verify", "--quiet", r).strip()), None)
    if ref is None:
        return None
    if _git(bare, "log", "-1", "--format=%s", ref).strip() == SURFACE_COMMIT:
        return f"{ref}~1" if _git(bare, "rev-parse", "--verify", "--quiet", f"{ref}~1").strip() else None
    return ref


def _from_bare(bare: Path, rev: str | None = None) -> dict[str, Any] | None:
    ref = _bare_ref(bare, rev)
    if ref is None:
        return None
    listed = set(_git(bare, "ls-tree", "--name-only", ref, ".gnomon/").splitlines())
    if not listed:
        return None
    out: dict[str, Any] = {"source": "repository", "at": f"{ref} of Rihmasto's copy of the repository", "files": {},
                           "problems": [], "folders": [n for n in FOLDERS if f".gnomon/{n}" in listed]}
    for name in FILES:
        if f".gnomon/{name}" in listed:
            parsed, problem = _parse(_git(bare, "show", f"{ref}:.gnomon/{name}"), name)
            out["files"][name] = parsed
            if problem:
                out["problems"].append(problem)
    return out


def read(project: Any) -> dict[str, Any]:
    """What the project's Gnomon files declare: ``found`` False with ``why`` when there are none to read."""
    w = where(project)
    if w["folder"] is None and w["bare"] is None:
        return {"found": False, "why": "this project has no local working copy and no repository Rihmasto holds"}
    ahead = origin_ahead.ahead(project) if w["folder"] else None   # a clone behind its fetched origin: the origin's
    got = _from_bare(w["bare"], ahead["rev"]) if ahead else (
        _from_folder(w["folder"]) if w["folder"] is not None else _from_bare(w["bare"]))
    if got is not None and ahead:
        got |= {"at": f"{ahead['rev'][:12]}, fetched from its origin, in Rihmasto's copy", "note": ahead["line"]}
    if got is None:
        place = w["folder"] or "the repository"
        return {"found": False, "why": f"there is no .gnomon folder in {place}: Gnomon is not set up for this "
                                       "project yet", "folder": str(w["folder"]) if w["folder"] else None}
    got["found"] = True
    got["folder"] = str(w["folder"]) if w["folder"] else None
    return got
