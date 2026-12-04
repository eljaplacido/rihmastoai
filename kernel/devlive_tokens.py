"""The relay token: a machine elsewhere reports development events to this cockpit with it (FR-DEV4).

A kind of kernel/scoped_tokens.py (``dr_``): issued for one registered machine and a project scope (one, several or
all) for 1 to 90 days (30 by default), shown once, kept as its sha256 only, revocable. Who may issue and revoke it is
the machines list's own rule (``machines.editors``): the developer or IT working alone, IT in a team. The intake door
(kernel/intake_door.py) takes it as ``X-Rihmasto-Token``, or as ``Authorization: Bearer dr_…`` when that header is
absent, because an OpenTelemetry exporter can send no other header. The ledger names its id, machine, projects and
days (``dev_relay_token_issued``, ``dev_relay_token_revoked``), never the token or its hash.
"""

from __future__ import annotations

from typing import Any

from kernel import machines, scoped_tokens

KIND = "dev_relay"
ISSUED, REVOKED = "dev_relay_token_issued", "dev_relay_token_revoked"


def _scope(factory: Any, asked: dict[str, Any]) -> dict[str, Any]:
    m = machines.get(factory, str(asked.get("machine") or ""))
    if m is None:
        raise scoped_tokens.TokenRefused("a relay token is for one machine of the machines list: add it there first",
                                         400)
    projects = asked.get("projects") or ["*"]
    if not isinstance(projects, list) or not all(isinstance(p, str) for p in projects):
        raise scoped_tokens.TokenRefused("projects is a list of project ids, or [\"*\"] for all", 400)
    if "*" in projects:
        return {"machine": m["name"], "projects": ["*"]}
    known = {p.pid for p in factory.projects()}
    unknown = sorted(set(projects) - known)
    if unknown:
        raise scoped_tokens.TokenRefused(f"there is no project {unknown[0]}", 400)
    return {"machine": m["name"], "projects": sorted(set(projects))}


scoped_tokens.register(scoped_tokens.Kind(
    key=KIND, prefix="dr_", label="relay token", issuers=machines.editors, scope=_scope, issued=ISSUED,
    revoked=REVOKED, logged=("machine", "projects"), days=(1, 30, 90), per_minute=120, bearer=True))


def how(front: str | None, token: str, pid: str | None) -> dict[str, str]:
    """The ways to use a token: the relay, OpenTelemetry's environment, curl and MCP."""
    base = (front or "<this cockpit's https front>").rstrip("/")
    project = pid or "<project id>"
    return {"relay": f"RIHMA_RELAY_TOKEN={token} python devprobe.py --post {base}/i/v1/events "
                     "--token-env RIHMA_RELAY_TOKEN --every 60",
            "otel": "\n".join(("CLAUDE_CODE_ENABLE_TELEMETRY=1", "OTEL_LOGS_EXPORTER=otlp",
                               "OTEL_EXPORTER_OTLP_PROTOCOL=http/json",
                               f"OTEL_EXPORTER_OTLP_LOGS_ENDPOINT={base}/i/v1/logs",
                               f"OTEL_EXPORTER_OTLP_HEADERS=Authorization=Bearer {token}",
                               f"OTEL_RESOURCE_ATTRIBUTES=rihmasto.project={project}")),
            "curl": f"curl -X POST {base}/i/v1/events -H 'Content-Type: application/x-ndjson' "
                    f"-H 'X-Rihmasto-Token: {token}' --data-binary @events.jsonl",
            "mcp": "Connect the agent to Rihma's MCP server; it reports each step with rihma_dev_report."}


def issue(factory: Any, *, machine: str, projects: list[str] | None, person: str, persona: str, days: int | None = None,
          front: str | None = None) -> dict[str, Any]:
    """A new relay token, shown once, with the three ways to use it."""
    got = scoped_tokens.issue(factory, KIND, {"machine": machine, "projects": projects or ["*"]}, person=person,
                              persona=persona, days=days)
    scope = got["scope"]
    one = scope["projects"][0] if scope["projects"] != ["*"] else None
    return {"id": got["id"], "token": got["token"], "expires": got["expires"], "machine": scope["machine"],
            "projects": scope["projects"], "local_only": front is None,
            "endpoint": f"{(front or '').rstrip('/')}/i/v1/events" if front else None,
            "how": how(front, got["token"], one),
            "said": f"Relay token {got['id']} for {scope['machine']}: shown once, copy it now. It lasts until "
                    f"{got['expires'][:10]}."}


def listed(factory: Any) -> list[dict[str, Any]]:
    """Every relay token: machine, person, projects, expiry, last use and counts; never the token or its hash."""
    out = []
    for r in scoped_tokens.listed(factory, KIND):
        counts = r.get("counts") or {}
        out.append({"id": r["id"], "machine": r["scope"].get("machine"), "projects": r["scope"].get("projects"),
                    "person": r.get("person"), "made_at": r.get("made_at"), "expires": r.get("expires"),
                    "state": r.get("state"), "last_used_at": r.get("last_used_at"),
                    "received": int(counts.get("accepted") or 0), "refused": int(counts.get("refused") or 0),
                    "claimed_other": int(counts.get("claimed_other") or 0)})
    return out


def stored_id(tid: Any) -> str:
    """A relay token's id as it is kept (``DR-`` and lower-case hex), however it was typed (``dr-8846C7``)."""
    text = str(tid or "").strip()
    return "DR-" + text[3:].lower() if text[:3].upper() == "DR-" else text


def revoke(factory: Any, tid: str, *, person: str, persona: str, why: str = "") -> dict[str, Any]:
    tid = stored_id(tid)
    got = scoped_tokens.revoke(factory, KIND, tid, person=person, persona=persona, why=why)
    return {"id": tid, "state": got["state"], "said": f"Relay token {tid} revoked: its relay is refused from now on."}


__all__ = ["KIND", "issue", "listed", "revoke", "stored_id"]
