"""The connections Rihmasto itself creates or reads, beyond the ones kernel/itdata.py lists (FR-CNX1).

The owner (2026-11-30) asked for one IT view of "what is connected vs needed": every integration the platform makes
or reads, with the variable or file it lives in, who wrote it and when, whether it is reached, and a Test and a
Disconnect. kernel/itdata.py already reads the model endpoints, relay channels, webhook sources, connectors,
registries, paved roads and website chats. This module adds, in the same item shape:

- **coding agents** (``agent``): Rihmasto's hooks and MCP server in a project folder's git-ignored
  ``.claude/settings.local.json`` and Claude Code's local MCP setting (written by kernel/ide_connect.py), one item
  per folder; and Rihmasto's server in the person's own ``~/.cursor/mcp.json`` (one, for every project);
- **machines** (``machine``): the computers in Rihmasto's list (kernel/machines.py), with how each is reached, its
  other names and CI runner labels, its last test and when it was last reached;
- **the code host** (``code_host``): GitHub's command line or a token in the environment, which Health's CI check
  and the Square's issues read with, listed when a project's code is on GitHub.

Each item also says who wrote it and when (``written``: the person, the time and the ledger record, or the file it
was found in when nothing recorded it), where it is kept (``kept_in``: files and variable names, never a value), how
it is tested (``test``) and how it is disconnected (``disconnect``: the way, or why not here). Reading writes
nothing; kernel/connect_actions.py tests and disconnects.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path
from typing import Any

from kernel import itdata as it

KIND_LABEL = {"agent": "Coding agents", "machine": "Machines", "code_host": "Code host"}
GITHUB_TOKENS = ("GITHUB_TOKEN", "GH_TOKEN")
CURSOR_ID = "agent:cursor"
GITHUB_ID = "code:github"
_ledger_cache: dict[str, tuple[tuple[int, int], list[dict[str, Any]]]] = {}


# -- the records a connection was written by ------------------------------------------------------------------

def records(project: Any, *kinds: str) -> list[dict[str, Any]]:
    """The project's ledger records of these kinds, oldest first; read once per change of the file."""
    path = Path(project.path("ledger.jsonl"))
    try:
        st = path.stat()
    except OSError:
        return []
    key = os.path.normcase(str(path))
    hit = _ledger_cache.get(key)
    if hit is None or hit[0] != (st.st_mtime_ns, st.st_size):
        rows = [r for r in project.ledger().records() if isinstance(r, dict) and isinstance(r.get("event"), dict)]
        hit = ((st.st_mtime_ns, st.st_size), rows)
        _ledger_cache[key] = hit
    return [r for r in hit[1] if r["event"].get("kind") in kinds]


def written(rec: dict[str, Any] | None, ledger: str, what: str) -> dict[str, Any]:
    """Who wrote a connection and when, from its ledger record (its id L-<seq> in ``ledger``)."""
    if rec is None:
        return {"by": None, "at": None, "record": None, "ledger": None, "what": what}
    pay = rec["event"].get("payload") or {}
    return {"by": pay.get("person") or pay.get("by"), "persona": pay.get("persona"), "at": rec["event"].get("at"),
            "record": f"L-{rec.get('seq')}", "ledger": ledger, "what": what}


def _found(what: str, path: str) -> dict[str, Any]:
    return {"by": None, "at": _mtime(path), "record": None, "ledger": None,
            "what": f"{what}; no ledger record says who wrote it, so the time is the file's"}


