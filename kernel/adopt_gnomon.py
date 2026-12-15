"""Capture safe upstream .gnomon/ metadata (skills and [verify]) during adoption (FR-SYG2-AC-3)."""

from __future__ import annotations

import os
import stat
import tomllib
from pathlib import Path
from typing import Any

from kernel import agent_context as ac
from kernel import material_kinds as mk

MAX_GNOMON_BYTES = 256 * 1024


def _safe_text(root: Path, path: Path) -> str | None:
    try:
        if not stat.S_ISREG(path.lstat().st_mode) or not path.resolve().is_relative_to(root.resolve()):
            return None
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0))
        with os.fdopen(fd, "rb") as fh:
            if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                return None
            raw = fh.read(MAX_GNOMON_BYTES + 1)
    except (OSError, RuntimeError, ValueError):
        return None
    if len(raw) > MAX_GNOMON_BYTES:
        return None
    text = raw.decode("utf-8", errors="replace")
    rel = path.relative_to(root).as_posix()
    if mk.secret_by_name(rel) or mk.secret_in_text(rel, text):
        return None
    return text


def _read_skills(work: Path) -> list[dict[str, Any]]:
    skills_dir = work / ".gnomon" / "skills"
    if not skills_dir.is_dir() or skills_dir.is_symlink():
        return []
    out: list[dict[str, Any]] = []
    for path in sorted(skills_dir.rglob("*.md")):
        if not path.is_file() or path.is_symlink():
            continue
        if path.parent != skills_dir and path.name.lower() != "skill.md":
            continue
        text = _safe_text(work, path)
        if text is None:
            continue
        meta, body = ac.frontmatter(text)
        rel = path.relative_to(work).as_posix()
        default_name = path.stem if path.parent == skills_dir else path.parent.name
        desc = meta.get("description") or next(
            (ln.lstrip("# ").strip() for ln in body.splitlines() if ln.strip()), "")
        out.append({
            "path": rel, "sub": "skill", "label": "Gnomon skill", "tool": "Gnomon",
            "name": str(meta.get("name") or default_name)[:80],
            "description": " ".join(str(desc).split())[:300],
            "files": [],
        })
    return out[:100]


def _safe_str(value: Any, limit: int = 200) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()[:limit]
    if not text or mk.secret_in_text("verify.txt", text):
        return None
    return text


def _read_verify(work: Path) -> dict[str, Any] | None:
    policy_path = work / ".gnomon" / "policy.toml"
    if not policy_path.is_file() or policy_path.is_symlink():
        return None
    text = _safe_text(work, policy_path)
    if text is None:
        return None
    try:
        doc = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return None
    verify = doc.get("verify")
    if not isinstance(verify, dict):
        return None
    out: dict[str, Any] = {}
    cmd = _safe_str(verify.get("command"), 200)
    if cmd:
        out["command"] = cmd
    for key in ("timeout_ms", "timeout"):
        val = verify.get(key)
        if isinstance(val, int) and not isinstance(val, bool) and val > 0:
            out[key] = val
    gate_val = _safe_str(verify.get("gate"), 40)
    if gate_val:
        out["gate"] = gate_val
    return out or None


def _attach_to_agent_context(material_map: dict[str, Any], skills: list[dict[str, Any]],
                             verify: dict[str, Any] | None) -> None:
    ctx = material_map.get("agent_context")
    if not isinstance(ctx, dict):
        ctx = ac.assemble([])
        material_map["agent_context"] = ctx
    existing_paths = {s.get("path") for s in ctx.get("skills") or [] if isinstance(s, dict)}
    ctx_skills = ctx.setdefault("skills", [])
    ctx_skills.extend(s for s in skills if s["path"] not in existing_paths)
    cmd = (verify or {}).get("command")
    if cmd:
        stated = ctx.setdefault("stated", [])
        if not any(isinstance(s, dict) and s.get("command") == cmd for s in stated):
            stated.append({"kind": "test", "command": cmd, "file": ".gnomon/policy.toml", "line": 1})
    ctx.setdefault("counts", {})["skills"] = len(ctx_skills)
    ctx["found"] = True


def capture_upstream_gnomon(work: Path, material_map: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Inspect upstream ``.gnomon/skills/`` and ``.gnomon/policy.toml`` ``[verify]`` before surface replacement."""
    root = Path(work)
    g = root / ".gnomon"
    if not g.is_dir() or g.is_symlink():
        return None
    skills = _read_skills(root)
    verify = _read_verify(root)
    if not skills and not verify:
        return None
    if isinstance(material_map, dict):
        _attach_to_agent_context(material_map, skills, verify)
    return {"skills": skills, "verify": verify,
            "note": "captured from baseline before compiling the kernel surface; never auto-run on main"}
