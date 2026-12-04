"""Ask Rihma about development as it happens on every machine (FR-DEV3), by rule and without a model.

It takes only a question that names a registered machine, asks across machines or everyone now, or names a relay
token or the intake; "who is working on this?" (or "on it", "here") is the project's agent swarm's
(kernel/swarm_chat.py, FR-SWM1); "what am I in the middle of?" with no machine stays work in progress's
(kernel/wip_chat.py), "is the laptop reachable?" stays the machines' (kernel/asks_chat.py). Answers read the same
views as the page (kernel/devlive_across.py, kernel/devlive_view.py, kernel/devlive.py) with Take me there;
"read <machine> now" runs the read (a read: no proposal, at most 25 seconds, a pull younger than a minute answered
from what was read). Writes are proposals the person confirms, each signed with the persona the route needs: turning
reading on, a relay token, revoking one, a folder on a machine made a project's, forgetting a machine's reading, and a
reading pasted after "import this reading for <machine>:" (the probe's printed lines). A waiting agent there,
or a large work in progress there, is offered an ask to that agent (``ask_put``).
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "dev_reading_set": ("Turn on reading development on a machine", "POST", "/api/devlive/reading", ("machine",),
                        ("machine", "on"), "devlive_reading"),
    "dev_token_issue": ("Issue a relay token for a machine", "POST", "/api/devlive/tokens", ("machine",),
                        ("machine", "projects", "days"), "devlive_token_new"),
    "dev_token_revoke": ("Revoke a relay token", "POST", "/api/devlive/tokens/revoke", ("id",), ("id", "why"),
                         "devlive_token_revoke"),
    "dev_folder_map": ("Make a folder on a machine this project's", "POST", "/api/projects/{pid}/devlive/folder",
                       ("machine", "path"), ("machine", "path"), "devlive_folder"),
    "dev_reading_forget": ("Forget a machine's development reading", "POST", "/api/devlive/forget", ("machine",),
                           ("machine",), "devlive_forget"),
    "dev_reading_import": ("Import a reading of a machine's development", "POST", "/api/devlive/import",
                           ("machine", "lines"), ("machine", "lines"), "devlive_import"),
}
# "import this reading for build-server: {...}": the probe's printed dev-event/1 lines, pasted after the colon.
IMPORT = re.compile(r"\bimport\b[^:{\n]{0,60}\breading\b[^:{\n]{0,60}:\s*(?P<lines>\{.*)", re.I | re.S)
WHO_NOW = re.compile(r"\bwho\s+is\s+working\b(?!\s+(?:on\s+(?:this|it)\b|here\b))|"   # this project's: the swarm's
                     r"\bwhat\s+is\s+everyone\s+(?:working|doing)\b|"
                     r"\bworking\s+(?:on\s+what\s+)?(?:right\s+)?now\b|\bacross\s+(?:my|all|our|the)\s+machines\b|"
                     r"\bon\s+every\s+machine\b|\bdevelopment\s+now\b", re.I)
TURN_ON = re.compile(r"\b(?:turn|switch)\s+on\s+reading\b|\bstart\s+reading\b", re.I)
RELAY = re.compile(r"\bset\s*up\s+(?:the\s+)?relay\b", re.I)
REVOKE = re.compile(r"\brevoke\b[^?.!]{0,30}\b(?P<id>DR-[0-9a-f]{6})\b", re.I)
FORGET = re.compile(r"\bforget\b[^?.!]{0,40}\breading\b", re.I)
WHY_NOT = re.compile(r"\bwhy\s+(?:can'?t|cannot|can\s+not|don'?t|do\s+not)\s+you\s+see\b|\bwhy\s+is\b[^?.!]{0,40}"
                     r"\bnot\s+read\b", re.I)
READ_NOW = re.compile(r"\bread\s+(?P<m>[\w.-]+)\s+now\b|\brefresh\s+(?P<r>[\w.-]+)\b", re.I)
TESTS_ON = re.compile(r"\btests?\b[^?.!]{0,30}\b(?:pass|passed|fail|failing|failed|green|red)\b|\b(?:pass|fail)\w*\s+"
                      r"(?:the\s+)?tests?\b", re.I)
WIP_ON = re.compile(r"\buncommitted\b|\bin\s+the\s+middle\s+of\b|\bwork\s+in\s+progress\b|\bnot\s+committed\b",
                    re.I)
ON_MACHINE = re.compile(r"\bwhat\s+is\s+(?:happening|going\s+on)\b|\bwhat\s+is\s+[\w-]+\s+doing\b|\bwho\s+works\b",
                        re.I)
INTAKE = re.compile(r"\bhow\b[^?.!]{0,40}\breport\b[^?.!]{0,40}\b(?:from|to)\b|\bany\s+tool\s+report\b|"
                    r"\bopentelemetry\b|\botel\b", re.I)
MAP = re.compile(r"(?P<path>(?:/|~/|[A-Za-z]:[\\/])[^\s?!,]+)\s+on\s+(?P<m>[\w.-]+)\s+is\s+"
                 r"(?:project\s+)?(?P<p>[\w-]+)", re.I)
NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,40}")


def _machine(factory: Any, question: str) -> dict[str, Any] | None:
    from kernel import machines

    rows = machines.listed(factory)
    for word in NAME.findall(question.lower()):
        found = machines.resolve(factory, word.strip(".-"), rows=rows)
        if found:
            return found
    return None


def _route(project: Any) -> str:
    return f"#/p/{project.pid}/devlive" if project is not None and not project.pid.startswith("_") else "#/devlive"


def _out(answer: str, project: Any, control: str = "devlive_window", propose: list | None = None) -> dict[str, Any]:
    route = _route(project)
    open_it = {"action": "open", "args": {"route": route}, "why": "See Development now",
               "project": project.pid if project is not None else None}
    return {"answer": answer, "navigate": {"route": route, "control": control}, "propose": [*(propose or []), open_it],
            "dropped": [], "sources": [], "by": "rule", "matches": [control]}


def _act(factory: Any, op: str, args: dict[str, Any], persona: str, project: Any, summary: str) -> list:
    from kernel import assistant_ops, machines

    may = ("developer", "it") if op == "dev_folder_map" else tuple(machines.editors(factory))
    found = None
    if persona in may:       # never offered to a persona its route refuses
        found = assistant_ops.proposal(factory, op, args, persona=persona, project=project, summary=summary)
    if found:
        return [found | {"why": summary}]
    who = " or ".join(m.replace("_", " ") for m in may)
    return [{"action": "say", "why": f"{summary}: that is for {who}; switch persona, or I can draft the ask to them"}]


def _row_line(r: dict[str, Any]) -> str:
    where = ", ".join(x for x in (r.get("title") or r.get("folder"), r.get("branch")) if x)
    now = f": {r['now']}" if r.get("now") else ""
    return f"{r.get('harness_label') or r['harness']} on {r['machine']}{', ' + where if where else ''}{now}"


WAITING_ASK = "You are waiting on a person: what do you need?"


def _ask_put(pid: str, machine: str, to: str, text: str, persona: str) -> dict[str, Any]:
    """An ask to the agent on another machine, drafted as the page's "Ask the agent there" (kernel/asks_chat.py's
    ``ask_put`` card: the person confirms it, signed, into the project's agent channel)."""
    return {"action": "ask_put", "why": f"Ask {to} on {machine}.", "persona": persona, "project": pid,
            "args": {"to": to, "machine": machine, "text": text, "why": "", "expects": "", "source": None}}


