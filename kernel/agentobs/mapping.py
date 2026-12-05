"""Which external project is this project's, and whether its repository reports its agents' steps (FR-OBS1,
FR-OBS2).

**The mapping** (only with an external service set: Rihmasto's own intake attributes sessions by folder and needs
none). A repository's project id is found, in this order: the catalog annotation IT names (``rihmasto.dev/project``
by default) in the repository's ``catalog-info.yaml``; else ``owner/repo`` from the git remote ``origin`` (anything
but letters, digits, dots, underscores and hyphens made a hyphen); else ``local/<the folder's name>``. Rihmasto works
out the same candidates without running anything in the repository and suggests the first one the service knows.
Nothing is mapped until a developer or IT confirms it or chooses another; the choice is kept in the project's
``agentobs.json`` (the factory's records, never the repository) and recorded in its ledger (``agentobs_mapped``,
``agentobs_unmapped``).

**The markers.** Whether a repository reports is read from generic markers only, never a product's file names:
Rihmasto's own live hooks (kernel/swarm_reach.py ``folder_hooks``), an OpenTelemetry exporter in the agent's project
settings (an ``OTEL_EXPORTER_OTLP_*ENDPOINT`` key in ``.claude/settings.json``'s ``env``: keys only, a value is never
read into the result; an ``[otel]`` section in ``.codex/config.toml``), and the file names IT lists. Nothing else is
opened and nothing is run. The setup steps are Rihmasto's own: Connect it, OpenTelemetry to the intake, the relay.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from kernel.agentobs import DEFAULT_ANNOTATION, FILE, MAPPERS
from kernel.canon import DecisionRefused
from kernel.people import is_person

CLAUDE_SETTINGS = ".claude/settings.json"
CODEX_CONFIG = ".codex/config.toml"
OTEL_KEYS = ("OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_EXPORTER_OTLP_LOGS_ENDPOINT")
MARKER_HARNESS = {"rihmasto-hooks": "claude-code", "otel-claude-code": "claude-code", "otel-codex": "codex"}
CATALOG = "catalog-info.yaml"
_OTEL_SECTION = re.compile(r"^\s*\[otel(?:\.[^\]]*)?\]\s*$", re.MULTILINE)


def annotation(key: str = DEFAULT_ANNOTATION) -> re.Pattern[str]:
    """The catalog annotation line for IT's key, its value captured."""
    return re.compile(r"^\s*" + re.escape(key) + r"\s*:\s*[\"']?([^\"'\s#]+)", re.MULTILINE)


ANNOTATION = annotation()
HUB_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}/[A-Za-z0-9._-]{1,100}\Z")
_SEGMENT = re.compile(r"[^A-Za-z0-9._-]+")
_REMOTE = re.compile(r"[:/]([^/:]+)/([^/]+?)(?:\.git)?/?\Z")


def _git(cwd: Path, *args: str) -> str:
    """git's answer in ``cwd``, or "" (no hooks, no credential helper, nothing prompted, nothing fetched)."""
    from kernel.agent_context import _git as safe_git

    try:
        return safe_git(cwd, *args).decode("utf-8", "replace").strip()
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
        return ""


def repository(project: Any) -> dict[str, Any]:
    """Where the project's code is: an attached repository's folder; an adopted project's product repository and
    the folder or address it was adopted from. Empty for a project Rihmasto builds itself."""
    kind = project.meta.get("source_kind")
    if kind == "attached":
        info = project.meta.get("attached") or {}
        return {"kind": kind, "folder": Path(info["repo"]) if info.get("repo") else None, "git": None,
                "source": info.get("repo")}
    if kind == "adopted":
        source = str(project.meta.get("upstream") or "")
        folder = Path(source) if source and "://" not in source and not source.startswith("git@") else None
        return {"kind": kind, "folder": folder if folder and folder.is_dir() else None,
                "git": project.path("repo.git"), "source": source or None}
    return {"kind": kind, "folder": None, "git": None, "source": None}


def _segment(value: str) -> str:
    return _SEGMENT.sub("-", value.strip()).strip("-") or "unknown"


def _remote_id(url: str) -> str | None:
    found = _REMOTE.search(url.strip())
    return f"{_segment(found.group(1))}/{_segment(found.group(2))}" if found else None


def _catalog_text(repo: dict[str, Any]) -> str:
    folder, bare = repo["folder"], repo["git"]
    try:
        if folder is not None and (folder / CATALOG).is_file() and (folder / CATALOG).stat().st_size <= 65536:
            return (folder / CATALOG).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return _git(bare, "show", f"main:{CATALOG}")[:65536] if bare is not None and Path(bare).is_dir() else ""


