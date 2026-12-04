"""Nudges reach a coding agent on another machine (FR-RMN1): its remote hook pulls them with a pull token.

A nudge (kernel/nudge.py) reached only a session on this computer: the hook Rihmasto installs reads the mailbox from
the local home. A session on another machine (a GPU machine, a build server) was "reached by an ask" at best. Here a
named person issues a **pull token** (a kind of kernel/scoped_tokens.py, ``np_``) for one machine of the machines
list (kernel/machines.py), scoped to projects (one, several or ``*``) and coding-agent tools, for 1 to 90 days,
shown once, kept only as its sha256. It is platform-wide (one store, per machine) and scoped per project; who may
issue and revoke it is the machines list's rule (a developer or IT alone, IT in a team).

The remote hook (kernel/nudge_remote_hook.py, one standard-library file installed in the agent's folder on that
machine) calls the intake door (kernel/intake_door.py) with the token in ``X-Rihmasto-Token``:

- ``POST /i/v1/nudges/pull`` ``{project, harness, session, event, cwd}``: the session's presence beat is kept with its
  machine, the nudges for it are claimed (delivered ``how`` "remote hook", its machine), the asks to that agent on
  that machine are delivered too (kernel/asks.py ``remote hook``), and the answer is the same hook output the local
  hook gives (``hookSpecificOutput.additionalContext``, or a Stop's block with its reason);
- ``POST /i/v1/nudges/answer`` ``{project, nudge, answer}``: the agent's reply, filed in the channel as a reply to the
  nudge's message in the agent's name, vouched for by the token's issuer.

``reach_of`` gives the Swarm its level for a session on that machine (kernel/swarm_reach.py ``remote_live``: hears
you there, when the token pulled in the last ``LIVE_MIN`` minutes), or the fix: install the remote hook. The ledger
keeps ids only: ``nudge_pull_token_issued``, ``nudge_pull_token_revoked``, and ``nudge_delivered`` gains the machine.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

from kernel import agent_channel as ch
from kernel import asks, machines, nudge, scoped_tokens
from kernel.learn import FACTORY_PID

KIND = "nudge_pull"
ISSUED, REVOKED = "nudge_pull_token_issued", "nudge_pull_token_revoked"
LIVE_MIN = 10
PULL_S = 60
TOOLS = tuple(t for t in nudge.TARGETS if t != nudge.ANY)
EVENTS = ("SessionStart", "UserPromptSubmit", "PostToolUse", "Stop", "Notification", "SessionEnd")
DELIVER = ("SessionStart", "UserPromptSubmit", "PostToolUse", "Stop")
HOOK_FILE = "nudge_remote_hook.py"


Refused = scoped_tokens.TokenRefused


def _projects_of(factory: Any, asked: dict[str, Any]) -> list[str]:
    projects = asked.get("projects") or ["*"]
    if not isinstance(projects, list) or not all(isinstance(p, str) for p in projects):
        raise Refused("projects is a list of project ids, or [\"*\"] for all", 400)
    if "*" in projects:
        return ["*"]
    unknown = sorted(set(projects) - {p.pid for p in factory.projects()})
    if unknown:
        raise Refused(f"there is no project {unknown[0]}", 400)
    return sorted(set(projects))


def _scope(factory: Any, asked: dict[str, Any]) -> dict[str, Any]:
    m = machines.resolve(factory, str(asked.get("machine") or "")) or machines.get(factory, str(asked.get("machine")))
    if m is None:
        raise Refused("a pull token is for one machine of the machines list: add it there first", 400)
    tools = asked.get("tools") or ["claude-code"]
    if not isinstance(tools, list) or not tools or any(t not in TOOLS for t in tools):
        raise Refused(f"tools is a list of {', '.join(TOOLS)}", 400)
    return {"machine": m["name"], "projects": _projects_of(factory, asked), "tools": sorted(set(tools))}


scoped_tokens.register(scoped_tokens.Kind(
    key=KIND, prefix="np_", label="pull token", issuers=machines.editors, scope=_scope, issued=ISSUED,
    revoked=REVOKED, logged=("machine", "projects", "tools"), days=(1, 30, 90), per_minute=90))


# -- issue, list, revoke ----------------------------------------------------------------------------------------

def setup(front: str | None, token: str, pid: str | None, tools: list[str]) -> dict[str, Any]:
    """What to put on the machine: the environment (never in a settings file) and the hooks snippet."""
    base = (front or "https://<this cockpit's https front>").rstrip("/")
    project = pid or "<project id>"

    def cmd(event: str) -> str:
        return f"python ~/.rihmasto/{HOOK_FILE} --pid {project} --harness claude-code --event {event}"
    snippet = {"hooks": {e: [{"hooks": [{"type": "command", "command": cmd(e)}]}] for e in DELIVER}}
    return {"env": f"RIHMA_PULL_TOKEN={token}\nRIHMA_COCKPIT={base}", "settings": json.dumps(snippet, indent=2),
            "where": ".claude/settings.local.json in the project's folder on that machine (git ignores it)",
            "script": f"rihmasto agent-delivery remote-hook > ~/.rihmasto/{HOOK_FILE}", "tools": tools}


def issue(factory: Any, *, machine: str, projects: list[str] | None, tools: list[str] | None, person: str,
          persona: str, days: int | None = None, front: str | None = None) -> dict[str, Any]:
    """A new pull token, shown once, with what to set up on the machine."""
    got = scoped_tokens.issue(factory, KIND, {"machine": machine, "projects": projects or ["*"],
                                              "tools": tools or ["claude-code"]}, person=person, persona=persona,
                              days=days)
    scope = got["scope"]
    one = scope["projects"][0] if scope["projects"] != ["*"] else None
    return {"id": got["id"], "token": got["token"], "expires": got["expires"], **scope, "local_only": front is None,
            "setup": setup(front, got["token"], one, scope["tools"]),
            "said": f"Pull token {got['id']} for {scope['machine']}: platform-wide, scoped to "
                    f"{'every project' if one is None and scope['projects'] == ['*'] else ', '.join(scope['projects'])}"
                    f". Shown once: copy it now. It lasts until {got['expires'][:10]}."
                    + ("" if front else " This cockpit has no https front yet (--public-origin): the machine reaches "
                       "it only through one.")}


def listed(factory: Any) -> list[dict[str, Any]]:
    """Every pull token: machine, projects, tools, who, expiry, its last pull and counts; never the token."""
    out = []
    for r in scoped_tokens.listed(factory, KIND):
        counts, scope = r.get("counts") or {}, r.get("scope") or {}
        out.append({"id": r["id"], "machine": scope.get("machine"), "projects": scope.get("projects"),
                    "tools": scope.get("tools"), "person": r.get("person"), "made_at": r.get("made_at"),
                    "expires": r.get("expires"), "state": r.get("state"), "last_pull": r.get("last_used_at"),
                    "pulls": int(counts.get("pulls") or 0), "delivered": int(counts.get("delivered") or 0),
                    "scope_said": "platform-wide, scoped to " + ("every project" if scope.get("projects") == ["*"]
                                                                 else ", ".join(scope.get("projects") or []))})
    return out


def stored_id(tid: Any) -> str:
    text = str(tid or "").strip()
    return "NP-" + text[3:].lower() if text[:3].upper() == "NP-" else text


def revoke(factory: Any, tid: str, *, person: str, persona: str, why: str = "") -> dict[str, Any]:
    tid = stored_id(tid)
    got = scoped_tokens.revoke(factory, KIND, tid, person=person, persona=persona, why=why)
    return {"id": tid, "state": got["state"], "said": f"Pull token {tid} revoked: its remote hook is refused now."}


def _minutes(stamp: Any, now: dt.datetime) -> float:
    """Minutes since ``stamp``; never pulled (or unreadable) is longer ago than any pull."""
    try:
        at = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return float("inf")
    return (now - at).total_seconds() / 60


def _not_heard(machine: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    last = max((t.get("last_pull") or "" for t in rows), default="")
    said = (f"Its remote hook on {machine} last pulled at {last[:16].replace('T', ' ')}" if last else
            f"Pull token {rows[0]['id']} for {machine} has never been used")
    return {"level": None, "machine": machine, "token": rows[0]["id"],
            "said": said + ": install the remote hook in the project's folder there, with the token in its "
                           "environment.",
            "fix": {"kind": "remote_hook", "label": "Install the remote hook", "machine": machine,
                    "said": "Set RIHMA_PULL_TOKEN and RIHMA_COCKPIT there and add the hooks snippet"}}


def _covers(t: dict[str, Any], machine: str, harness: str | None, pid: str | None) -> bool:
    if t["state"] != "live" or t["machine"] != machine:
        return False
    if harness is not None and harness not in (t.get("tools") or []):
        return False
    projects = t.get("projects") or []
    return pid is None or "*" in projects or pid in projects


def reach_of(factory: Any, machine: str | None, harness: str | None = None,
             pid: str | None = None) -> dict[str, Any] | None:
    """The reach a session on ``machine`` has through a pull token: live (it pulled lately), or the fix; None when no
    live token is for that machine (and ``pid``, when given)."""
    if not machine:
        return None
    rows = [t for t in listed(factory) if _covers(t, machine, harness, pid)]
    if not rows:
        return None
    now = factory.clock.now()
    fresh = [t for t in rows if _minutes(t.get("last_pull"), now) <= LIVE_MIN]
    if not fresh:
        return _not_heard(machine, rows)
    return {"level": "remote_live", "machine": machine, "token": fresh[0]["id"],
            "said": f"Its remote hook on {machine} pulled at {str(fresh[0]['last_pull'])[11:16]}: a nudge reaches "
                    "it at its next prompt, tool call or stop there."}


# -- what the door serves ---------------------------------------------------------------------------------------

def _body(raw: bytes) -> dict[str, Any]:
    try:
        got = json.loads(raw.decode("utf-8")) if raw.strip() else {}
    except (UnicodeDecodeError, ValueError):
        raise ValueError("send a JSON object") from None
    if not isinstance(got, dict):
        raise ValueError("send a JSON object")
    return got


def _project(factory: Any, scope: dict[str, Any], pid: str) -> Any:
    wanted = scope.get("projects") or []
    if not pid or pid == FACTORY_PID or ("*" not in wanted and pid not in wanted):
        raise Refused(f"{pid or 'that project'} is outside this pull token's projects", 403)
    try:
        return factory.project(pid)
    except KeyError:
        raise Refused(f"there is no project {pid}", 404) from None


def _beat(project: Any, harness: str, session: str, event: str, body: dict[str, Any], machine: str) -> None:
    """The session's presence beat, kept as the local hook keeps it, with the machine it runs on."""
    from kernel import agent_hook

    if agent_hook.beat(project.path("."), harness, session, event, {"cwd": body.get("cwd"),
                                                                     "message": body.get("message")}):
        path = agent_hook.presence_path(project.path("."), session)
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(json.dumps(doc | {"machine": machine, "how": "remote hook"}), encoding="utf-8")
        except (OSError, ValueError):
            pass


