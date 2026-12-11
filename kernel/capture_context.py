"""The rest of a project's context as alignment items a person accepts (FR-CAP1-AC-1, M-085).

kernel/alignment.py turns specs, tests, tasks, ADRs, API contracts and gaps into items. Everything else the scan
already sees (the CI, the infrastructure, the IDE and AI tools' set-up, the quality tools, the architecture docs)
and the team's own channels were never proposed as context a person accepts. Here each becomes an item of the
alignment group ``context`` (``propose``), kind by kind, with a stable id (``alignment.item_id``), a fingerprint of
what it says, the file and line it came from, what it adds to the Rihmasto project and why:

- **ci**: each CI file, its jobs, what they run (the command's first word only) and whether they run the tests;
- **infra**: each component the project's own files declare (kernel/insights_infra.py, examples left out), its
  folder, environments and whether a check watches it;
- **ide**: the instructions for AI tools, the skills, the MCP servers and the hooks, by name only (never a command,
  an argument or an environment value), and whether Claude Code or Cursor is connected to Rihmasto;
- **quality**: the linters, type checkers, formatters and hooks configured;
- **architecture**: the architecture documents;
- **channels**: the team's channels (kernel/capture_channels.py), each said "linked, not read: no connector" when
  Rihmasto cannot read it.

``add(project, structure, proposal)`` puts them into a scan's proposal (kernel/alignment_records.py ``scan``), so
accepting or rejecting one is the alignment's own signed, ledgered decision. Nothing is written to the repository.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from typing import Any

from kernel import alignment as al

GROUP = "context"
KINDS = ("ci", "infra", "ide", "quality", "architecture", "channels")
KIND_LABEL = {"ci": "CI/CD", "infra": "Infrastructure", "ide": "IDE and AI tools", "quality": "Quality tools",
              "architecture": "Architecture", "channels": "Team channels"}
MAX_ITEMS = 120


def _fp(*parts: Any) -> str:
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:16]


def _item(kind: str, key: str, title: str, path: str | None, line: int, proposal: dict[str, Any], adds: str,
          why: str) -> dict[str, Any]:
    full = f"context|{kind}|{key}"
    return {"id": al.item_id(GROUP, full), "group": GROUP, "kind": kind, "key": full, "title": title,
            "source": {"path": path, "lines": [line, line]}, "proposal": {"kind": kind, **proposal}, "adds": adds,
            "why": why, "fingerprint": _fp(kind, sorted(proposal.items(), key=lambda kv: kv[0]))}


def _ci(structure: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for c in structure.get("ci") or []:
        jobs = [{"name": j["name"], "runs": [str(r).split()[0] for r in j.get("runs") or [] if str(r).split()][:6],
                 "runs_tests": bool(j.get("runs_tests"))} for j in c.get("jobs") or []]
        tested = any(j["runs_tests"] for j in jobs)
        out.append(_item("ci", c["path"], f"CI: {c['system']} {c['path']}", c["path"], 1,
                         {"system": c["system"], "jobs": jobs, "runs_tests": tested},
                         f"The {c['system']} pipeline {c['path']} kept as context: {len(jobs)} job"
                         f"{'s' if len(jobs) != 1 else ''}" + ("; it runs the tests" if tested else
                                                                 "; none runs the tests"),
                         "the repository's CI/CD: what runs on every change, so an agent and a check know it"))
    return out


def _infra(project: Any) -> list[dict[str, Any]]:
    from kernel import insights_infra

    try:
        comps = insights_infra.read(project).get("components") or []
    except (OSError, ValueError, KeyError):   # read by rule from its files: one it cannot read is left out
        return []
    out = []
    for c in comps:
        path = (c.get("source") or {}).get("path")
        checked = (c.get("checked") or {}).get("state")
        out.append(_item("infra", str(c["id"]), f"{c['kind_said']}: {c['label']}", path, 1,
                         {"component": c["kind"], "folder": c.get("folder"), "dirs": c.get("dirs") or [],
                          "environments": c.get("environments") or [], "provider": c.get("provider"),
                          "checked": checked},
                         f"{c['kind_said']} in {c.get('folder') or 'the repository'} kept as context"
                         + ("; a check watches it" if checked == "checked" else "; no check watches it yet"
                            if checked == "unchecked" else ""),
                         "the project's own files declare it: where it runs and what a check should watch"))
    return out


def _ide_entries(project: Any) -> dict[str, Any] | None:
    from kernel import agent_context, signal_detect

    tree = signal_detect.tree(project)
    if tree is None:
        return None
    return agent_context.recognise(tree.files, lambda rel: (tree.text(rel) or "").encode("utf-8"))


def _names(ctx: dict[str, Any], group: str) -> list[str]:
    return [str(e.get("name") or e.get("path")) for e in ctx.get(group) or [] if isinstance(e, dict)][:20]


def _servers(ctx: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for e in ctx.get("mcp") or []:
        out += [str(s.get("name")) for s in e.get("servers") or [] if isinstance(s, dict)]
    return out[:20]


def _hooks(ctx: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for e in ctx.get("settings") or []:
        out += [str(h.get("event")) for h in e.get("hooks") or [] if isinstance(h, dict)]
    return out[:20]


def _connected(project: Any) -> list[str]:
    led = project.ledger().of_kind("ide_connected")
    gone = {str(r["event"]["payload"].get("folder")) for r in project.ledger().of_kind("ide_disconnected")}
    return sorted({str(r["event"]["payload"].get("tool")) for r in led
                   if str(r["event"]["payload"].get("folder")) not in gone})


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'s' if n != 1 else ''}"


def _ide_said(files: list[str], skills: list[str], servers: list[str], hooks: list[str]) -> str:
    said = [_plural(len(files), "instruction file") if files else None,
            _plural(len(skills), "skill") if skills else None,
            f"MCP servers {', '.join(servers)}" if servers else None,
            f"hooks on {', '.join(hooks)}" if hooks else None]
    return ", ".join(s for s in said if s)


def _ide_context(project: Any) -> dict[str, Any] | None:
    try:
        return _ide_entries(project) or None
    except (OSError, ValueError, RuntimeError):
        return None


def _ide(project: Any) -> list[dict[str, Any]]:
    ctx = _ide_context(project)
    if not ctx:
        return []
    files = [str(e.get("path")) for e in ctx.get("instructions") or [] if isinstance(e, dict)][:20]
    skills, servers, hooks = _names(ctx, "skills"), _servers(ctx), _hooks(ctx)
    if not (files or skills or servers or hooks):
        return []
    connected = _connected(project)
    joined = (f"; connected to Rihmasto: {', '.join(connected)}" if connected else
              "; no coding agent is connected to Rihmasto yet")
    return [_item("ide", "setup", "IDE and AI tools: " + _ide_said(files, skills, servers, hooks),
                  files[0] if files else None, 1,
                  {"instructions": files, "skills": skills, "mcp_servers": servers, "hooks": hooks,
                   "connected": connected},
                  "The set-up the team's AI tools read kept as context, by name only" + joined,
                  "what a coding agent in this repository is told and may call: never a command or a value")]


def _quality(structure: dict[str, Any]) -> list[dict[str, Any]]:
    tools = structure.get("quality") or []
    counts = Counter(q["tool"] for q in tools)
    return [_item("quality", f"{q['tool']}|{q['path']}",
                  f"Quality: {q['tool']} ({q['kind']})" + (f" \u2014 {q['path']}" if counts[q["tool"]] > 1 else ""),
                  q["path"], 1,
                  {"tool": q["tool"], "what": q["kind"], "hooks": (q.get("hooks") or [])[:10]},
                  f"{q['tool']} ({q['kind']}) configured in {q['path']} kept as context",
                  "a quality tool the team runs: a check and an agent follow it")
            for q in tools]


def _architecture(structure: dict[str, Any]) -> list[dict[str, Any]]:
    return [_item("architecture", a["path"], f"Architecture: {a.get('title') or a['path']}", a["path"], 1,
                  {"title": a.get("title"), "convention": a.get("convention")},
                  f"The architecture document {a['path']} kept as a reference", "how the system is built, in the "
                  "team's own words") for a in structure.get("architecture") or []]


def _channels(project: Any) -> list[dict[str, Any]]:
    from kernel import capture_channels

    got = capture_channels.channels(project)
    out = []
    for r in got["found"]:
        what = r.get("link") or r.get("name") or r["label"]
        out.append(_item("channels", f"{r['kind']}|{what}|{r['path']}", f"Channel: {r['label']} ({what})", r["path"],
                         int(r.get("line") or 1),
                         {"channel": r["kind"], "label": r["label"], "link": r.get("link"), "name": r.get("name"),
                          "how": r["how"], "origin": r["origin"]},
                         f"Where the team works: {r['label']}, {r['how']}",
                         f"found in {r['path']}" if r["origin"] == "the repository" else "Rihmasto holds it"))
    return out


def propose(project: Any, structure: dict[str, Any]) -> list[dict[str, Any]]:
    """The context items of one scan, kind by kind (at most MAX_ITEMS)."""
    items = _ci(structure) + _infra(project) + _ide(project) + _quality(structure) + _architecture(structure)
    items += _channels(project)
    return items[:MAX_ITEMS]


def add(project: Any, structure: dict[str, Any], proposal: dict[str, Any]) -> dict[str, Any]:
    """The scan's proposal with its context items added and counted."""
    items = propose(project, structure)
    proposal["items"] = [*proposal.get("items", []), *items]
    proposal.setdefault("counts", {})[GROUP] = len(items)
    return proposal


__all__ = ["GROUP", "KINDS", "KIND_LABEL", "add", "propose"]
