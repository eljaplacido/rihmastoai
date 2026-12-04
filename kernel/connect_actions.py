"""What a person does on a connection from the IT view (FR-CNX1): Test it, Disconnect it, register the machine a
project's code comes from, and choose audit only or apply. Each is signed by a named person and recorded in the
ledger (the project's, or Rihmasto's own for the platform's connections).

- **Test** (``test``; any persona held): one read-only test of one connection, by its kind: a machine through the
  reachability doctor (kernel/reach.py: an ssh login that runs nothing, or one https request), GitHub through
  ``gh auth status``, a coding agent by reading its folder's settings again and asking Claude Code whether its rihma
  server is set there, Cursor by reading its settings, a model endpoint by Models setup's tiny prompt to each of its
  roles, anything else through kernel/itdata_actions.py's check. The result is kept with the others
  (``itdata/health.json``: when, by whom, passed or why not, the failures in a row) and recorded as
  ``connection_tested``. The same item tested again within ``AGAIN_S`` seconds answers with the result just kept,
  so one fix applied to twenty projects tests a machine once;
- **Disconnect** (``disconnect``; the developer or IT): a coding agent's Rihmasto hooks and MCP entry in one folder
  (every other hook and setting stays), Rihmasto's server in the person's own Cursor settings, or a machine taken
  out of the list; anything else is turned off through its own rule (kernel/itdata_actions.py ``disable``, IT);
- **Register the machine** (``register_machine``; the developer or IT, as the machines list): the ssh host a
  project's code comes from added to Rihmasto's own list, so it can be tested and asks carried there;
- **Audit only or apply** (``set_mode``; IT, the developer or the business owner): for one project or the platform.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel import connect_items as ci
from kernel import connect_needs, itdata, itdata_actions
from kernel.canon import DecisionRefused
from kernel.people import PERSONAS, is_person
from kernel.store import updating_json

DISCONNECTERS = ("developer", "it")
MODE_SETTERS = ("it", "developer", "business_owner")
AGAIN_S = 60
Runner = Callable[..., Any]


class NotHere(ValueError):
    """The connection is not tested or disconnected here: the message says where it is."""


def _signed(person: str, persona: str, allowed: tuple[str, ...] | None, what: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"refused: {person!r} is not a person; {what} is signed by a named person")
    if persona not in PERSONAS:
        raise DecisionRefused(f"refused: persona must be one of {', '.join(PERSONAS)}")
    if allowed is not None and persona not in allowed:
        raise DecisionRefused(f"refused: {what} is for the {' or '.join(allowed)} persona, not {persona}; switch "
                              "persona in the person chip")


def _model_tester(factory: Any, persona: str) -> None:
    """A model's Test sends its provider a tiny prompt (and may cost a token): IT's, as Models setup is, or anyone's
    working alone."""
    from kernel import teams

    if persona != "it" and not teams.is_solo(factory):
        raise DecisionRefused(f"refused: a model's Test is IT's in a team, not the {persona}'s; switch persona in the "
                              "person chip")


def _ledger(factory: Any, project: Any) -> Any:
    from kernel.learn import factory_project

    return project if project is not None else factory_project(factory)


def inventory(factory: Any, project: Any = None, base: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Every connection a project (or the platform) has, the new kinds with kernel/itdata.py's (``base``: those
    already read)."""
    from kernel import itdata_project as ip

    if project is not None:
        items = list(base if base is not None else ip.project_view(project)["items"]) + ci.agents_of(project)
    else:
        items = (list(base if base is not None else ip.platform_view(factory, stores=False)["items"])
                 + ci.machines_of(factory) + ci.cursor(factory))
        for p in factory.projects():
            if not p.pid.startswith("_"):
                items += ci.agents_of(p)
    items += ci.github(_github_projects(factory, project))
    if project is not None:
        items += [m for m in ci.machines_of(factory) if m["machine"] in _project_machines(project)]
    from kernel import connect_signals  # the Square's sources, Test and Stop collecting (FR-CNX1-AC-8)

    items += connect_signals.of(factory, project) if project is not None else connect_signals.every(factory)
    return ci.describe(factory, items)      # each with how it is tested and disconnected, in the same words


