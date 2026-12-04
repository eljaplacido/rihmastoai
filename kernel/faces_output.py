"""The MCP server export package (FR-OUT8): what an integrator's agents need to reach a delivered capability.

kernel/output_builders.py asks the small-capability faces for an output's files through ``output_files(project,
release, face)`` (kernel/faces.py offers this one). For ``mcp_server`` the package holds, at the release's revision:

- ``capability-pack.json``: the release's capability pack (kernel/packs.py), the one written beside the release when
  there is one, so the same records give the same bytes;
- ``runtime.json``: the runtime declaration the pack judged (``app/runtime.json``, kernel/runtime_decl.py);
- ``mcp.json``: an MCP client's configuration that runs ``rihmasto capability serve <pid> --face mcp --release N``
  (served over stdio, on this machine, behind the pack guard: kernel/faces.py);
- ``README.md``: the tools the declaration offers, with their effects, and how to connect;
- ``smoke.json``: the smoke set the pack carries and the MCP face's own first call (``initialize``).

A project with no release, no valid declaration or no MCP face raises ``NotReady`` with the reason in plain words.
No secret is ever written: the declaration names its secrets only, and the package repeats those names.
"""

from __future__ import annotations

import json
from typing import Any

from kernel.output_builders import NotReady

FACE = "mcp_server"
# The MCP face's first call, as the capability template's own smoke probe makes it (kernel/capability_template.py).
FIRST_CALL = ("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})


def _json(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _pack(project: Any, rel: dict[str, Any]) -> dict[str, Any]:
    """The release's capability pack: the one kept beside it, else built now (kernel/packs.py)."""
    from kernel.packs import build_pack

    kept = project.read(f"releases/{rel['release']}/capability-pack.json")
    if isinstance(kept, dict) and kept.get("release") == rel["release"]:
        return kept
    try:
        built: dict[str, Any] = build_pack(project, rel["release"])
    except (LookupError, ValueError, OSError) as exc:
        raise NotReady(f"the capability pack of release {rel['release']} cannot be built: {exc}") from None
    return built


def _readme(project: Any, rel: dict[str, Any], runtime: dict[str, Any], name: str) -> str:
    tools = runtime.get("tools") or []
    listed = "\n".join(f"- `{t['name']}`: {t['effect']}" for t in tools) or "- none declared: it answers its own job"
    secrets = ", ".join(f"`{s}`" for s in runtime.get("secrets") or []) or "none"
    return (f"# {project.meta.get('title') or project.pid}: MCP server\n\n{runtime.get('summary', '')}\n\n"
            f"Release {rel['release']} at revision `{str(rel.get('revision'))[:12]}`, served as `{name}`.\n\n"
            f"## Tools\n\n{listed}\n\n## Connect\n\nAdd `mcp.json`'s server to your MCP client. It runs "
            f"`rihmasto capability serve {project.pid} --face mcp --release {rel['release']}` on this machine: "
            "the pack guard checks the pack, its hash and its smoke set before the face answers, and a pack whose "
            "acceptance does not hold keeps it closed.\n\n"
            f"Secrets it needs, by name only (set them in the environment that runs it): {secrets}.\n")


def output_files(project: Any, rel: dict[str, Any] | None, face: str) -> dict[str, str]:
    """The files of ``face``'s output for ``rel`` ({} for a face this module does not build)."""
    if face != FACE:
        return {}
    if rel is None:
        raise NotReady("no release yet: deliver it first; the MCP server is a delivered release's capability")
    from kernel.faces import read_declaration

    pack = _pack(project, rel)
    runtime = pack.get("runtime") or {}
    if not runtime.get("declared"):
        why = "; ".join(runtime.get("problems") or [runtime.get("note") or "no runtime declaration"])
        raise NotReady(f"release {rel['release']} declares no runtime, so it has no MCP face: {why}")
    if "mcp" not in runtime.get("faces", []):
        raise NotReady(f"{runtime.get('name')} offers no MCP face; it offers {', '.join(runtime.get('faces', []))}")
    name = str(runtime["name"])
    args = ["capability", "serve", project.pid, "--face", "mcp", "--release", str(rel["release"])]
    method, path, call = FIRST_CALL
    return {"capability-pack.json": _json(pack),
            "runtime.json": _json(read_declaration(project, str(rel.get("revision")))),
            "mcp.json": _json({"mcpServers": {name: {"command": "rihmasto", "args": args}}}),
            "README.md": _readme(project, rel, runtime, name),
            "smoke.json": _json({"pack": pack.get("smoke"), "face": {"method": method, "path": path, "call": call}})}
