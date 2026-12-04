"""Ask Rihma about a project's official copy on another machine, by rule from the real state (FR-MCH1-AC-7,
FR-MCH2-AC-5; guide, don't describe).

- "where does it live?", "which machine is it on?", "is the work on the laptop in Rihmasto?", "missä koodi on?":
  where the official copy is, how it was read and when, the machine last seen, the work in progress, then the next
  step by rule (``_next``);
- "read it from the laptop", "refresh from gpu-box": Read now (``read_machine_copy``);
- "make the laptop the official copy at C:/work/game", "the work now happens on gpu-box at ~/src/app", "move the
  official copy back to this computer": what changes and what stays, and the signed move (``set_official_copy``),
  offered only to a developer or IT (who may is said to anyone else);
- "adopt C:/work/game from the laptop": the folder checked now, read-only, and the adoption (``adopt_from_machine``);
- "check /srv/app on build-server": the check, run now, read-only, by a developer or IT (as the route: it reads with
  this computer's ssh keys, ``machine_ssh.USERS``, C14), on record in the factory's ledger (``machine_copy_probed``,
  ``via: chat``, with the person who asked and a short hash of the path); anyone else is told who may, and nothing
  runs on the machine;
- "attach the repo on build-server at /srv/app": attaching a machine's repository comes later; adopt it instead.

Each proposal is confirmed and signed by the person. Anything else returns None.
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "read_machine_copy": ("Read the project's official copy on its machine now", "POST",
                          "/api/projects/{pid}/copy/read", (), (), "copy_read"),
    "set_official_copy": ("Make this the project's official copy", "POST", "/api/projects/{pid}/copy",
                          ("machine", "path"), ("machine", "path", "why"), "copy_set"),
    "adopt_from_machine": ("Adopt a project from a machine", "POST", "/api/adopt",
                           ("title", "source"), ("title", "source", "intent"), "adopt_machine"),
}

_PATH = r"(?P<path>(?:~/|/|[A-Za-z]:[\\/])[\w .+,\\/-]*?)"
_NAME = r"(?:the |its )?(?P<name>[a-z0-9][a-z0-9._-]{0,40})"
WHERE = re.compile(r"\b(where does (?P<what>[\w .-]{1,60}?) live|which machine is (it|this|the code|its code) on|"
                   r"where is (the|its) official copy|where (is|does) (the|its) (code|work) (live|happen)|"
                   r"is the work on (the )?[\w.-]+ in rihmasto|miss[aä] (koodi|ty[oö]) on)\b", re.I)
READ = (re.compile(rf"\b(read|refresh|fetch)( it| the copy| its copy)?( now)? from {_NAME}( now)?\s*[?.!]*$",
                   re.I),
        re.compile(rf"\bread {_NAME} now\b", re.I))
SET = tuple(re.compile(rf"\b{lead}(?: at {_PATH})?\s*[?.!]*$", re.I) for lead in (
    rf"make {_NAME} (its |the )?official copy", rf"the work (now )?happens on {_NAME}",
    rf"move (the |its )?official copy to {_NAME}"))
BACK = (re.compile(r"\bmove (the |its )?official copy back( to this computer)?\b|"
                   r"\bthe work (now )?happens (here|on this computer)\b", re.I),)
ADOPT = (re.compile(rf"\badopt {_PATH} (from|on) {_NAME}\s*[?.!]*$", re.I),
         re.compile(rf"\badopt (the project|it) on {_NAME} at {_PATH}\s*[?.!]*$", re.I))
CHECK = (re.compile(rf"\b(check|probe) {_PATH} on {_NAME}\s*[?.!]*$", re.I),
         re.compile(rf"\bis {_PATH} on {_NAME} a git (copy|repo|repository|working copy)\b", re.I))
ATTACH = (re.compile(rf"\battach (the |a )?(repo|repository|project) on {_NAME}(?: at {_PATH})?\s*[?.!]*$", re.I),)
NOT_MACHINES = {"this", "it", "here", "the", "a", "my", "our"}


def _out(text: str, *, project: Any, control: str = "copy_card", propose: list[Any] | None = None,
         route: str | None = None) -> dict[str, Any]:
    route = route or (f"#/p/{project.pid}/overview" if project is not None else "#/projects")
    back = {"action": "open", "args": {"route": route}, "why": "Take me there",
            "project": project.pid if project is not None else None}
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": [p for p in (propose or []) if p] or [back], "dropped": [], "sources": [], "by": "rule",
            "matches": [control]}


def _here(factory: Any, question: str, project: Any) -> Any:
    from kernel.assistant_howto import named_project

    here = named_project(factory, question, project.pid if project is not None else None) or project
    return None if here is None or here.pid.startswith("_") else here


def _machine(factory: Any, word: str | None) -> dict[str, Any] | None:
    from kernel import machines

    w = str(word or "").strip().lower()
    return None if not w or w in NOT_MACHINES else machines.resolve(factory, w)


def _op(factory: Any, op: str, args: dict[str, Any], persona: str, project: Any, summary: str) -> Any:
    from kernel import assistant_ops

    return assistant_ops.proposal(factory, op, args, persona=persona, project=project, summary=summary)


# -- the next step, by rule --------------------------------------------------------------------------------------

def _origin_machine(project: Any) -> dict[str, Any] | None:
    from kernel import project_origin

    try:
        org = project_origin.origin(project)
    except (OSError, ValueError, KeyError):
        return None
    return org if org.get("kind") == "machine" else None


def _commit_ask(project: Any, st: dict[str, Any], persona: str) -> dict[str, Any] | None:
    """Rule 6: the work there is large: ask the agent on that machine to commit what is ready."""
    from kernel import machines

    wip = st.get("wip") or {}
    if not wip.get("nudge"):
        return None
    m = machines.get(project.factory, st["machine"]) or {"name": st["machine"]}
    areas = ", ".join(a["area"] for a in (wip.get("areas") or [])[:3])
    text = (f"Please commit what is ready on {wip.get('branch') or 'the current branch'} "
            f"({wip['work']['total']} files across {areas}), so Rihmasto reads it.")
    return {"action": "ask_put", "why": f"Ask the agent on {m['name']} to commit.", "persona": persona,
            "project": project.pid, "args": {"to": (m.get("agents") or ["agent"])[0], "machine": m["name"],
                                             "text": text, "why": "so Rihmasto reads the work there",
                                             "expects": "done, or what is not ready yet",
                                             "source": {"machine_copy": "commit", "machine": m["name"]}}}


def _next(factory: Any, project: Any, persona: str) -> tuple[str, list[Any], str]:
    """(the next step in words, its proposals, the control) from the real state, first rule that applies."""
    from kernel import machine_copy, machine_fetch

    title = project.meta.get("title") or project.pid
    copy = machine_copy.official(project)
    if not copy["machine"]:
        return _here_next(factory, project, persona)
    st = machine_fetch.state(project)
    read_op = _op(factory, "read_machine_copy", {}, persona, project, f"Read {title} from {copy['machine']} now")
    if st["state"] == "never":
        return f" Next step: confirm Read now: it reads {title} from {copy['machine']}.", [read_op], "copy_read"
    if st["state"] in ("unreachable", "broken"):
        draft = st.get("draft")
        ask = _ask_prop(project, draft, persona) if draft else None
        steps = " ".join(f"({i}) {s}" for i, s in enumerate(st.get("fix") or [], 1))
        return (f" Next step: Test connection to {copy['machine']}, then Read now. To fix it: {steps}"
                + (f" I drafted an ask to {draft['to']} on {copy['machine']}: confirm it to send." if draft else ""),
                [ask, read_op], "reach_test")
    nudge = _commit_ask(project, st, persona)
    if nudge:
        return (f" Next step: ask the agent on {copy['machine']} to commit what is ready: Rihmasto reads committed "
                "work only.", [nudge], "copy_card")
    return (f" Nothing to do: read {str(st.get('tried') or '')[:16].replace('T', ' ')} UTC; the next poll reads it "
            "again.", [], "copy_card")


def _here_next(factory: Any, project: Any, persona: str) -> tuple[str, list[Any], str]:
    """The next step for a copy on this computer: register the machine its origin names, or make that official."""
    from kernel import machine_copy, origin_ahead

    org = _origin_machine(project)
    if org and not org.get("registered"):
        return (f" Next step: add the machine {org['host']} (Settings, Machines), so Rihmasto can read the work "
                "there.", [], "machine_add")
    if not org or project.meta.get("source_kind") != "adopted":
        return " Nothing to do: it is read from this computer.", [], "copy_card"
    behind = origin_ahead.ahead(project)
    may = persona in machine_copy.MOVERS
    props = [_move(factory, project, persona, org["machine"], org.get("path") or "")] if may else []
    how_far = f" ({behind['line']})" if behind else ""
    return (f" Next step: its code really lives on {org['machine']}{how_far}: make {org['machine']}:"
            f"{org.get('path')} its official copy, so its work in progress is read there too."
            + _who(persona), props, "copy_set")


def _ask_prop(project: Any, d: dict[str, Any], persona: str) -> dict[str, Any]:
    return {"action": "ask_put", "why": f"Ask {d['to']} on {d.get('machine')}.", "persona": persona,
            "project": project.pid, "args": {"to": d["to"], "machine": d.get("machine"), "text": d["text"],
                                             "why": d.get("why") or "", "expects": d.get("expects") or "",
                                             "source": d.get("source")}}


def _who(persona: str) -> str:
    from kernel.machine_copy import MOVERS

    return "" if persona in MOVERS else (f" Moving it is a developer's or IT's act, not "
                                         f"{persona.replace('_', ' ')}'s: switch persona, or ask one of them.")


def _move(factory: Any, project: Any, persona: str, machine: str | None, path: str, why: str = "") -> Any:
    title = project.meta.get("title") or project.pid
    where = f"{machine}:{path}" if machine else f"this computer at {path}"
    return _op(factory, "set_official_copy", {"machine": machine or "this", "path": path,
                                              **({"why": why} if why else {})}, persona, project,
               f"Make {where} the official copy of {title}")


# -- the answers ---------------------------------------------------------------------------------------------------

def _where(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any]:
    from kernel import machine_copy, machine_fetch, wip

    here = _here(factory, question, project)
    if here is None:
        return _out("Open a project, or name it, and I'll say where its official copy is and how fresh Rihmasto's "
                    "view of it is.", project=None, route="#/projects")
    title = here.meta.get("title") or here.pid
    copy = machine_copy.official(here)
    where = (f"on {copy['machine']} at {copy['path']}, read over ssh" if copy["machine"]
             else f"on this computer at {copy['path'] or 'the folder it was brought in from'}")
    text = f"{title}'s official copy is {where} (this project's setting). {machine_fetch.said(here)}"
    if copy["machine"]:
        seen = machine_copy.last_seen(factory, copy["machine"])
        text += f" {copy['machine']} was last seen {str(seen)[:16].replace('T', ' ') + ' UTC' if seen else 'never'}."
    reading = wip.read(here)
    if reading.get("applies"):
        text += f" Work in progress: {reading.get('said')}"
    step, props, control = _next(factory, here, persona)
    return _out(text + step, project=here, control=control, propose=props)


def _read(factory: Any, question: str, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any] | None:
    from kernel import machine_copy

    here = _here(factory, question, project)
    machine = _machine(factory, m.group("name"))
    if here is None or machine is None:
        return None
    copy = machine_copy.on_machine(here)
    title = here.meta.get("title") or here.pid
    if not copy or copy["machine"] != machine["name"]:
        if not re.search(r"\bfrom\b", question, re.I):   # "read <machine> now": Development now reads it (FR-DEV3)
            return None
        return _out(f"{title}'s official copy is not on {machine['name']}: "
                    + (f"it is on {copy['machine']}." if copy else "it is on this computer.")
                    + f" To read it from {machine['name']}, make {machine['name']} its official copy first.",
                    project=here, control="copy_set")
    op = _op(factory, "read_machine_copy", {}, persona, here, f"Read {title} from {machine['name']} now")
    return _out(f"I'll read {title} from {machine['name']} now: test the connection, fetch its branches into "
                "Rihmasto's own copy and read what is not committed there. Nothing is written on that machine. "
                "Confirm it, signed with your name.", project=here, control="copy_read", propose=[op])


def _preview(here: Any, target: str) -> str:
    from kernel import machine_copy

    title = here.meta.get("title") or here.pid
    was = machine_copy.official(here)
    before = f"{was['machine']}:{was['path']}" if was["machine"] else (was["path"] or "this computer")
    return (f"Rihmasto will read {title} from {target}. It was read from {before} until now. The baseline, the "
            "contract and every record stay; main is not moved; nothing is written on either machine. It is "
            "checked read-only first, and refused if it does not answer or its history is another repository's.")


def _set(factory: Any, question: str, project: Any, persona: str, m: re.Match[str] | None) -> dict[str, Any] | None:
    from kernel import machine_copy

    here = _here(factory, question, project)
    if here is None:
        return None
    if m is None:       # back to this computer: the folder it was adopted from before, when it is known
        before = next((h for h in reversed(machine_copy.official(here)["history"]) if not h.get("machine")), None)
        path = (before or {}).get("path") or ""
        if not path:
            return _out("Name the folder on this computer that holds its working copy (the official copy moves "
                        "back to it): its Overview, Official copy, Change.", project=here, control="copy_set")
        props = [_move(factory, here, persona, None, path)] if persona in machine_copy.MOVERS else []
        return _out(_preview(here, f"this computer at {path}") + _who(persona) + " Confirm it, signed.",
                    project=here, control="copy_set", propose=props)
    machine = _machine(factory, m.group("name"))
    if machine is None:
        return None
    path = (m.group("path") or "").strip() or _origin_path(here, machine["name"])
    if not path:
        return _out(f"At which folder on {machine['name']}? Say \"make {machine['name']} the official copy at "
                    "C:/work/game\" (or ~/src/app), or use Change on its Overview.", project=here, control="copy_set")
    props = [_move(factory, here, persona, machine["name"], path)] if persona in machine_copy.MOVERS else []
    return _out(_preview(here, f"{machine['name']}:{path}") + _who(persona) + " Confirm it, signed.", project=here,
                control="copy_set", propose=props)


def _origin_path(project: Any, name: str) -> str:
    org = _origin_machine(project)
    return str(org.get("path") or "") if org and org.get("machine") == name else ""


def _probe_said(factory: Any, name: str, path: str) -> dict[str, Any]:
    from kernel import machine_source

    return machine_source.probe(factory, name, path)


PROBED = "machine_copy_probed"           # the factory's ledger, as the route records it


def _may_probe(persona: str) -> bool:
    from kernel import machine_ssh

    return machine_ssh.may_use(persona)        # C14: a registered machine used for a read, with this computer's keys


def _not_yours(persona: str, project: Any, name: str, control: str) -> dict[str, Any]:
    return _out(f"Checking a folder on {name} reads it over ssh with this computer's keys: a developer or IT does "
                f"that, not {str(persona or 'this persona').replace('_', ' ')}. Switch persona, or ask one of them; "
                "nothing was run there.", project=project, control=control)


def _probed(factory: Any, name: str, path: str, persona: str, person: str | None) -> dict[str, Any]:
    """The check run now, read-only, and on record with the person and persona who asked in chat."""
    from kernel.learn import factory_project
    from kernel.machine_copy import path_sha

    got = _probe_said(factory, name, path)
    factory_project(factory).log(PROBED, {"machine": name, "path_sha": path_sha(got.get("path") or path),
                                          "verdict": got["verdict"], "person": person or None, "persona": persona,
                                          "via": "chat"})
    return got


def _check(factory: Any, project: Any, persona: str, m: re.Match[str], person: str | None) -> dict[str, Any] | None:
    from kernel import machines

    name = str(m.group("name") or "").lower()
    if name in NOT_MACHINES:
        return None
    machine = machines.resolve(factory, name)
    if machine is None:
        return _out(f"{name} is not on your machines list: add it in Settings, Machines (reached by ssh), then I can "
                    "check the folder there, read-only.", project=project, control="machine_add",
                    route="#/settings")
    if not _may_probe(persona):
        return _not_yours(persona, project, machine["name"], "copy_check")
    got = _probed(factory, machine["name"], m.group("path"), persona, person)
    fix = "" if got["ok"] else " To fix it: " + " ".join(f"({i}) {s}" for i, s in enumerate(got.get("fix") or [], 1))
    return _out(f"Checked now, read-only: {got['said']}{fix}", project=project, control="copy_check")


def _adopt(factory: Any, project: Any, persona: str, m: re.Match[str], person: str | None) -> dict[str, Any] | None:
    machine = _machine(factory, m.group("name"))
    if machine is None:
        return None
    path = m.group("path").strip()
    if not _may_probe(persona):
        return _not_yours(persona, project, machine["name"], "adopt_machine")
    got = _probed(factory, machine["name"], path, persona, person)
    if not got["ok"]:
        return _out(f"Checked first, read-only: {got['said']} " + " ".join(got.get("fix") or [])[:300],
                    project=project, control="adopt_machine", route="#/projects")
    title = re.split(r"[\\/]", path.rstrip("/\\"))[-1] or machine["name"]
    op = _op(factory, "adopt_from_machine", {"title": title, "source": f"machine:{machine['name']}:{got['path']}",
                                             "intent": "maintain"}, persona, None,
             f"Adopt {title} from {machine['name']}")
    return _out(f"Checked now, read-only: {got['said']} Adopting it fetches its last commit over the same ssh into "
                f"Rihmasto's own copy, records {machine['name']} as where its official copy is, and runs its tests "
                "for a baseline here; what is not committed there is counted and left out. Confirm it, signed.",
                project=project, control="adopt_machine", propose=[op], route="#/projects")


def _attach(factory: Any, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any] | None:
    machine = _machine(factory, m.group("name"))
    if machine is None:
        return None
    path = (m.group("path") or "").strip()
    props = []
    if path:
        title = re.split(r"[\\/]", path.rstrip("/\\"))[-1] or machine["name"]
        props.append(_op(factory, "adopt_from_machine", {"title": title,
                                                        "source": f"machine:{machine['name']}:{path}",
                                                        "intent": "maintain"}, persona, None,
                         f"Adopt {title} from {machine['name']}"))
    return _out(f"Attaching a repository that lives on {machine['name']} comes later: an attached repository is "
                "read as your own working tree here. Adopt it from the machine instead (New project, An existing "
                "project, Another machine): its commits, checks and watch are read there.", project=project,
                control="adopt_machine", propose=props, route="#/projects")


def answer(factory: Any, question: str, project: Any, persona: str, person: str | None = None
           ) -> dict[str, Any] | None:
    """The answer when the question is about where a project's official copy lives, reading it, moving it, adopting
    or checking a folder on a machine; None otherwise. ``person``: who asks, on record with a check."""
    q = " ".join(str(question or "").split())
    for pattern, handle in ((CHECK, lambda m: _check(factory, project, persona, m, person)),
                            (ADOPT, lambda m: _adopt(factory, project, persona, m, person)),
                            (ATTACH, lambda m: _attach(factory, project, persona, m)),
                            (SET, lambda m: _set(factory, q, project, persona, m)),
                            (BACK, lambda m: _set(factory, q, project, persona, None)),
                            (READ, lambda m: _read(factory, q, project, persona, m))):
        found = next((f for f in (x.search(q) for x in pattern) if f), None)
        got = handle(found) if found else None
        if got:
            return got
    if WHERE.search(q):
        return _where(factory, q, project, persona)
    return None


def doctor(project: Any, copy: dict[str, Any]) -> dict[str, Any]:
    """Test connection for a project whose official copy is on a machine (kernel/reach.py ``test_project``): the
    folder checked there, read-only, in the doctor's shape."""
    from kernel import reach

    got = _probe_said(project.factory, copy["machine"], copy["path"])
    title = project.meta.get("title") or project.pid
    out = {"kind": "project", "target": project.pid, "verdict": got["verdict"], "ok": got["ok"],
           "os": got.get("os") or "unknown", "fix": got.get("fix") or [], "tested_from": reach.this_machine(),
           "said": f"{title}: its official copy on {copy['machine']}: {got['said']}", "machine": copy["machine"]}
    if got.get("draft"):
        out["draft"] = got["draft"]
    return out


__all__ = ["OPS", "answer", "doctor"]