def _github_projects(factory: Any, project: Any = None) -> list[str]:
    from kernel import project_origin

    out = []
    for p in [project] if project is not None else factory.projects():
        if p.pid.startswith("_"):
            continue
        try:
            if project_origin.origin(p)["kind"] == "github":
                out.append(p.pid)
        except (OSError, ValueError, KeyError):
            continue
    return out


def _project_machines(project: Any) -> set[str]:
    from kernel import project_origin

    try:
        r = project_origin.resolve(project, sessions=False)
    except (OSError, ValueError, KeyError):
        return set()
    return set(r["machines"]["on"]) | ({r["origin"]["machine"]} if r["origin"].get("machine") else set())


ROLE_MODEL = "model:*"      # the model endpoint a named role uses as its own (Models setup's Test of one role)


def find(factory: Any, item_id: str, project: Any = None, role: str | None = None) -> dict[str, Any]:
    """One connection by its id; ``model:*`` with a role is the endpoint that role uses as its own."""
    for x in inventory(factory, project):
        if x["id"] == item_id or (item_id == ROLE_MODEL and x["kind"] == "model" and role in
                                  [r for r in x.get("roles") or [] if not r.endswith("(fallback)")]):
            return x
    raise KeyError(f"no connection {item_id!r} here: the view lists each one's id")


# -- Test ------------------------------------------------------------------------------------------------------------