def _mtime(path: str) -> str | None:
    import datetime as dt

    try:
        t = Path(path).stat().st_mtime
    except OSError:
        return None
    return dt.datetime.fromtimestamp(t, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def folder_key(folder: str) -> str:
    """A folder's short stable key in an item's id (its path is shown beside it, never parsed from the id)."""
    return hashlib.sha1(os.path.normcase(str(Path(folder))).encode("utf-8")).hexdigest()[:10]


# -- coding agents --------------------------------------------------------------------------------------------

def _section(folder: Path, pid: str) -> bool:
    """Whether the folder's local settings hold this project's session-start hook (the older, start-only one)."""
    try:
        data = json.loads((folder / ".claude" / "settings.local.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    starts = ((data.get("hooks") or {}) if isinstance(data, dict) else {}).get("SessionStart") or []
    mark = f" ide {pid} --section"
    return any(mark in str(h.get("command", "")) for e in starts if isinstance(e, dict)
               for h in e.get("hooks", []) if isinstance(h, dict))


def agent_folders(project: Any) -> list[str]:
    """The folders a coding agent may be connected in: the project's folders on this computer, and every folder a
    connect or a disconnect was recorded for (a folder named by hand). Only these are read or changed."""
    from kernel import project_origin

    out: dict[str, str] = {}
    try:
        for f in project_origin.folders(project):
            if f["here"]:
                out.setdefault(os.path.normcase(f["path"]), f["path"])
    except (OSError, ValueError, KeyError):
        pass
    for rec in records(project, "ide_connected", "ide_disconnected"):
        folder = str((rec["event"].get("payload") or {}).get("folder") or "")
        if folder and Path(folder).is_dir():
            out.setdefault(os.path.normcase(folder), folder)
    return list(out.values())


def _last_connect(project: Any, folder: str) -> tuple[dict[str, Any] | None, bool]:
    """The folder's last connect or disconnect record, and whether it left Claude Code connected."""
    mine = [r for r in records(project, "ide_connected", "ide_disconnected")
            if os.path.normcase(str((r["event"].get("payload") or {}).get("folder") or "")) == os.path.normcase(folder)]
    last = mine[-1] if mine else None
    pay = (last or {}).get("event", {}).get("payload") or {}
    return last, last is not None and last["event"]["kind"] == "ide_connected" and pay.get("tool") == "claude"


def _level(events: list[str], section: bool, settings: str) -> tuple[str, list[str], str]:
    """How a folder hears a nudge (live, at session start, or gone), what is missing and the note that says so."""
    if events:
        return "live", [], f"a nudge reaches its sessions at their next prompt, tool call or stop ({len(events)} hooks)"
    if section:
        return "section", [], ("only the session-start hook is there: a nudge waits for the next session; Connect it "
                               "again for live delivery")
    return "gone", [f"Rihmasto's hooks are no longer in {settings} (removed by hand?): Connect it again from the Agent "
                    "swarm or here, and its sessions hear a nudge again"], "connected once; the hooks are gone"


def _claude_item(project: Any, folder: str) -> dict[str, Any] | None:
    from kernel import ide_connect

    path = Path(folder)
    events = ide_connect.live_events(path, project.pid)
    section = _section(path, project.pid)
    last, connected = _last_connect(project, folder)
    if not events and not section and not connected:
        return None
    settings = str(path / ".claude" / "settings.local.json")
    level, missing, note = _level(events, section, settings)
    x = it.item(f"agent:claude:{folder_key(folder)}", "agent", f"Claude Code in {path.name}", direction="both",
                where=it.LOCAL, projects=[project.pid], scope="project", missing=missing, folder=folder,
                tool="claude", level=level, events=events, note=note, open=f"#/p/{project.pid}/swarm",
                data_classes=["the contract, the channel and the nudges, read through Rihmasto's MCP server"])
    x["kept_in"] = [settings + " (git-ignored)", f"Claude Code's local MCP setting for {folder} (~/.claude.json)"]
    x["written"] = written(last, project.pid, "Connect it, signed") if connected else \
        _found("found in the folder's local settings", settings)
    x["test"] = {"how": "agent", "said": "reads the settings file again and asks Claude Code whether its rihma "
                                         "server is set for the folder"}
    x["disconnect"] = {"how": "agent", "label": "Disconnect",
                       "said": f"removes only Rihmasto's hooks from {settings} and its rihma server from Claude Code's "
                               "local setting there; every other hook and setting stays"}
    return x


def agents_of(project: Any) -> list[dict[str, Any]]:
    """Claude Code, connected to Rihmasto in each of the project's folders on this computer."""
    if str(project.pid).startswith("_"):
        return []
    out = []
    for folder in agent_folders(project):
        try:
            got = [_claude_item(project, folder), _cursor_hooks_item(project, folder)]
        except (OSError, ValueError):
            continue
        out += [x for x in got if x is not None]
    return out


def _cursor_hooks_item(project: Any, folder: str) -> dict[str, Any] | None:
    """Rihmasto's Cursor hooks in one folder's .cursor/hooks.json (FR-SWM2-AC-3), when they are there."""
    from kernel import cursor_hooks

    events = cursor_hooks.events(folder, project.pid)
    if not events:
        return None
    path = cursor_hooks.path(folder)
    x = it.item(f"agent:cursor:{folder_key(folder)}", "agent", f"Cursor's hooks in {Path(folder).name}",
                direction="both", where=it.LOCAL, projects=[project.pid], scope="project", missing=[], folder=folder,
                tool="cursor", level="live" if cursor_hooks.live(folder, project.pid) else "partial", events=events,
                note="a nudge reaches a Cursor conversation at its next prompt or stop",
                open=f"#/p/{project.pid}/swarm",
                data_classes=["the nudges sent to Cursor, put into its conversation by Rihmasto's hook"])
    x["kept_in"] = [f"{path} (kept out of git by .git/info/exclude)"]
    x["written"] = _found("found in the folder's Cursor hooks", str(path))
    x["test"] = {"how": "agent", "said": "reads the hooks file again"}
    x["disconnect"] = {"how": "cursor_hooks", "label": "Disconnect",
                       "said": f"removes only Rihmasto's hooks from {path}; every other hook stays"}
    return x


def cursor_file(user_home: Path | None = None) -> Path:
    from kernel.agent_sessions import user_home as agents_home

    return (user_home or agents_home()) / ".cursor" / "mcp.json"


def cursor(factory: Any, user_home: Path | None = None) -> list[dict[str, Any]]:
    """Rihmasto's server in the person's own Cursor settings, when it is there or a connect recorded it."""
    path = cursor_file(user_home)
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except (OSError, ValueError):
        data = {}
    there = isinstance(data, dict) and "rihma" in (data.get("mcpServers") or {})
    last = None
    for p in factory.projects():
        for rec in records(p, "ide_connected"):
            if (rec["event"].get("payload") or {}).get("tool") == "cursor" and \
                    (last is None or str(rec["event"].get("at")) > str(last[1]["event"].get("at"))):
                last = (p.pid, rec)
    if not there and last is None:
        return []
    missing = [] if there else [f"Rihmasto's server is no longer in {path}: Connect Cursor again"]
    x = it.item(CURSOR_ID, "agent", "Cursor (your own settings)", direction="both", where=it.LOCAL, missing=missing,
                tool="cursor", note="Cursor reads the channel through Rihmasto's server; a folder with Rihmasto's "
                                    "Cursor hooks hears a nudge live, elsewhere it waits until it reads",
                open="#/agents",
                data_classes=["the contract, the channel and the nudges, read through Rihmasto's MCP server"])
    x["kept_in"] = [str(path)]
    x["written"] = written(last[1], last[0], "Connect it, signed") if last else _found("found in Cursor's settings",
                                                                                         str(path))
    x["test"] = {"how": "cursor", "said": "reads Cursor's settings again and checks the server's command is here"}
    x["disconnect"] = {"how": "cursor", "label": "Disconnect",
                       "said": f"removes only the rihma server from {path}, and Rihmasto's Cursor hooks in each "
                               "connected folder; every other server and hook stays"}
    return [x]


# -- machines -----------------------------------------------------------------------------------------------------

def _machine_where(m: dict[str, Any]) -> str:
    if m.get("reach") == "hand":
        return it.UNKNOWN
    host = str(m.get("address") or "").rsplit("@", 1)[-1]
    if m.get("reach") == "https":
        return it.locality(m.get("address"))
    if host and "." not in host:
        return it.NETWORK                      # an ssh alias or a host name on the owner's own network
    return it.locality("ssh://" + host)


def _machine_record(factory: Any, name: str) -> dict[str, Any] | None:
    from kernel.learn import factory_project

    own = factory_project(factory, False)
    if own is None:
        return None
    mine = [r for r in records(own, "machine_added", "machine_changed")
            if (r["event"].get("payload") or {}).get("machine") == name]
    return mine[-1] if mine else None


MACHINE_TEST = {"ssh": "ssh -o BatchMode=yes … exit", "https": "an https request",
                "hand": "nothing to test: it is reached by hand"}
MACHINE_NOTE = {"ssh": "Rihmasto tests it with one read-only ssh login that runs nothing",
                "https": "Rihmasto tests it with one read-only https request",
                "hand": "asks to its agents go by copy and paste"}


def machines_of(factory: Any) -> list[dict[str, Any]]:
    """Every machine of Rihmasto's list, as a connection: how it is reached and what was last said of it."""
    from kernel import machines
    from kernel.learn import FACTORY_PID

    out = []
    for m in machines.listed(factory):
        reach = m.get("reach") or "hand"
        how = {"ssh": f"ssh {m.get('address')}", "https": str(m.get("address")), "hand": "by hand"}[reach]
        names = [*(m.get("aliases") or []), *(m.get("labels") or [])]
        x = it.item(f"machine:{m['name']}", "machine", f"{m['name']} ({how})", direction="both",
                    where=_machine_where(m), host=str(m.get("address") or "").rsplit("@", 1)[-1] or None,
                    machine=m["name"], reach=reach, os=m.get("os") or "unknown",
                    agents=m.get("agents") or [], aliases=m.get("aliases") or [], labels=m.get("labels") or [],
                    note=MACHINE_NOTE.get(reach, MACHINE_NOTE["hand"]),
                    data_classes=["asks to its agents and their answers"], open="#/runners",
                    also=", ".join(names))
        x["kept_in"] = ["_factory/machines.json (Rihmasto's own list)"]
        rec = _machine_record(factory, m["name"])
        x["written"] = written(rec, FACTORY_PID, "added to the machines list, signed") if rec else \
            {"by": m.get("by"), "at": m.get("updated"), "record": None, "ledger": None,
             "what": "added to the machines list"}
        x["test"] = {"how": "machine", "said": "one read-only test: " + MACHINE_TEST.get(reach, MACHINE_TEST["hand"])}
        x["disconnect"] = {"how": "machine", "label": "Remove from the list",
                           "said": "takes it out of Rihmasto's list; asks already sent to it keep their record"}
        out.append(x)
    return out


# -- the code host ------------------------------------------------------------------------------------------------

def github(projects: list[str]) -> list[dict[str, Any]]:
    """GitHub's command line (signed in on this computer) or a token in the environment, when any project's code
    is on GitHub. The token's value is never read: only whether a variable of that name is set."""
    if not projects:
        return []
    gh = shutil.which("gh")
    tokens = [n for n in GITHUB_TOKENS if os.environ.get(n)]
    creds = [it.env_credential(n) for n in tokens]
    missing = [] if gh or tokens else [
        "neither GitHub's command line (gh) nor a GITHUB_TOKEN is on this computer: Rihmasto cannot read the CI runs "
        "or the issues of these projects. Install gh and sign in once (gh auth login), and Test again"]
    x = it.item(GITHUB_ID, "code_host", "GitHub (command line" + (" and token" if tokens else "") + ")", direction="in",
                where=it.OUTSIDE, host="github.com", credentials=creds, missing=missing, projects=projects,
                probe=None, data_classes=["CI runs, pull requests and issues, read only"],
                note="Health's CI check and the Square's issues read GitHub through it", open="#/health",
                gh=bool(gh))
    x["kept_in"] = (["gh's own sign-in on this computer (its keychain)"] if gh else []) + \
        [f"environment variable {n}" for n in tokens]
    x["written"] = {"by": None, "at": None, "record": None, "ledger": None,
                    "what": "set up on this computer outside Rihmasto (gh auth login, or the variable)"}
    x["test"] = {"how": "github", "said": "asks gh whether it is signed in (gh auth status); nothing is sent"}
    x["disconnect"] = {"why_not": "Rihmasto never holds the GitHub sign-in: sign out on this computer with "
                                  "gh auth logout, or unset the variable"}
    return [x]


# -- what every item says the same way --------------------------------------------------------------------------

def _model_written(factory: Any, x: dict[str, Any]) -> None:
    """A model endpoint: the last Models setup change of one of its roles, or the routing Rihmasto ships."""
    from kernel import lanes
    from kernel.learn import FACTORY_PID, factory_project

    roles = {r.split(" ")[0] for r in x.get("roles") or []}
    own = factory_project(factory, False)
    found = None
    for rec in records(own, "models_set", "models_preset_applied", "models_use") if own else []:
        pay = rec["event"].get("payload") or {}
        if pay.get("role") in roles or roles & set(pay.get("roles") or []):
            found = rec
    overlay = lanes.ROUTING_LOCAL_FILE.exists()
    x["written"] = written(found, FACTORY_PID, "set in Models setup, signed") if found else \
        {"by": None, "at": None, "record": None, "ledger": None,
         "what": "set on this machine (kernel/routing.local.json)" if overlay else
         "Rihmasto's shipped routing (kernel/routing.json)"}
    x["kept_in"] = (["kernel/routing.local.json (this machine)"] if overlay else ["kernel/routing.json (shipped)"]) + \
        [f"{c['name']} ({c['where']})" for c in x["credentials"]]
    x["test"] = {"how": "model", "said": "sends each of its roles' models a tiny prompt (Models setup's Test)"}


def _own_written(x: dict[str, Any], row: dict[str, Any] | None, what: str) -> None:
    row = row or {}
    x["written"] = {"by": row.get("by") or row.get("created_by"), "at": row.get("at") or row.get("created"),
                    "record": None, "ledger": None, "what": what}


def describe(factory: Any, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The items kernel/itdata.py reads, each given who wrote it and when, where it is kept, its Test and its
    Disconnect in the same words as the new kinds."""
    from kernel import embeds, hooks, relay

    own = {"relay": ({s["id"]: s for s in relay.subscriptions(factory)}, "added by IT as a relay subscription",
                     "relay/subscriptions.json"),
           "hook": ({s["id"]: s for s in hooks.sources(factory)}, "added by IT as a webhook source",
                    "hooks/sources.json"),
           "chat": ({e["id"]: e for e in embeds.embeds(factory)}, "created as a website chat",
                    "embeds.json (its key kept only as a hash)")}
    for x in items:
        if "written" in x:
            continue
        if x["kind"] == "model":
            _model_written(factory, x)
        elif x["kind"] in own:
            rows, what, path = own[x["kind"]]
            _own_written(x, rows.get(x["id"].split(":", 1)[-1]), what)
            x["kept_in"] = [path] + [c["name"] for c in x["credentials"]]
        else:
            x["written"] = {"by": None, "at": None, "record": None, "ledger": None,
                            "what": DECLARED.get(x["kind"], "IT's settings")}
            x["kept_in"] = [c["name"] for c in x["credentials"]]
        _ways(x)
    return items


DECLARED = {"integration": "declared in the project's spec", "road": "declared in IT's paved roads"}
PROBED = {"how": "probe", "said": "whether something answers at its address, and how fast"}
SETTINGS = {"how": "settings", "said": "whether its settings are in place"}
TURN_OFF = {"how": "turn_off", "label": "Turn off", "said": "IT turns it off through its own rule, signed with a "
                                                            "reason"}


def _ways(x: dict[str, Any]) -> None:
    """How an item kernel/itdata.py reads is tested, and turned off or why not here."""
    x.setdefault("test", dict(PROBED if x.get("probe") else SETTINGS))
    rule = x.get("disable") or {}
    x["disconnect"] = dict(TURN_OFF) if rule.get("how") else \
        {"why_not": rule.get("why_not") or "it has no switch of its own here"}


__all__ = ["CURSOR_ID", "GITHUB_ID", "KIND_LABEL", "agent_folders", "agents_of", "cursor", "cursor_file", "describe",
           "folder_key", "github", "machines_of", "records", "written"]
