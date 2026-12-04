"""A project's trace (FR-DEV1): every interaction of people and agents with its development, as one timeline.

The owner (2026-11-25): "how to figure out tracing". Read from two records, never kept:

- the **ledger**: people's decisions and answers, Rihma's roles asking a model (analyst, verifier, assistant), the
  builder cell's rounds (Gnomon or another runner, with its model), gate rounds and merges, workspaces, MCP writes
  from an agent in a terminal or an IDE, sessions in outside tools captured by hooks (kernel/devsessions.py), what
  the agent observability hub showed when recorded, automations;
- the **agent channel**: people, Rihma's agents and external agents (Claude Code, Codex, Cursor) talking, hand-offs,
  gate and check results posted there. Its ledger lines (``channel_posted``) are left out so a post shows once.

Each item says when, who (a person with their persona, Rihma in a role, an agent with its harness and operator, an
automation or the system), what in a short line, the task it belongs to, and its record (a ledger record as served
to people, without holdout details: kernel/custody.py), so the timeline can be expanded to the record.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

from kernel import devhandoffs
from kernel.custody import ledger_record
from kernel.devboard import _d
from kernel.people import is_person

WHO = ("person", "rihma", "agent", "automation", "system")
SKIP = {"channel_posted"}
LIMIT = 300
WINDOWS = {"24h": 1, "7d": 7, "30d": 30}
AUTOMATION_KINDS = ("automation_ran", "automation_suite", "automation_notice", "probe_check_enabled")
SCRIPTED_MODELS = ("demo-builder",)     # kernel/demo.py BUILDER_NAME: a script stood in for the builder cell
# Records whose ``by`` names the process that wrote them, never a person (kernel/incidents.py: a check's later run,
# Gnomon's audit, the ledger sweep, the cockpit; a person who reports an incident signs it as ``person``).
PROCESS_SIGNED = ("incident_opened", "incident_closed")


def _person(pl: dict[str, Any], kind: str = "") -> str | None:
    for key in ("person", "decided_by") if kind in PROCESS_SIGNED else ("person", "by", "decided_by"):
        value = pl.get(key)
        if isinstance(value, str) and is_person(value):
            return value
    return None


def scripted_cell(pl: dict[str, Any]) -> bool:
    """A builder round a scripted stand-in made (kernel/demo.py's demo-builder), not a real runner."""
    return str(pl.get("final_model") or pl.get("model") or "") in SCRIPTED_MODELS


def _cell_actor(pl: dict[str, Any]) -> dict[str, Any]:
    runner = _d(pl.get("runner"))
    if scripted_cell(pl):                  # never "Gnomon" for what a script stood in for
        return {"kind": "agent", "name": "demo-builder (scripted)", "harness": "scripted", "role": "builder",
                "model": pl.get("final_model") or pl.get("model")}
    return {"kind": "agent", "name": runner.get("label") or "Builder cell", "harness": runner.get("name") or "gnomon",
            "role": "builder", "model": pl.get("final_model") or pl.get("model")}


def _outcome(pl: dict[str, Any]) -> str:
    """How a builder round ended, in words (never Gnomon's bare bucket name, "result")."""
    if pl.get("escalated"):
        return "escalated"
    if pl.get("bucket") == "apparatus_failure":
        return "the runner failed" + (f" ({str(pl.get('stop_reason'))[:80]})" if pl.get("stop_reason") else "")
    said = "finished" if pl.get("code") in (0, None) else f"ended with code {pl.get('code')}"
    return said + (f" after {pl['tool_steps']} tool steps" if pl.get("tool_steps") else "")


def _cell_line(pl: dict[str, Any]) -> str:
    who = "The scripted builder (demo-builder)" if scripted_cell(pl) else "Builder cell"
    return f"{who} worked on {pl.get('task')} (round {pl.get('round')}): {_outcome(pl)}"


def _model_line(pl: dict[str, Any]) -> str:
    asked = "answered from a script (demo)" if pl.get("runner") == "scripted" else f"asked {pl.get('model')}"
    return f"Rihma's {pl.get('role')} {asked}" + (f" on {pl['task']}" if pl.get("task") else "")


def _automation(kind: str, pl: dict[str, Any]) -> str | None:
    """The automation a record is the work of, or None: its own run (``automation_ran``), what its action recorded
    (``automation_suite``, ``automation_notice``, ``probe_check_enabled``), a check run it started (``via``
    "automation AU-..."), or a check's own schedule ("schedule")."""
    via = str(pl.get("via") or "")
    if via.startswith("automation "):
        return via.split(" ", 1)[1].strip() or "an automation"
    if kind == "automation_ran":
        return str(pl.get("id") or "an automation")
    if kind in AUTOMATION_KINDS and pl.get("automation"):
        return str(pl["automation"])
    return "schedule" if via == "schedule" else None


def _automation_actor(aid: str, pl: dict[str, Any], person: str | None) -> dict[str, Any]:
    """An automation as who acted, with the person whose rights it ran with as its operator (F6)."""
    if aid == "schedule":
        return {"kind": "automation", "name": f"the {pl.get('check') or 'check'} check's schedule",
                "automation": None, "operator": person}
    return {"kind": "automation", "name": aid, "automation": aid, "operator": person,
            **({"run": pl["run"]} if isinstance(pl.get("run"), str) else {})}


def actor(kind: str, pl: dict[str, Any]) -> dict[str, Any]:
    """Who acted in a ledger record: a person, Rihma in a role, an agent with its harness, an automation, the system.
    An automation's run, and what it recorded, is the automation's, never the person whose rights it ran with."""
    if kind == "cell_ran":
        return _cell_actor(pl)
    if kind == "model_run":
        return {"kind": "rihma", "name": "Rihma", "role": pl.get("role"),
                "model": "scripted" if pl.get("runner") == "scripted" else pl.get("model")}
    person = _person(pl, kind)
    if kind.startswith("cloud_"):     # cld: cloud agents' outputs name the agent (kernel/cloud_follow.py)
        return __import__("kernel.cloud_follow", fromlist=["x"]).actor(kind, pl, person, _automation(kind, pl))
    if kind == "dev_session_recorded":
        return {"kind": "agent", "name": pl.get("harness"), "harness": pl.get("harness"), "operator": person}
    if kind == "mcp_write":
        return {"kind": "agent", "name": "an agent over MCP", "harness": "mcp", "operator": person}
    if aid := _automation(kind, pl):
        return _automation_actor(aid, pl, person)
    if pl.get("automation") and not person:
        return {"kind": "automation", "name": str(pl.get("automation"))}
    if kind in PROCESS_SIGNED and not person and isinstance(pl.get("by"), str) and pl["by"].strip():
        return {"kind": "automation", "name": pl["by"]}        # SW-govern-1: "a later run of the check"
    if person:
        return {"kind": "person", "name": person, "persona": pl.get("persona")}
    return {"kind": "system", "name": "Rihmasto"}


def _gate(pl: dict[str, Any]) -> str:
    return f"Gate round {pl.get('round')} on {pl.get('task')}: {pl.get('verdict')}"


def _session(pl: dict[str, Any]) -> str:
    said = f"{pl.get('harness')} session {'started' if pl.get('event') == 'start' else 'ended'}"
    if pl.get("event") == "end" and pl.get("commits") is not None:
        said += f": {pl.get('commits')} commits, {pl.get('files_changed', 0)} files changed"
    return said + (f" on {pl['branch']}" if pl.get("branch") else "")


def _decided(pl: dict[str, Any]) -> str:
    """A decision's line, naming its card, or what it answered (a question, a task) when it has no card (FR-DEV2)."""
    refs = _d(pl.get("refs"))
    named = pl.get("card") or next((str(v) for v in refs.values() if isinstance(v, (str, int)) and v != ""), None)
    return f"Decided {named or pl.get('id') or 'a decision'} ({pl.get('kind')}): {pl.get('verdict')}"


LINES = {
    "cell_ran": _cell_line,
    "gate": _gate,
    "merged": lambda pl: f"{pl.get('task')} merged into main",
    "escalated": lambda pl: f"{pl.get('task')} escalated to a person as {pl.get('card')}",
    "decision": _decided,
    "model_run": _model_line,
    "agent_handoff": lambda pl: "Handed off to " + (
        "Gnomon's builder cell through " + str(pl.get("filed")) if pl.get("via") == "run"
        else devhandoffs.AGENT_WORDS.get(str(pl.get("to")), str(pl.get("to")))) + (
        f" for {pl['change']}" if pl.get("change") else ""),
    "dev_session_recorded": _session,
    "dev_looked": lambda pl: "Read the development briefing (Got it)",
    "mcp_write": lambda pl: f"Proposed over MCP: {pl.get('action')}",
    "workspace_opened": lambda pl: f"Opened a workspace with {pl.get('agent')} on {pl.get('branch')}",
    "agent_sessions_observed": lambda pl: "Recorded what the agent observability hub shows",
    "card_opened": lambda pl: f"{pl.get('id')} opened for a person to decide ({str(pl.get('kind')).replace('_', ' ')})",
    "escalation_resolved":lambda pl: f"Escalation on {pl.get('task')} resolved: {pl.get('verdict')}",
    "automation_ran": lambda pl: f"{pl.get('id')} ran ({pl.get('trigger')}): {pl.get('outcome')}" + (
        f", {pl['verdict']}" if pl.get("verdict") else "") + (f" [{pl['run']}]" if pl.get("run") else ""),
    "build_round": lambda pl: "A build round ended: " + ", ".join(f"{k} {v}" for k, v in (pl.get("results") or {})
                                                                  .items()),
}


def line(kind: str, pl: dict[str, Any]) -> str:
    """What a ledger record says, in a short line (the kind in words when no line is written for it)."""
    fn = LINES.get(kind)
    try:
        return fn(pl) if fn else kind.replace("_", " ").capitalize()
    except (TypeError, ValueError, AttributeError):
        return kind.replace("_", " ").capitalize()


def _ends(project: Any) -> dict[str, dict[str, Any]]:
    """Each session's end as it stands now: a later end updates it with the whole session (FR-DEV2)."""
    from kernel.devsessions import sessions

    keep = ("commits", "files_changed", "branch")
    return {str(s["id"]): {k: s[k] for k in keep if k in s} for s in sessions(project)
            if s.get("event") == "end" and s.get("id")}


def _from_ledger(project: Any) -> list[dict[str, Any]]:
    out = []
    ends = _ends(project)
    for rec in project.ledger().records():
        event = _d(_d(rec).get("event"))
        kind = str(event.get("kind") or "")
        if not kind or kind in SKIP:
            continue
        pl = _d(event.get("payload"))
        said = {**pl, **ends.get(str(pl.get("id")), {})} if kind == "dev_session_recorded" else pl
        out.append({"id": f"L-{rec.get('seq')}", "source": "ledger", "at": event.get("at"), "kind": kind,
                    "who": actor(kind, pl), "what": line(kind, said), "task": pl.get("task"),
                    "record": ledger_record(rec)})
    return out


def _channel_who(author: dict[str, Any]) -> dict[str, Any]:
    keep = ("kind", "name", "harness", "role", "persona", "operator")
    return {k: author.get(k) for k in keep if author.get(k)}


TITLE_KEYS = ("title", "summary", "subject", "name", "message", "text")
SEVERITY_ORDER = ("critical", "high", "medium", "low", "info")


def _sev_order(kv: tuple[str, int]) -> tuple[int, str]:
    """The worst level first; a level Rihmasto does not know after the known ones."""
    return (SEVERITY_ORDER.index(kv[0]) if kv[0] in SEVERITY_ORDER else len(SEVERITY_ORDER), kv[0])


def _json_said(doc: dict[str, Any], ref: str) -> str:
    """A JSON object an agent posted, in words: its title and what its lists hold (with their severities)."""
    head = next((" ".join(doc[k].split()) for k in TITLE_KEYS if isinstance(doc.get(k), str) and doc[k].strip()),
                "A structured message")
    parts = []
    for key, val in doc.items():
        if isinstance(val, list) and val:
            sev: dict[str, int] = {}
            for x in val:
                if isinstance(x, dict) and x.get("severity"):
                    sev[str(x["severity"]).lower()] = sev.get(str(x["severity"]).lower(), 0) + 1
            levels = ", ".join(f"{n} {w}" for w, n in sorted(sev.items(), key=_sev_order))   # every level said
            parts.append(f"{len(val)} {key}" + (f" ({levels})" if levels else ""))
    body = f"{head}: {'; '.join(parts[:3])}" if parts else head
    return f"{body[:200]} (the full message: {ref})"


def message_said(text: Any, ref: str = "") -> str:
    """A channel message as the trace says it: its words, or a posted JSON object's title and counts, never raw
    JSON (sweep SW-board-7)."""
    raw = str(text or "").strip()
    if raw.startswith("{"):
        try:
            doc = json.loads(raw)
        except ValueError:
            doc = None
        if isinstance(doc, dict):
            return _json_said(doc, ref)
    return " ".join(raw.split())[:240]


def _from_channel(project: Any) -> list[dict[str, Any]]:
    from kernel import agent_channel as ch

    out = []
    for m in ch.read(project)["messages"]:
        refs = _d(m.get("refs"))
        said = message_said(m.get("text"), m["id"])
        out.append({"id": m["id"], "source": "channel", "at": m.get("at"), "kind": m.get("kind"),
                    "who": _channel_who(_d(m.get("author"))), "what": said,
                    "task": (refs.get("tasks") or [None])[0], "record": {k: v for k, v in m.items() if k != "text"}})
    return out


class WindowRefused(ValueError):
    """A window the trace does not take, saying which it does."""


def since_of(window: str | None, now: dt.datetime) -> str | None:
    """The time a window ("24h", "7d", "30d", or an ISO time) starts at; None for all. Anything else is refused
    with what to give instead (FR-DEV2), never compared as text."""
    if not window or window == "all":
        return None
    if window in WINDOWS:
        return (now - dt.timedelta(days=WINDOWS[window])).isoformat().replace("+00:00", "Z")
    try:
        at = dt.datetime.fromisoformat(window.strip().replace("Z", "+00:00"))
    except ValueError:
        at = None
    if at is None or not window.strip()[:4].isdigit():
        raise WindowRefused(f"the window {window[:40]!r} is not one the trace takes: give 24h, 7d, 30d, all, or a "
                            "time such as 2026-11-25T09:00:00Z")
    at = at if at.tzinfo else at.replace(tzinfo=dt.UTC)
    return at.astimezone(dt.UTC).isoformat().replace("+00:00", "Z")


def _harness(item: dict[str, Any]) -> str | None:
    return item["who"].get("harness") or (item["who"].get("role") if item["who"].get("kind") == "rihma" else None)


def _keep(item: dict[str, Any], since: str | None, who: str | None, harness: str | None, task: str | None) -> bool:
    return ((not since or str(item.get("at") or "") > since) and (not who or item["who"].get("kind") == who)
            and (not harness or _harness(item) == harness) and (not task or item.get("task") == task))


def _from_local_agents(project: Any) -> list[dict[str, Any]]:
    """The coding agents' sessions on this machine, from the source the Swarm reads (kernel/agent_sessions.py)."""
    from kernel import agent_sessions

    found = agent_sessions.project_view(project)
    out = []
    for s in (found.get("sessions") or []):
        at = s.get("last_active_at") or s.get("started_at")
        if not at:
            continue
        state = "active" if s.get("active") else "recent"
        title = s.get("title") or s.get("last_prompt") or f"{s.get('harness_label')} session"
        extra = f" on {s['branch']}" if s.get("branch") else ""
        out.append({"id": f"LOC-{s['harness']}-{str(s['id'])[:8]}", "source": "local_agent", "at": at,
                    "kind": "local_agent_session",
                    "who": {"kind": "agent", "name": s.get("harness_label"), "harness": s.get("harness")},
                    "what": f"{s.get('harness_label')} ({state}{extra}): {str(title)[:180]}",
                    "task": None, "record": s})
    return out


def trace(project: Any, *, window: str | None = None, who: str | None = None, harness: str | None = None,
          task: str | None = None, limit: int = LIMIT) -> dict[str, Any]:
    """The project's timeline, newest first, with what it can be filtered by, and the time it was read at (now, by
    the factory's clock, so a picture of the window ends where the records do)."""
    every = _from_ledger(project) + _from_channel(project) + _from_local_agents(project)
    every.sort(key=lambda i: str(i.get("at") or ""), reverse=True)
    now = project.factory.clock.now()
    since = since_of(window, now)
    kept = [i for i in every if _keep(i, since, who, harness, task)]
    return {"project": project.pid, "since": since, "now": now.isoformat().replace("+00:00", "Z"),
            "window": window or "all", "total": len(kept),
            "items": kept[:limit], "shown": min(limit, len(kept)),
            "counts": {k: sum(1 for i in kept if i["who"].get("kind") == k) for k in WHO},
            "filters": {"who": list(WHO), "harnesses": sorted({h for i in every if (h := _harness(i))}),
                        "tasks": sorted({str(i["task"]) for i in every if i.get("task")}),
                        "windows": ["24h", "7d", "30d", "all"]}}


# Each build area's ledger lines go in its own block: LINES.update({"<kind>": lambda p: "<words>", ...}) (C16).
# >>> mch: projects on several machines (FR-MCH1, FR-MCH2)
LINES.update({
    "official_copy_set": lambda p: f"official copy moved to {p.get('machine') or 'this computer'}",
    "machine_copy_read": lambda p: f"official copy read from {p.get('machine')}"
                                   + (" (its branches moved)" if p.get("moved") else ""),
    "machine_copy_unreachable": lambda p: f"{p.get('machine')} did not answer ({p.get('verdict')}): not measured",
    "machine_copy_read_asked": lambda p: f"Read now asked of {p.get('machine')}",
    "machine_copy_probed": lambda p: f"a folder on {p.get('machine')} checked, read-only ({p.get('verdict')})"})
# <<< mch

# >>> dev: development as it happens (FR-DEV3, FR-DEV4, FR-OBS2)
LINES.update({   # FR-DEV3, FR-DEV4: who turned reading on, issued a relay token, mapped a folder; never an address
    "dev_reading_set": lambda pl: f"Reading development on {pl.get('machine')} turned "
                                  f"{'on' if pl.get('on') else 'off'}",
    "dev_folder_mapped": lambda pl: f"A folder ({pl.get('folder')}) on {pl.get('machine')} made this project's",
    "dev_folder_unmapped": lambda pl: f"A folder ({pl.get('folder')}) on {pl.get('machine')} no longer this project's",
    "dev_relay_token_issued": lambda pl: f"Relay token {pl.get('token')} issued for {pl.get('machine')}",
    "dev_relay_token_revoked": lambda pl: f"Relay token {pl.get('token')} revoked",
    "dev_imported": lambda pl: f"A development reading of {pl.get('machine')} imported ({pl.get('events')} events)",
    "dev_reading_forgotten": lambda pl: f"{pl.get('machine')}'s development reading forgotten ({pl.get('events')})"})
# <<< dev

# >>> run: following existing deployments (FR-DPL1..3)
LINES.update({
    "deployment_followed": lambda pl: f"started following {pl.get('deployment')} ({pl.get('environment')})",
    "deployment_changed": lambda pl: f"changed the followed deployment {pl.get('deployment')}",
    "deployment_unfollowed": lambda pl: f"stopped following {pl.get('deployment')}",
    "deployment_seen": lambda pl: (f"{pl.get('deployment')} runs {pl.get('commit') or pl.get('version')}"
                                   + (" (first reading)" if pl.get("first") else " (a new deploy)")),
})
# <<< run

# >>> cld: cloud and remote agents' outputs (FR-CLD1, FR-CLD2)
LINES.update(__import__("kernel.cloud_follow", fromlist=["LINES"]).LINES)
# <<< cld

# >>> ins: insights from elsewhere (FR-INS3, FR-INS4)
LINES.update({   # insights from elsewhere (FR-INS3, FR-INS4): ids and counts, never words
    "insight_feed_added": lambda pl: f"{pl.get('person')} added the insight feed {pl.get('feed')} ({pl.get('kind')})",
    "insight_feed_stopped": lambda pl: f"{pl.get('person')} stopped the insight feed {pl.get('feed')}",
    "insight_feed_read": lambda pl: f"insight feed {pl.get('feed')} read: {pl.get('verdict')}, {pl.get('new')} new",
    "insights_pushed": lambda pl: f"{pl.get('new')} insights pushed to {pl.get('feed')} with {pl.get('token')}",
    "insight_offered": lambda pl: f"{pl.get('agent')} offered insight {pl.get('item')} for {pl.get('operator')}",
    "insights_pasted": lambda pl: f"{pl.get('person')} pasted {len(pl.get('items') or [])} insights",
    "insights_accepted": lambda pl: f"{pl.get('person')} accepted {len(pl.get('items') or [])} insights as "
                                    f"{', '.join(pl.get('cards') or [])}",
    "insights_dismissed": lambda pl: f"{pl.get('person')} dismissed {len(pl.get('items') or [])} insights "
                                     f"({pl.get('reason')})",
    "insights_routed": lambda pl: f"{len(pl.get('items') or [])} insights routed",
})
# <<< ins

# >>> rev: agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1)
LINES.update({
    "agent_review_started": lambda p: f"{p.get('person')} handed agent review {p.get('review')} to {p.get('to')}",
    "agent_review_report_filed": lambda p: f"Findings report for {p.get('review')} filed ({p.get('via')}, "
                                           f"{p.get('findings')} findings)",
    "agent_review_finding_accepted": lambda p: f"{p.get('person')} accepted {p.get('review')} {p.get('finding')} as "
                                               f"{p.get('card')}",
    "agent_review_finding_dismissed": lambda p: f"{p.get('person')} dismissed {p.get('review')} {p.get('finding')}",
    "agent_review_refiled": lambda p: f"{p.get('person')} filed {p.get('card')} as agent review {p.get('review')}",
    "agent_review_withdrawn": lambda p: f"{p.get('person')} withdrew agent review {p.get('review')}"})
# <<< rev

# >>> conn: Test connection everywhere (FR-RCH2, FR-RCH3)
# <<< conn


__all__ = ["WHO", "WindowRefused", "actor", "line", "since_of", "trace"]