def _key(factory: Any) -> str:
    from kernel.agentobs import settings

    return str(settings(factory).get("annotation") or DEFAULT_ANNOTATION)


def candidates(project: Any) -> list[dict[str, str]]:
    """The ids that name this repository's project, most specific first, each with where it came from."""
    repo = repository(project)
    out: list[dict[str, str]] = []
    key = _key(project.factory)
    found = annotation(key).search(_catalog_text(repo))
    if found and HUB_ID.match(found.group(1)):
        out.append({"id": found.group(1), "from": f"the {key} annotation in {CATALOG}"})
    remote = _git(repo["folder"], "config", "--get", "remote.origin.url") if repo["folder"] is not None else ""
    if not remote and repo["kind"] == "adopted" and repo["source"] and repo["folder"] is None:
        remote = str(repo["source"])                          # adopted from a git address
    rid = _remote_id(remote) if remote else None
    if rid:
        out.append({"id": rid, "from": "the git remote origin"})
    name = repo["folder"].name if repo["folder"] is not None else None
    if name:
        out.append({"id": f"local/{_segment(name)}", "from": "the folder's name (no catalog file, no remote)"})
    return [c for i, c in enumerate(out) if c["id"] not in [d["id"] for d in out[:i]]]


def suggest(cands: list[dict[str, str]], hub_projects: list[dict[str, Any]]) -> dict[str, str] | None:
    """The first candidate the service knows, by its project id or its repository id."""
    known: dict[str, str] = {}
    for p in hub_projects:
        for key in ("project_id", "repository_id"):
            if isinstance(p.get(key), str):
                known.setdefault(p[key], str(p.get("project_id")))
    for c in cands:
        if c["id"] in known:
            return {"id": known[c["id"]], "from": c["from"]}
    return None


def current(project: Any) -> dict[str, Any] | None:
    """The mapping a person recorded, or None."""
    doc = project.read(FILE, None)
    return doc if isinstance(doc, dict) and doc.get("hub_project") else None


def map_project(project: Any, hub_project: str, *, person: str, persona: str, how: str = "chosen",
                reason: str = "") -> dict[str, Any] | None:
    """A developer or IT maps the project to an external project (an empty id unmaps it); recorded in its ledger."""
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a mapping is chosen by a named person")
    if persona not in MAPPERS:
        raise DecisionRefused(f"a {persona} may not map a project to the service; a developer or IT does")
    hub_project = hub_project.strip()
    if hub_project and not HUB_ID.match(hub_project):
        raise ValueError("a project id is owner/name, such as acme/checkout or local/my-repo")
    before = current(project)
    if not hub_project:
        if before is None:
            return None
        project.write(FILE, {"hub_project": None, "unmapped_by": person, "at": project.factory.clock.stamp()})
        project.log("agentobs_unmapped", {"hub_project": before["hub_project"], "person": person, "persona": persona,
                                          "reason": reason.strip()[:300]})
        return None
    came_from = next((c["from"] for c in candidates(project) if c["id"] == hub_project), None)
    doc = {"hub_project": hub_project, "how": "suggested" if how == "suggested" else "chosen", "from": came_from,
           "by": person, "persona": persona, "at": project.factory.clock.stamp(), "reason": reason.strip()[:300]}
    project.write(FILE, doc)
    project.log("agentobs_mapped", {k: doc[k] for k in ("hub_project", "how", "from", "reason")}
                | {"person": person, "persona": persona, "previous": before["hub_project"] if before else None})
    return doc


def _settings_keys(text: str) -> set[str]:
    """The keys of a settings file's ``env`` (never a value)."""
    try:
        doc = json.loads(text or "{}")
    except ValueError:
        return set()
    env = doc.get("env") if isinstance(doc, dict) else None
    return {str(k) for k in env} if isinstance(env, dict) else set()


def _read_small(repo: dict[str, Any], name: str) -> str:
    """One small settings file of the repository (64 KB at most), from its folder or main of its repository."""
    folder, bare = repo["folder"], repo["git"]
    try:
        if folder is not None:
            path = folder / name
            return path.read_text(encoding="utf-8", errors="replace") if path.is_file() and \
                path.stat().st_size <= 65536 else ""
    except OSError:
        return ""
    return _git(bare, "show", f"main:{name}")[:65536] if bare is not None and Path(bare).is_dir() else ""