def _asks_text(project: Any, harness: str, machine: str) -> tuple[list[str], str]:
    """The asks to this agent on this machine, delivered by the remote hook (once each), and their words."""
    ids, lines = [], []
    for r in asks.listed(project):
        if (r["state"] in ("open", "delivered") and r["to"] == harness and r.get("machine") == machine
                and not any(d.get("how") == "remote hook" for d in r.get("delivered") or [])):
            asks.mark_delivered(project, r["id"], "remote hook")
            ids.append(r["id"])
            lines.append(f"[Rihmasto] ask {r['id']} from {r['by']}: {r['text']}"
                         + (f" (why: {r['why']})" if r.get("why") else "")
                         + f". Answer in the agent channel with reply_to {r['message']}.")
    return ids, "\n".join(lines)


def _call(scope: dict[str, Any], body: dict[str, Any]) -> tuple[str, str, str]:
    """The pull's tool, event and session, each checked against the token's scope."""
    harness, event = str(body.get("harness") or "claude-code"), str(body.get("event") or "")
    session = "".join(c for c in str(body.get("session") or "") if c.isalnum() or c == "-")[:64]
    if harness not in (scope.get("tools") or []):
        raise Refused(f"this pull token does not carry nudges to {harness}", 403)
    if event not in EVENTS or not session:
        raise ValueError(f"send the session's id and its event, one of {', '.join(EVENTS)}")
    return harness, event, session


