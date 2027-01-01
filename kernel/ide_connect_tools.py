"""Set Rihmasto's MCP server up for Codex, OpenCode and the Antigravity CLI (FR-SWM2-AC-14), so a nudge reaches them
when they read the agent channel.

These tools take no hook Rihmasto can install, but each reads MCP servers from the person's own user-level
configuration (never the repository), which kernel/ide.py ``mcp`` already shows for pasting. Connect writes it, for
the person who asks, keeping everything else in the file:

- **codex**: ``~/.codex/config.toml``, a ``[mcp_servers.rihma]`` table appended (read with ``tomllib`` first);
- **opencode**: ``~/.config/opencode/opencode.json``, ``mcp.rihma = {type: "local", command: [cmd, ...args],
  enabled: true}``;
- **agy**: ``~/.gemini/antigravity/mcp_config.json`` and ``~/.gemini/config/mcp_config.json`` (CLI),
  ``mcpServers.rihma``.

The server is the factory's (kernel/workspace.py ``mcp_config``, signed with the person and persona): a platform-wide
setting, the same for every project. ``has_rihma`` reads only; ``add_rihma`` answers 'connected', 'already connected'
or why not (a file it cannot read is never overwritten; an empty file counts as ``{}``).
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path
from typing import Any

TOOLS = ("codex", "opencode", "agy")
WORDS = {"codex": "Codex", "opencode": "OpenCode", "agy": "Antigravity CLI"}
HARNESS = {"codex": "codex", "opencode": "opencode", "agy": "agy"}
RELATIVE = {"codex": ".codex/config.toml", "opencode": ".config/opencode/opencode.json",
            "agy": ".gemini/antigravity/mcp_config.json"}
EXTRA_RELATIVE: dict[str, tuple[str, ...]] = {"agy": (".gemini/config/mcp_config.json",)}


def config_file(tool: str, home: Path) -> Path:
    return Path(home).joinpath(*RELATIVE[tool].split("/"))


def config_files(tool: str, home: Path) -> list[Path]:
    """Every user-level configuration file Rihmasto writes for ``tool`` (primary first)."""
    base = Path(home)
    return [config_file(tool, base), *(base.joinpath(*rel.split("/")) for rel in EXTRA_RELATIVE.get(tool, ()))]


def shown(tool: str) -> str:
    """The file as a person reads it: ~/.codex/config.toml."""
    return "~/" + RELATIVE[tool]


def _json(path: Path) -> dict[str, Any] | None:
    """The file's JSON object; {} when missing or blank; None when unreadable or invalid (never overwritten)."""
    if not path.is_file():
        return {}
    try:
        raw = path.read_text(encoding="utf-8")
        if not raw.strip():
            return {}
        doc = json.loads(raw)
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def _has_in_json(path: Path, key: str) -> bool:
    doc = _json(path) or {}
    return isinstance(doc.get(key), dict) and "rihma" in doc[key]


def _agy_cli_present(home: Path) -> bool:
    base = Path(home) / ".gemini"
    return (base / "antigravity-cli").is_dir() or (base / "config" / "mcp_config.json").is_file()


def has_rihma(tool: str, home: Path) -> bool:
    """Whether the tool's own configuration already names Rihmasto's server."""
    path = config_file(tool, home)
    if tool == "codex":
        try:
            doc = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        except (OSError, tomllib.TOMLDecodeError):
            return False
        return "rihma" in (doc.get("mcp_servers") or {})
    key = "mcp" if tool == "opencode" else "mcpServers"
    if not _has_in_json(path, key):
        return False
    if tool == "agy" and _agy_cli_present(home):
        return all(_has_in_json(extra, key) for extra in config_files(tool, home)[1:])
    return True


def _toml(server: dict[str, Any]) -> str:
    return ("\n[mcp_servers.rihma]\n" + f"command = {json.dumps(server['command'])}\n"
            + "args = [" + ", ".join(json.dumps(a) for a in server["args"]) + "]\n")


def text(tool: str, server: dict[str, Any]) -> str:
    """What Connect writes into the tool's file (the same a person may copy instead)."""
    if tool == "codex":
        return _toml(server).lstrip("\n")
    if tool == "opencode":
        return json.dumps({"mcp": {"rihma": {"type": "local", "command": [server["command"], *server["args"]],
                                              "enabled": True}}}, indent=2)
    return json.dumps({"mcpServers": {"rihma": {k: v for k, v in server.items() if k != "type"}}}, indent=2)


def _write_json_rihma(path: Path, tool: str, server: dict[str, Any]) -> str | None:
    """Merge Rihmasto's server into one JSON config file; return an error string if unreadable, else None."""
    doc = _json(path)
    if doc is None:
        return f"not connected: {path} could not be read, so it was left as it is"
    if tool == "opencode":
        doc.setdefault("mcp", {})["rihma"] = {"type": "local", "command": [server["command"], *server["args"]],
                                              "enabled": True}
    else:
        doc.setdefault("mcpServers", {})["rihma"] = {k: v for k, v in server.items() if k != "type"}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return None


def _add_codex(path: Path, tool: str, server: dict[str, Any]) -> str:
    try:
        before = path.read_text(encoding="utf-8") if path.is_file() else ""
        tomllib.loads(before)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return f"not connected: {shown(tool)} could not be read ({type(exc).__name__}), so it was left as it is"
    after = before + ("\n" if before and not before.endswith("\n") else "") + _toml(server)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(after, encoding="utf-8")
    return "connected"


def add_rihma(tool: str, server: dict[str, Any], home: Path) -> str:
    """Write Rihmasto's server into the tool's own configuration; 'connected', 'already connected' or why not."""
    if tool not in TOOLS:
        return f"not connected: {tool} is not one of {', '.join(TOOLS)}"
    if tool == "codex":
        return "already connected" if has_rihma(tool, home) else _add_codex(config_file(tool, home), tool, server)
    key = "mcp" if tool == "opencode" else "mcpServers"
    targets = [p for p in config_files(tool, home) if not _has_in_json(p, key)]
    if not targets:
        return "already connected"
    for path in targets:
        err = _write_json_rihma(path, tool, server)
        if err is not None:
            return err
    return "connected"


def next_step(tool: str) -> str:
    where = (f"{shown(tool)} and ~/.gemini/config/mcp_config.json" if tool == "agy" else shown(tool))
    return (f"Restart {WORDS[tool]}: rihma is in its MCP servers ({where}, platform-wide: the same for every "
            "project); it hears a nudge when it reads the agent channel.")


__all__ = ["HARNESS", "TOOLS", "WORDS", "add_rihma", "config_file", "config_files", "has_rihma", "next_step", "shown",
           "text"]