def _claude_mcp(folder: str, run: Runner) -> tuple[bool | None, str]:
    exe = shutil.which("claude")
    if not exe:
        return None, "Claude Code is not on this computer, so its MCP setting cannot be asked"
    try:
        got = run([exe, "mcp", "get", "rihma"], cwd=folder, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"Claude Code did not answer ({type(exc).__name__})"
    return got.returncode == 0, ("its rihma server is set for the folder" if got.returncode == 0 else
                                 "Claude Code has no rihma server for the folder: Connect it again")


def _test_agent(x: dict[str, Any], run: Runner) -> dict[str, Any]:
    from kernel import ide_connect

    events = ide_connect.live_events(Path(x["folder"]), x["projects"][0])
    mcp, said = _claude_mcp(x["folder"], run)
    if not events:
        return {"ok": False, "latency_ms": None, "why": x["missing"][0] if x["missing"] else
                "only the session-start hook is there: Connect it again for live delivery"}
    if mcp is False:
        return {"ok": False, "latency_ms": None, "why": said}
    return {"ok": True, "latency_ms": None, "why": f"{len(events)} hooks in place; {said}"}


def _test_cursor(x: dict[str, Any], user_home: Path | None) -> dict[str, Any]:
    path = ci.cursor_file(user_home)
    try:
        server = (json.loads(path.read_text(encoding="utf-8")).get("mcpServers") or {}).get("rihma")
    except (OSError, ValueError, AttributeError):
        server = None
    if not isinstance(server, dict):
        return {"ok": False, "latency_ms": None, "why": f"Rihmasto's server is not in {path}: Connect Cursor again"}
    cmd = str(server.get("command") or "")
    if cmd and not (Path(cmd).exists() or shutil.which(cmd)):
        return {"ok": False, "latency_ms": None, "why": f"its command {cmd} is not on this computer: Connect it again"}
    return {"ok": True, "latency_ms": None, "why": "Rihmasto's server is in Cursor's settings and its command is here"}


def _test_model(factory: Any, x: dict[str, Any], person: str, role: str | None = None) -> dict[str, Any]:
    """Each of its roles' tiny prompt (or ``role``'s alone), each kept as that role's last Test."""
    from kernel import model_status, models_setup

    roles = [r.split(" ")[0] for r in x.get("roles") or [] if not r.endswith("(fallback)")]
    if role is not None:
        if role not in roles:
            raise KeyError(f"the {role.replace('_', ' ')} does not use {x['label']} as its own model")
        roles = [role]
    if not roles:
        return {"ok": None, "latency_ms": None, "why": "no role uses it as its own model: nothing to send"}
    results = []
    for one in dict.fromkeys(roles):
        got = models_setup.probe_role(one)
        model_status.keep(factory, one, got, person=person)
        results.append((one, got))
    if role is not None:
        got = results[0][1]
        return {"ok": bool(got.get("ok")), "latency_ms": got.get("latency_ms"), "probe": got,
                "why": f"the {role.replace('_', ' ')}'s model "
                       + (f"answered in {got.get('latency_ms')} ms" if got.get("ok") else f"failed: {got.get('error')}")}
    bad = [(r, g) for r, g in results if not g.get("ok")]
    if bad:
        return {"ok": False, "latency_ms": None, "why": f"the {bad[0][0].replace('_', ' ')}'s model: "
                                                        f"{bad[0][1].get('error')}"}
    ms = max((g.get("latency_ms") or 0) for _, g in results)
    return {"ok": True, "latency_ms": ms, "why": f"{len(results)} role(s) answered"}


def run_test(factory: Any, x: dict[str, Any], *, person: str, run: Runner = subprocess.run,
             reach_runner: Any = None, user_home: Path | None = None, role: str | None = None) -> dict[str, Any]:
    """One connection's test, by its kind; never a write outside the kept result."""
    from kernel import reach

    how = (x.get("test") or {}).get("how")
    if how == "machine":
        r = reach.test_machine(factory, x["machine"], runner=reach_runner)
        if r["verdict"] == "hand":
            return {"ok": None, "latency_ms": None, "why": r["said"]}
        return {"ok": r["ok"], "latency_ms": None, "why": r["said"], "fix": r.get("fix") or [],
                "draft": r.get("draft")}
    if how == "github":
        verdict = reach.test_gh(runner=reach_runner)
        return {"ok": verdict == "ok", "latency_ms": None,
                "why": "gh is signed in on this computer" if verdict == "ok" else reach.VERDICTS[verdict]}
    if how == "agent":
        return _test_agent(x, run)
    if how == "cursor":
        return _test_cursor(x, user_home)
    if how == "model":
        return _test_model(factory, x, person, role)
    return itdata_actions.check_one(x)


def test(factory: Any, item_id: str, *, person: str, persona: str, project: Any = None, run: Runner = subprocess.run,
         reach_runner: Any = None, user_home: Path | None = None, role: str | None = None,
         reuse: bool = False) -> dict[str, Any]:
    """Test one connection now (a model endpoint for one ``role`` only, when named), keep the result and record it.
    With ``reuse`` (a fix applied to many projects) the same item tested within a minute answers with the result
    just kept, so a machine is tested once, not once per project."""
    _signed(person, persona, None, "a test")
    x = find(factory, item_id, project, role)
    item_id = x["id"]
    if x["kind"] == "model":
        _model_tester(factory, persona)
    if (x.get("test") or {}).get("how") == "signal":   # a Square source: read it now (FR-CNX1-AC-8)
        from kernel import connect_signals

        r = connect_signals.test(factory, x, person=person, persona=persona)
        return {"id": item_id, "label": x["label"], **r, "said": f"{x['label']}: {r['why']}"}
    key = itdata.health_key(x)
    before = itdata.kept(factory, "health.json").get(key) or {}
    if reuse and before.get("by") == "check" and _recent(factory, before.get("at")):
        return {"id": item_id, "label": x["label"], **before, "again": True,
                "said": f"{x['label']}: tested {before.get('at')}, {'passed' if before.get('ok') else 'not passed'}: "
                        f"{before.get('why')}"}
    r = run_test(factory, x, person=person, run=run, reach_runner=reach_runner, user_home=user_home, role=role)
    at = factory.clock.stamp()
    with updating_json(itdata.state_path(factory, "health.json"), {}) as kept:
        prior = (kept.get(key) or {}).get("failures") or 0
        row = {"ok": r["ok"], "latency_ms": r.get("latency_ms"), "why": r["why"], "at": at, "by": "check",
               "person": person, "failures": prior + 1 if r["ok"] is False else 0}
        kept[key] = row
    _ledger(factory, project).log("connection_tested", {"id": item_id, "label": x["label"], "ok": r["ok"], "role": role,
                                                        "why": str(r["why"])[:300], "person": person,
                                                        "persona": persona,
                                                        "project": project.pid if project is not None else None})
    connect_needs.forget()
    word = {True: "passed", False: "did not pass", None: "had nothing to measure"}[r["ok"]]
    return {"id": item_id, "label": x["label"], **row, "fix": r.get("fix") or [], "draft": r.get("draft"),
            "probe": r.get("probe"),
            "said": f"{x['label']}: {word}: {r['why']}"}


def _recent(factory: Any, at: str | None) -> bool:
    import datetime as dt

    if not at:
        return False
    try:
        then = dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return False
    return 0 <= (factory.clock.now() - then).total_seconds() < AGAIN_S


# -- Disconnect --------------------------------------------------------------------------------------------------------

def _remove_claude_mcp(folder: str, run: Runner) -> str:
    exe = shutil.which("claude")
    if not exe:
        return "Claude Code is not on this computer: its local MCP setting was left as it is"
    try:
        got = run([exe, "mcp", "remove", "rihma", "--scope", "local"], cwd=folder, capture_output=True, text=True,
                  timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"Claude Code did not answer ({type(exc).__name__}); remove it there with claude mcp remove rihma"
    return "its rihma server was removed" if got.returncode == 0 else "it had no rihma server set for the folder"


def _remove_cursor(user_home: Path | None) -> int:
    path = ci.cursor_file(user_home)
    if not path.is_file():
        return 0
    data = json.loads(path.read_text(encoding="utf-8"))      # Cursor's own file: written as kernel/ide_connect does
    servers = listed if isinstance(data, dict) and isinstance(listed := data.get("mcpServers"), dict) else {}
    if servers.pop("rihma", None) is None:
        return 0
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return 1


def _remove_cursor_hooks(factory: Any) -> int:
    """Rihmasto's Cursor hooks out of every folder a project has on this computer; how many folders had them."""
    from kernel import cursor_hooks

    n = 0
    for p in factory.projects():
        for folder in ci.agent_folders(p) if not p.pid.startswith("_") else []:
            n += 1 if cursor_hooks.remove(folder, p.pid) else 0
    return n


def disconnect(factory: Any, item_id: str, *, person: str, persona: str, project: Any = None, reason: str = "",
               run: Runner = subprocess.run, user_home: Path | None = None) -> dict[str, Any]:
    """Disconnect one connection Rihmasto made: only its own entries go; everything else stays as it was."""
    from kernel import ide_connect, machines

    x = find(factory, item_id, project)
    how = (x.get("disconnect") or {}).get("how")
    if how == "turn_off":
        out = itdata_actions.disable(factory, item_id, person=person, persona=persona, reason=reason, project=project)
        return {**out, "said": f"{out['label']} is off."}
    if not how:
        raise NotHere(f"{x['label']} is not disconnected here: {(x.get('disconnect') or {}).get('why_not')}")
    if how == "signal":   # a Square source: stop collecting it, its signals kept (FR-CNX1-AC-8)
        from kernel import connect_signals

        said = connect_signals.stop(factory, x, person=person, persona=persona, reason=reason)
        return {"disconnected": item_id, "label": x["label"], "said": said}
    if how == "machine":
        out = machines.remove(factory, x["machine"], person=person, persona=persona)
        said = out["said"]
    else:
        _signed(person, persona, DISCONNECTERS, "disconnecting a coding agent")
        if how == "agent":
            owner = factory.project(x["projects"][0])
            out = ide_connect.disconnect(owner, person=person, persona=persona, folder=x["folder"])
            mcp = _remove_claude_mcp(x["folder"], run)
            said = f"Disconnected Claude Code in {x['folder']}: {out['removed']} of Rihmasto's hooks removed; {mcp}."
        elif how == "cursor_hooks":     # one folder's Cursor hooks (FR-SWM2-AC-3)
            n = __import__("kernel.cursor_hooks", fromlist=["x"]).remove(x["folder"], x["projects"][0])
            said = f"Disconnected Cursor in {x['folder']}: {n} of Rihmasto's hooks removed; its other hooks stay."
        else:
            removed = _remove_cursor(user_home)
            hooks = _remove_cursor_hooks(factory)
            said = ("Disconnected Cursor: Rihmasto's server removed from your Cursor settings." if removed else
                    "Cursor had no Rihmasto server: nothing to remove.") + (
                f" Its hooks went from {hooks} folder{'s' if hooks != 1 else ''} too." if hooks else "")
    _ledger(factory, project).log("connection_disconnected", {"id": item_id, "label": x["label"], "reason": reason,
                                                              "person": person, "persona": persona,
                                                              "project": project.pid if project is not None else None})
    connect_needs.forget()
    return {"disconnected": item_id, "label": x["label"], "said": said}


# -- register the machine, choose the mode -------------------------------------------------------------------------

def _machine_fields(project: Any, name: str | None, address: str | None, reach: str, labels: Any
                    ) -> tuple[dict[str, Any] | None, dict[str, Any], str | None]:
    """(the machine already listed or None, the fields to keep, the origin's address) for register_machine."""
    from kernel import machines, project_origin

    org = project_origin.origin(project)
    host = str(org.get("host") or "") if org.get("kind") == "machine" else ""
    if not (name or host):
        raise ValueError("its code does not come from a machine over ssh: name the machine and its address")
    name = connect_needs.host_slug(name or host)
    known = machines.resolve(project.factory, address or host or name)
    fields: dict[str, Any] = ({"name": name, "reach": reach, "address": address or host or name} if known is None
                              else {"name": known["name"], "reach": known["reach"]})
    if fields["reach"] == "hand":
        fields.pop("address", None)
    if labels:
        fields["labels"] = sorted({*(known or {}).get("labels", []), *machines._labels(labels)})
    return known, fields, org.get("url")


def register_machine(project: Any, *, person: str, persona: str, name: str | None = None,
                     address: str | None = None, reach: str = "ssh", labels: Any = None) -> dict[str, Any]:
    """Add the machine the project's code comes from (or the one named, with the CI runner ``labels`` it carries) to
    Rihmasto's list; said when it is there. With labels and this computer's name, it says this computer runs the
    project's self-hosted CI runner (``reach`` hand: nothing connects to this computer)."""
    from kernel import machines, project_origin

    known, fields, url = _machine_fields(project, name, address, reach, labels)
    if known is not None and not labels:
        return {"machine": known, "added": False, "said": f"{known['name']} is in the machines list already."}
    out = machines.add(project.factory, fields, person=person, persona=persona)
    project.log("connection_machine_registered", {"machine": fields["name"], "for": url,
                                                  "labels": fields.get("labels") or [], "person": person,
                                                  "persona": persona})
    connect_needs.forget()
    project_origin.clear_cache()
    then = "" if fields["reach"] == "hand" else " Test it next, and Rihmasto knows whether it reaches it."
    return {**out, "said": out["said"] + then}


def set_mode(factory: Any, mode: str, *, person: str, persona: str, project: Any = None) -> dict[str, Any]:
    """Audit only (Rihma traces and offers no fix) or apply (Rihma offers the fixes, each confirmed), for one
    project or the platform."""
    _signed(person, persona, MODE_SETTERS, "choosing audit only or apply")
    if mode not in connect_needs.MODES:
        raise ValueError(f"the mode is one of {', '.join(connect_needs.MODES)}")
    at = factory.clock.stamp()
    with updating_json(itdata.state_path(factory, connect_needs.MODE_FILE), {}) as doc:
        where = project.pid if project is not None else "platform"
        if project is not None:
            doc.setdefault("projects", {})[project.pid] = mode
        else:
            doc["platform"] = mode
        doc.setdefault("set", {})[where] = {"by": person, "persona": persona, "at": at}
    _ledger(factory, project).log("connection_mode_set", {"mode": mode, "person": person, "persona": persona,
                                                          "project": project.pid if project is not None else None})
    connect_needs.forget()
    scope = project.meta.get("title") or project.pid if project is not None else "every project"
    said = (f"Connections of {scope}: audit only. Rihma traces what is missing and offers no fix." if mode == "audit"
            else f"Connections of {scope}: apply. Rihma offers each fix; you confirm it, signed.")
    return {"mode": mode, "project": project.pid if project is not None else None, "said": said}


__all__ = ["AGAIN_S", "DISCONNECTERS", "MODE_SETTERS", "NotHere", "disconnect", "find", "inventory",
           "register_machine", "run_test", "set_mode", "test"]