def _who_now(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import devlive_across

    got = devlive_across.across(factory, persona=persona)
    lines = [_row_line(r) for r in got["rows"][:5]]
    asks = [_ask_put(r["project"], r["machine"], r["harness"], WAITING_ASK, persona) for r in got["rows"]
            if r.get("waiting") and not r.get("here") and r.get("project")][:3]
    return _out(got["said"] + (" " + "; ".join(lines) + "." if lines else ""), project, propose=asks)


def _asks_on(factory: Any, name: str, got: dict[str, Any], persona: str) -> list[dict[str, Any]]:
    """Asks to offer on another machine: to an agent waiting on a person, and to commit a large or old work in
    progress (``nudge``: kernel/wip.py's LARGE and OLD_DAYS). Each belongs to the project its folder is."""
    import time

    from kernel import devlive
    from kernel import devlive_attr as attr

    if name == devlive.this_name(factory):
        return []
    out = [_ask_put(s["pid"], name, s["harness"], WAITING_ASK, persona)
           for s in devlive.attributed(factory, name, here=False, now=time.time())
           if s.get("waiting") and s.get("active") and s.get("pid")]
    rows, known = attr.index(factory, name, here=False), attr.origins(factory)
    for g in (g for g in got["git"] if g.get("nudge")):
        pid = attr.attribute(factory, {"cwd": g.get("path"), "machine": name}, rows=rows, known=known,
                             remote=g.get("remote")).get("pid")
        if pid:
            on = f" on {g['branch']}" if g.get("branch") else ""
            out.append(_ask_put(pid, name, "coding-agent", f"Commit what is ready{on} and say what is left.", persona))
    return out[:3]


def _tests_on(m: dict[str, Any], state: dict[str, Any], got: dict[str, Any], project: Any) -> dict[str, Any]:
    tests = [dict(t, folder=s.get("cwd")) for s in got["sessions"] for t in s.get("tests") or []]
    tests.sort(key=lambda t: str(t.get("at") or ""), reverse=True)
    if not tests:
        return _out(f"No test run on {m['name']} was read ({state['word']}): not measured.", project)
    t = tests[0]
    counts = f" ({t.get('passed', '?')} passed, {t.get('failed', '?')} failed)" if "passed" in t else ""
    return _out(f"The last tests on {m['name']} {t['outcome']}{counts}: {t.get('command') or 'a test run'} in "
                f"{t.get('folder')}, {t.get('at')}.", project)


def _wip_on(m: dict[str, Any], got: dict[str, Any], project: Any, asks: list[dict[str, Any]]) -> dict[str, Any]:
    if not got["git"]:
        return _out(f"Work in progress on {m['name']} is not measured: no working copy there was read.", project)
    said = " ".join(f"{g['path']}: {g['said']}" for g in got["git"][:3])
    return _out(f"On {m['name']}: {said}", project, "devlive_window", asks)


def _on_machine(factory: Any, project: Any, m: dict[str, Any], question: str, persona: str) -> dict[str, Any]:
    from kernel import devlive

    state = devlive.machine_state(factory, m["name"])
    if state["level"] in ("off", "unreachable"):
        return _why_not(factory, project, m, persona)
    got = devlive.folded(factory, m["name"])
    if TESTS_ON.search(question):
        return _tests_on(m, state, got, project)
    if WIP_ON.search(question):
        return _wip_on(m, got, project, _asks_on(factory, m["name"], got, persona))
    lines = [_row_line({**s, "machine": m["name"], "now": s.get("last_prompt")}) for s in got["sessions"][:5]]
    active = sum(1 for s in got["sessions"] if s["active"])
    asks = _asks_on(factory, m["name"], got, persona)
    return _out(f"{m['name']}: {state['word']}. {active} active session{'s' if active != 1 else ''}"
                + (": " + "; ".join(lines) if lines else "") + f". Working copies read there: {len(got['git'])}."
                + (" I drafted an ask to the agent there: confirm it to send." if asks else ""), project,
                propose=asks)


def _why_not(factory: Any, project: Any, m: dict[str, Any], persona: str) -> dict[str, Any]:
    from kernel import devlive

    state = devlive.machine_state(factory, m["name"])
    said = state["said"]
    if state.get("fix"):
        said += " Fix: " + " ".join(f"{i}. {s}" for i, s in enumerate(state["fix"], 1))
    props: list[Any] = []
    if state["level"] in ("off", "stale", "unreachable") and m.get("reach") == "ssh" and \
            not state["reading"].get("on"):
        props = _act(factory, "dev_reading_set", {"machine": m["name"], "on": True}, persona, None,
                     f"Turn on reading development on {m['name']}")
    elif state["level"] in ("off", "stale") and m.get("reach") != "ssh":
        props = _act(factory, "dev_token_issue", {"machine": m["name"], "projects": _scope(project), "days": 30},
                     persona, None, f"Set up the relay on {m['name']}")
    return _out(said, project, "devlive_reading", props)


def _scope(project: Any) -> list[str]:
    return [project.pid] if project is not None and not project.pid.startswith("_") else ["*"]


def _read_now(factory: Any, project: Any, m: dict[str, Any], persona: str) -> dict[str, Any]:
    from kernel import devlive_reading, devlive_remote

    if m.get("reach") != "ssh" or not devlive_reading.reading_of(factory, m["name"]).get("on"):
        return _why_not(factory, project, m, persona)
    got = devlive_remote.pull(factory, m["name"], force=True, cached=True)
    said = got["said"] if "said" in got else devlive_remote.said(m["name"], got)
    if got.get("verdict") != "ok":
        said += " Fix: " + " ".join(f"{i}. {s}" for i, s in enumerate(got.get("fix") or [], 1))
    return _out(said, project, "devlive_pull")


def _intake(project: Any) -> dict[str, Any]:
    return _out("Any tool reports to Rihmasto in four ways: the relay (python devprobe.py --post <front>/i/v1/events "
                "--token-env RIHMA_RELAY_TOKEN), an agent's own OpenTelemetry logs exporter pointed at "
                "<front>/i/v1/logs with the relay token, a curl of dev-event/1 JSON lines, or rihma_dev_report through "
                "Rihma's MCP server. Report from any tool on Development now has each to copy.", project,
                "devlive_intake_help")


def _writes(factory: Any, question: str, project: Any, persona: str, m: dict[str, Any] | None) -> dict[str, Any] | None:
    revoke = REVOKE.search(question)
    if revoke:
        tid = __import__("kernel.devlive_tokens", fromlist=["stored_id"]).stored_id(revoke.group("id"))
        return _out(f"Revoke relay token {tid}?", project, "devlive_token_revoke",
                    _act(factory, "dev_token_revoke", {"id": tid}, persona, None, f"Revoke relay token {tid}"))
    mapped = MAP.search(question)
    if mapped and m is not None:
        pid = _project_id(factory, mapped.group("p"))
        if pid:
            target = factory.project(pid)
            return _out(f"Make {mapped.group('path')} on {m['name']} {pid}'s?", target, "devlive_folder",
                        _act(factory, "dev_folder_map", {"machine": m["name"], "path": mapped.group("path"),
                                                         "project": pid}, persona, target,
                             f"{mapped.group('path')} on {m['name']} becomes {pid}'s"))
    if m is None:
        return None
    pasted = IMPORT.search(question)
    if pasted:
        n = sum(1 for line in pasted.group("lines").splitlines() if line.strip())
        return _out(f"Import {n} line(s) of reading for {m['name']}? Each is checked and redacted again.", project,
                    "devlive_import",
                    _act(factory, "dev_reading_import", {"machine": m["name"], "lines": pasted.group("lines").strip()},
                         persona, None, f"Import a reading for {m['name']}"))
    if TURN_ON.search(question):
        return _out(f"Turn on reading development on {m['name']}?", project, "devlive_reading",
                    _act(factory, "dev_reading_set", {"machine": m["name"], "on": True}, persona, None,
                         f"Turn on reading development on {m['name']}"))
    if RELAY.search(question):
        return _out(f"Issue a relay token for {m['name']}? It is shown once.", project, "devlive_token_new",
                    _act(factory, "dev_token_issue", {"machine": m["name"], "projects": _scope(project), "days": 30},
                         persona, None, f"Set up the relay on {m['name']}"))
    if FORGET.search(question):
        return _out(f"Forget the development read on {m['name']}?", project, "devlive_forget",
                    _act(factory, "dev_reading_forget", {"machine": m["name"]}, persona, None,
                         f"Forget {m['name']}'s reading"))
    return None


def _project_id(factory: Any, word: str) -> str | None:
    w = word.lower()
    for p in factory.projects():
        if w in (p.pid, p.pid.split("-")[0], str(p.meta.get("title") or "").lower()):
            return p.pid
    return None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Development on every machine, by rule; None when the words ask something else."""
    q = question or ""
    m = _machine(factory, q)
    wrote = _writes(factory, q, project, persona, m)
    if wrote:
        return wrote
    if m is not None and READ_NOW.search(q):
        return _read_now(factory, project, m, persona)
    if m is not None and WHY_NOT.search(q):
        return _why_not(factory, project, m, persona)
    if m is not None and (ON_MACHINE.search(q) or TESTS_ON.search(q) or (WIP_ON.search(q) and " on " in q.lower())):
        return _on_machine(factory, project, m, q, persona)
    if INTAKE.search(q):
        return _intake(project)
    if WHO_NOW.search(q):
        return _who_now(factory, project, persona)
    return None


__all__ = ["OPS", "answer"]