def _listed(repo: dict[str, Any], wanted: list[str]) -> tuple[set[str], str]:
    """Which of ``wanted`` exist, and what they were read from."""
    if repo["folder"] is not None:
        return {n for n in wanted if (repo["folder"] / n).exists()}, f"the folder {repo['folder']}"
    if repo["git"] is not None and Path(repo["git"]).is_dir():
        listed = set(_git(repo["git"], "ls-tree", "-r", "--name-only", "main").splitlines())
        return {n for n in wanted if n in listed}, "main of the product repository"
    return set(), "nothing: no repository"


def markers(factory: Any, repo: dict[str, Any], pid: str) -> tuple[list[dict[str, str]], str]:
    """The markers found in a repository (``[{kind, file}]``) and what was read: Rihmasto's live hooks, an
    OpenTelemetry exporter in the agent's project settings, and IT's marker names. By name or a settings key only."""
    from kernel.agentobs import settings

    it_names = settings(factory)["markers"]
    names, read_from = _listed(repo, [CLAUDE_SETTINGS, CODEX_CONFIG, CATALOG, *it_names])
    found: list[dict[str, str]] = []
    if repo["folder"] is not None and _live_hooks(repo["folder"], pid):
        found.append({"kind": "rihmasto-hooks", "file": ".claude/settings.local.json"})
    if CLAUDE_SETTINGS in names and _settings_keys(_read_small(repo, CLAUDE_SETTINGS)) & set(OTEL_KEYS):
        found.append({"kind": "otel-claude-code", "file": CLAUDE_SETTINGS})
    if CODEX_CONFIG in names and _OTEL_SECTION.search(_read_small(repo, CODEX_CONFIG)):
        found.append({"kind": "otel-codex", "file": CODEX_CONFIG})
    found += [{"kind": f"it:{n}", "file": n} for n in it_names if n in names]
    return found, read_from


def _live_hooks(folder: Path, pid: str) -> bool:
    from kernel import swarm_reach

    try:
        return bool(swarm_reach.folder_hooks(folder, pid)["live"])
    except (OSError, ValueError, KeyError):
        return False


def instrumentation(project: Any) -> dict[str, Any]:
    """Whether the repository reports its agents' steps, by generic markers only, and Rihmasto's own setup steps
    (Rihmasto writes nothing into the repository)."""
    repo = repository(project)
    found, read_from = markers(project.factory, repo, project.pid)
    harnesses = sorted({MARKER_HARNESS[m["kind"]] for m in found if m["kind"] in MARKER_HARNESS})
    folder = str(repo["folder"]) if repo["folder"] is not None else "<your clone of the repository>"
    files = sorted({m["file"] for m in found})
    return {"applies": repo["kind"] in ("adopted", "attached"), "instrumented": bool(found), "markers": found,
            "harnesses": harnesses, "files": files, "catalog": bool(_listed(repo, [CATALOG])[0]),
            "read_from": read_from, "by": "file names and one settings file's keys only: nothing is run",
            "steps": setup_steps(project.factory, folder, project.pid)}


def setup_steps(factory: Any, folder: str, pid: str) -> list[dict[str, str]]:
    """Rihmasto's own steps for a repository to report: Connect it, OpenTelemetry to the intake, the relay, and IT's
    note for an external service when one is set."""
    from kernel import devlive_tokens
    from kernel.agentobs import settings

    how = devlive_tokens.how(None, "<relay token>", pid)
    q = f'"{folder}"' if " " in folder else folder
    steps = [{"label": "Connect it (Rihmasto's live hooks and MCP server, in the folder's own settings)",
              "command": f"rihmasto ide connect {pid} --folder {q}"},
             {"label": "Report from any tool: issue a relay token in Development now, then set OpenTelemetry to the "
                       "intake", "command": how["otel"]},
             {"label": "Or run the relay on the machine where the agent works", "command": how["relay"]}]
    s = settings(factory)
    if s["url"] and s["note"]:
        steps.append({"label": "IT's note for the external service", "command": str(s["note"])})
    return steps


def record_found(project: Any) -> None:
    """At adoption or attaching: note in the ledger that the repository reports its agents' steps (names only)."""
    found = instrumentation(project)
    if found["instrumented"]:
        project.log("agentobs_instrumentation_seen", {"harnesses": found["harnesses"], "files": found["files"],
                                                      "markers": [m["kind"] for m in found["markers"]],
                                                      "by": found["by"]})