def pull(factory: Any, token_row: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """One remote hook call: its beat, the nudges and asks for the session, and the hook's output."""
    from kernel import agent_hook

    scope = token_row.get("scope") or {}
    project = _project(factory, scope, str(body.get("project") or ""))
    harness, event, session = _call(scope, body)
    machine = str(scope.get("machine"))
    _beat(project, harness, session, event, body, machine)
    claimed: list[dict[str, Any]] = []
    ask_ids: list[str] = []
    ask_text = ""
    if event in DELIVER:
        claimed = nudge.claim(project, harness, session, event, how="remote hook", machine=machine)
        ask_ids, ask_text = _asks_text(project, harness, machine)
    text = "\n\n".join([*(nudge.delivered_text(project, n) for n in claimed), *([ask_text] if ask_text else [])])
    scoped_tokens.used(factory, token_row["id"], pulls=1, delivered=len(claimed) + len(ask_ids))
    return {"output": agent_hook.output(event, text), "nudges": [n["id"] for n in claimed], "asks": ask_ids,
            "machine": machine, "every": PULL_S}


def answer(factory: Any, token_row: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """The agent's reply to a nudge delivered on this machine, threaded under the nudge in the channel."""
    scope = token_row.get("scope") or {}
    project = _project(factory, scope, str(body.get("project") or ""))
    nid = str(body.get("nudge") or "").strip().upper()
    n = next((x for x in nudge.read(project)["nudges"] if x["id"] == nid), None)
    machine = str(scope.get("machine"))
    if n is None or (n.get("delivered") or {}).get("machine") != machine:
        raise Refused(f"no nudge {nid or '(none named)'} was delivered on {machine}", 404)
    words = " ".join(str(body.get("answer") or "").split())
    if not words or len(words) > ch.MAX_TEXT:
        raise ValueError(f"send the answer, at most {ch.MAX_TEXT} characters")
    harness = str(n["delivered"].get("harness") or n["to"])
    author = ch.agent(harness, str(token_row.get("person")), str(token_row.get("persona")),
                      harness=f"{harness} (remote hook on {machine})")
    msg = ch.post(project, author=author, kind="answer", text=words, refs={"message": n["message"]},
                  trace={"via": "remote hook", "nudge": nid, "machine": machine})
    project.log("nudge_answered_remote", {"nudge": nid, "message": msg["id"], "machine": machine,
                                          "token": token_row["id"]})
    return {"nudge": nid, "message": msg["id"], "said": f"Thank you: {nid} is answered in the agent channel."}


def door_pull(factory: Any, row: dict[str, Any], raw: bytes, ctype: str) -> tuple[int, dict[str, Any]]:
    return 200, pull(factory, row, _body(raw))


def door_answer(factory: Any, row: dict[str, Any], raw: bytes, ctype: str) -> tuple[int, dict[str, Any]]:
    return 200, answer(factory, row, _body(raw))


__all__ = ["KIND", "LIVE_MIN", "answer", "door_answer", "door_pull", "issue", "listed", "pull", "reach_of", "revoke",
           "setup", "stored_id"]
