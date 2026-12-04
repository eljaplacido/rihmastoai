"""Ask Rihma acts on the swarm's lanes (FR-SWM2): pause, unpause, resume headless, re-run, set up, connect all, across.

By rule, from the real state (kernel/agent_sessions.py, kernel/swarm_reach.py, kernel/agent_hold.py, the swarm's
fixes), each write a proposal a person confirms, signed:

- **pause**: "pause the claude code session", "hold session 1a2b3c4d": ``hold_session`` when it can be paused (a
  connected Claude Code session); otherwise why not and the interim nudge "Stop after this step and wait for me";
- **unpause**: "resume the claude code session", "unpause 1a2b3c4d": ``resume_session`` when it is paused; an ended
  session that is not paused is offered resuming headless;
- **resume headless**: "resume session 1a2b3c4d headless: run the tests again": ``resume_headless`` with the text,
  when the tool and its folder are here (kernel/session_resume.py), else why not;
- **re-run**: "re-run AU-3", "re-run the checks lane", "re-run check ci:build": ``rerun_lane`` with the newest record of
  that lane; a coding session or a Rihma role is never re-run (why not, and what to do);
- **set up**: "set up codex so it hears me", "how do I make cursor hear a nudge": the steps from where it stands, with
  ``apply_fixes`` for its Connect fix, ``register_machine`` for a machine not listed, and the copy text;
- **connect a tool**: "connect codex", "connect opencode", "connect antigravity": ``ide_connect`` with that tool;
- **connect all**: "connect all my agents": one ``apply_fixes`` with every swarm fix across projects (archived ones
  left out), its counts per project and tool;
- **across**: "show my agents across projects": per project, what is connected, active, stuck, today's cost, and where.

Asked first (an early answerer of kernel/assistant_chain.py), so the swarm's own answers stay for the rest.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.swarm_chat_more import _here  # the project's Swarm, as the swarm's other answers name it

OPS = {
    "hold_session": ("Pause a coding agent session at its next tool call", "POST", "/api/projects/{pid}/swarm/pause",
                     ("lane",), ("lane", "reason"), "swarm_pause"),
    "resume_session": ("Let a paused session carry on", "POST", "/api/projects/{pid}/swarm/unpause", ("lane",),
                       ("lane",), "swarm_unpause"),
    "resume_headless": ("Resume an ended session headless", "POST", "/api/projects/{pid}/swarm/resume",
                        ("lane", "text"), ("lane", "text"), "swarm_resume_headless"),
    "rerun_lane": ("Re-run a pipeline lane's run", "POST", "/api/projects/{pid}/swarm/rerun", ("lane",),
                   ("lane", "mark"), "swarm_rerun"),
}
_TOOL = r"(?:claude(?:[ -]?code)?|cursor|codex|open ?code|antigravity(?: cli)?|agy)"
_SID = r"(?:ses_[0-9a-zA-Z]{4,}|[0-9a-f]{8})"
_LANE = (r"(?=(?:the |my |this )?(?:" + _TOOL + r"|session|lane|" + _SID + r")\b)"
         r"(?:the |my |this )?(?:(?:" + _TOOL + r")(?: (?:session|lane|agent))?|(?:session|lane))?"
         r"(?:[: ]?(?P<sid>" + _SID + r"))?")
_POLITE = r"(?:(?:please|can you|could you)\s+)?"
PAUSE = re.compile(r"^" + _POLITE + r"(?:pause|hold|stop) " + _LANE + r"\s*$", re.I)
UNPAUSE = re.compile(r"^" + _POLITE + r"(?:resume|unpause|un-?hold|let) " + _LANE
                     + r"(?: carry on| continue)?\s*$", re.I)
HEADLESS = re.compile(r"^" + _POLITE + r"resume " + _LANE
                      + r"(?: headless(?:ly)?\s*[:,-]?|\s+(?:and\s+)?(?:tell|ask) it to|\s*:\s*)\s*(?P<text>.*)$", re.I)
_RERUN_WHAT = (r"(?:the )?(?:automation (?P<au>AU-\d+)|(?P<au2>AU-\d+)|check (?P<key>[\w:./-]+)"
               r"|(?:last )?(?P<lane>ci|checks?|release|rihma|session|" + _TOOL + r")(?: lane| session| run)?"
               r"|last (?:run|check))")
_RERUN_PRE = r"^(?:" + _POLITE + r"|why (?:can(?:'t|not)|won'?t) i )"
RERUN = re.compile(_RERUN_PRE + r"re-?run " + _RERUN_WHAT + r"\s*$", re.I)
RUN_AGAIN = re.compile(_RERUN_PRE + r"run " + _RERUN_WHAT + r" again\s*$", re.I)
SETUP = re.compile(r"\b(?:set ?up|connect) (?P<tool>" + _TOOL + r") so (?:it|they) hears?\b|\bhow (?:do|can) i make "
                   r"(?P<tool2>" + _TOOL + r") hear\b|\bwhy (?:can'?t|cannot|doesn'?t) (?P<tool3>" + _TOOL
                   + r") hear\b|^set ?up (?P<tool4>" + _TOOL + r")\s*$", re.I)
CONNECT_TOOL = re.compile(r"^(?:please )?connect (?P<tool>codex|open ?code|antigravity(?: cli)?|agy)"
                          r"(?: to rihm\w+)?\s*$", re.I)
ACROSS = re.compile(r"\b(?:my |our |the )?(?:coding )?agents\b[^?.!]{0,40}\b(?:across|on|in) (?:all |every |my )*"
                    r"projects?\b|\bwhich projects have (?:coding )?agents\b|"
                    r"\bwhere (?:are )?(?:my |our |the )?(?:coding )?agents (?:stuck|running|working)\b", re.I)
HARNESS = {"claude": "claude-code", "cursor": "cursor", "codex": "codex", "open": "opencode", "antigravity": "agy",
           "agy": "agy"}
INTERIM = "Stop after this step and wait for me."
BARE = re.compile(r"^" + _POLITE + r"\w+(?: (?:the|my|this|our))?(?: (?:coding )?agents?)?(?: carry on| continue)?$",
                  re.I)


def _out(text: str, route: str, propose: list | None = None, control: str | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": [p for p in propose or [] if p],
            "dropped": [], "sources": ["the agent swarm"], "by": "rule", "matches": ["swarm"]}


def harness_of(words: str) -> str | None:
    low = (words or "").lower()
    return next((v for k, v in HARNESS.items() if re.search(rf"\b{k}", low)), None)


def _row(project: Any, q: str, sid: str | None) -> dict[str, Any] | None:
    from kernel import agent_sessions

    rows = agent_sessions.sessions(project)["sessions"]
    tool = harness_of(q)
    mine = [r for r in rows if (sid and str(r["id"]).lower().startswith(sid.lower()))
            or (not sid and (tool is None or r["harness"] == tool))]
    return sorted(mine, key=lambda r: not r.get("active"))[0] if mine else None


def _label(row: dict[str, Any]) -> str:
    return f"{row.get('harness_label') or row['harness']} {str(row['id'])[:8]}"


def _op(factory: Any, op: str, args: dict[str, Any], persona: str, project: Any, summary: str) -> dict | None:
    from kernel import assistant_ops

    return assistant_ops.proposal(factory, op, args, persona=persona, project=project, summary=summary)


def pause(factory: Any, project: Any, persona: str, q: str, sid: str | None) -> dict[str, Any]:
    from kernel import swarm, swarm_disconnect

    row = _row(project, q, sid)
    if row is None:
        return _out("No coding agent session is seen on this project to pause. The Swarm lists the sessions it sees.",
                    _here(project))
    can = swarm_disconnect._pause(project, row)
    if can["can"]:
        p = _op(factory, "hold_session", {"project": project.pid, "lane": row["lane"]}, persona, project,
                f"Pause {_label(row)}")
        return _out(f"Pausing {_label(row)}: {can['said']}, and stays stopped until you resume it. Confirm below, "
                    "signed.", _here(project), [p], "swarm_pause")
    reach = swarm.reach_for(project, row["harness"], str(row["id"])[:8])
    p = _op(factory, "nudge_agent", {"project": project.pid, "to": row["harness"], "session": str(row["id"])[:8],
                                     "text": INTERIM, "kind": "instruct"}, persona, project,
            f"Ask {_label(row)} to stop and wait")
    return _out(f"{_label(row)} cannot be paused from Rihmasto: {can['said']}. Meanwhile I can nudge it: \"{INTERIM}\" "
                f"({reach['word']}). Confirm below, signed.", _here(project), [p], "swarm_nudge")


def unpause(factory: Any, project: Any, persona: str, q: str, sid: str | None) -> dict[str, Any]:
    from kernel import agent_hold, session_resume

    row = _row(project, q, sid)
    if row is None:
        return _out("No coding agent session is seen on this project to resume.", _here(project))
    if agent_hold.held(project.path("."), str(row["id"])):
        p = _op(factory, "resume_session", {"project": project.pid, "lane": row["lane"]}, persona, project,
                f"Resume {_label(row)}")
        return _out(f"{_label(row)} is paused. Resuming lets it carry on" + (" (it is told so at its next prompt)."
                    if row.get("active") else "; it has ended, so resume it headless after.") + " Confirm below, "
                    "signed.", _here(project), [p], "swarm_unpause")
    got = session_resume.offer(row)
    if got["can"]:
        return _out(f"{_label(row)} is not paused, and has ended. To carry it on without its window, say what it "
                    f"should do: \"resume {row['lane']} headless: <what to do>\" (runs {got['command']}).",
                    _here(project), [], "swarm_resume_headless")
    return _out(f"{_label(row)} is not paused" + (f", and cannot be resumed headless here: {got['why_not']}."
                                                  if not row.get("active") else ": it is running."), _here(project))


def headless(factory: Any, project: Any, persona: str, q: str, sid: str | None, text: str) -> dict[str, Any]:
    from kernel import session_resume

    row = _row(project, q, sid)
    if row is None:
        return _out("No coding agent session is seen on this project to resume.", _here(project))
    got = session_resume.offer(row)
    if not got["can"]:
        return _out(f"{_label(row)} cannot be resumed headless here: {got['why_not']}.", _here(project))
    if not text.strip():
        return _out(f"Say what {_label(row)} should do next: \"resume {row['lane']} headless: <what to do>\".",
                    _here(project), [], "swarm_resume_headless")
    p = _op(factory, "resume_headless", {"project": project.pid, "lane": row["lane"], "text": text.strip()[:2000]},
            persona, project, f"Resume {_label(row)} headless")
    return _out(f"Resuming {_label(row)} headless in {got['folder']}: {got['command']} (your words in place of the "
                "last). It runs as a console job you can follow on Console. Confirm below, signed.", _here(project),
                [p], "swarm_resume_headless")


def _lane_named(project: Any, m: re.Match[str]) -> str:
    """The swarm lane the words name: an automation, a check's lane, a release, Rihma, a coding tool, else the newest
    pipeline lane with a record."""
    from kernel import swarm_rerun

    au, key, lane = m.group("au") or m.group("au2"), m.group("key"), (m.group("lane") or "").lower()
    if au:
        return f"au:{au.upper()}"
    if key:
        return "ci" if key.split(":")[0] == "ci" else "checks"
    if lane in ("ci", "release"):
        return lane
    if lane.startswith("check"):
        return "checks"
    if lane:
        return "rihma:any" if lane == "rihma" else f"{harness_of(lane) or 'claude-code'}:any"
    return next((k for k in ("checks", "ci") if swarm_rerun.newest(project, k)), "checks")


def rerun(factory: Any, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any]:
    from kernel import swarm_rerun

    key, lane_key = m.group("key"), _lane_named(project, m)
    t = swarm_rerun.target(project, lane_key, swarm_rerun.newest(project, lane_key, key) if key else None)
    if t.get("why_not"):
        return _out(f"Not re-run: {t['why_not']}.", _here(project))
    p = _op(factory, "rerun_lane", {"project": project.pid, "lane": t["lane"], "mark": t["of"]}, persona, project,
            t["label"])
    return _out(f"{t['label']} (its last record {t['of']}, {t.get('outcome') or 'no outcome'}). Confirm below, signed.",
                _here(project), [p], "swarm_rerun")


def setup(factory: Any, project: Any, persona: str, tool_words: str) -> dict[str, Any]:
    from kernel import swarm_setup

    to = harness_of(tool_words) or "claude-code"
    got = swarm_setup.offer(project, to)
    props = []
    for a in got["actions"]:
        if a["kind"] == "connect" and a.get("fix"):
            props.append(_op(factory, "apply_fixes", {"fixes": [a["fix"]], "projects": [project.pid]}, persona,
                             project, a["label"]))
        elif a["kind"] == "connect":         # no fix offered now (not installed yet): the connect itself
            props.append(_op(factory, "ide_connect", {"project": project.pid, "tool": a["tool"]}, persona, project,
                             a["label"]))
        elif a["kind"] == "register_machine":
            props.append(_op(factory, a["op"], a["args"], persona, project, a["label"]))
    steps = "\n".join(f"{i}. {s['said']}" for i, s in enumerate(got["steps"], 1))
    return _out(got["said"] + (f"\n{steps}" if steps else "") + ("\nConfirm below, signed." if any(props) else ""),
                _here(project), props, "swarm_setup")


def connect_tool(factory: Any, project: Any, persona: str, tool_words: str) -> dict[str, Any]:
    from kernel import ide_connect_tools

    tool = {"codex": "codex", "agy": "agy", "antigravity": "agy"}.get(tool_words.split()[0].lower(), "opencode")
    p = _op(factory, "ide_connect", {"project": project.pid, "tool": tool}, persona, project,
            f"Set up {ide_connect_tools.WORDS[tool]}")
    return _out(f"Setting up {ide_connect_tools.WORDS[tool]} puts Rihmasto's server in {ide_connect_tools.shown(tool)}"
                " (your own file, for every project: platform-wide), so it reads the agent channel and hears a nudge "
                f"when it does. {ide_connect_tools.next_step(tool)} Confirm below, signed.", _here(project), [p],
                "ide_connect")


def connect_all(factory: Any, persona: str, project: Any = None) -> dict[str, Any]:
    from kernel import swarm_batch

    plan = swarm_batch.all_fixes(factory)
    p = swarm_batch.proposal(factory, persona, None, plan)
    if p is None:
        return _out(plan["said"] + ".", "#/agents")
    per: dict[str, list[str]] = {}
    for r in plan["rows"]:
        per.setdefault(r["title"], []).append(r["tool"])
    lines = "\n".join(f"- {t}: {', '.join(sorted(set(tools)))}" for t, tools in per.items())
    return _out(f"{plan['said']}, in one signed batch (archived projects are left out):\n{lines}\nEach writes Rihma's "
                "hooks or server where that tool reads them; nothing else is touched. Confirm below, signed once.",
                "#/agents", [p], "swarm_connect_all")


def across(factory: Any) -> dict[str, Any]:
    from kernel import scorecard_swarm_more
    from kernel.project_archive import is_archived

    lines = []
    for p in factory.projects():
        if p.pid.startswith("_") or is_archived(p):
            continue
        try:
            c = scorecard_swarm_more.cells(p)
        except (OSError, ValueError, KeyError):
            continue
        bits = [f"{k} {c[k].label}" for k in ("active", "stuck", "cost", "machine") if k in c and c[k].label]
        lines.append(f"- {p.meta.get('title') or p.pid}: " + ("; ".join(bits) or "no agent seen"))
    if not lines:
        return _out("No project yet: adopt one, and its coding agents show here.", "#/agents")
    return _out("Your agents across projects (the Swarm's matrix on Agents):\n" + "\n".join(lines[:20]), "#/agents",
                [], "swarm_matrix")


def _archived(project: Any) -> bool:
    from kernel.project_archive import is_archived

    return project is not None and is_archived(project)


def _lane_q(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    m = HEADLESS.match(q)
    if m:
        return headless(factory, project, persona, q, m.group("sid"), m.group("text") or "")
    if BARE.match(q):          # "pause the agent", "resume": the project's own Pause and Resume
        return None
    m = PAUSE.match(q)
    if m:
        return pause(factory, project, persona, q, m.group("sid"))
    m = UNPAUSE.match(q)
    if m:
        return unpause(factory, project, persona, q, m.group("sid"))
    m = RERUN.match(q) or RUN_AGAIN.match(q)
    if m:
        return rerun(factory, project, persona, m)
    return None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The swarm's controls by rule; None when the question is not one of them."""
    from kernel import swarm_chat_more

    q = " ".join(str(question or "").split()).rstrip("?.!")
    if swarm_chat_more.CONNECT_ALL.search(q):
        return connect_all(factory, persona, project)
    if ACROSS.search(q):
        return across(factory)
    if project is None:
        return None
    m = SETUP.search(q)
    if m:
        return setup(factory, project, persona, next(g for g in m.groups() if g))
    writes = CONNECT_TOOL.match(q) or _probe(q)
    if writes and _archived(project):
        return _out("This project is archived: restore it first, then its agents can be acted on.", _here(project))
    m = CONNECT_TOOL.match(q)
    if m:
        return connect_tool(factory, project, persona, m.group("tool"))
    return _lane_q(factory, q, project, persona)


def either(factory: Any, question: str, project: Any, persona: str, person: str | None = None
           ) -> dict[str, Any] | None:
    """The swarm's controls, else the held decisions, the path guard and the DEO (kernel/governance_holds_chat.py):
    the one early answerer kernel/assistant_chain.py asks for both."""
    from kernel import governance_holds_chat

    return answer(factory, question, project, persona) or governance_holds_chat.answer(factory, question, project,
                                                                                         persona, person)


def _probe(q: str) -> bool:
    return any(rx.match(q) for rx in (HEADLESS, PAUSE, UNPAUSE, RERUN, RUN_AGAIN))


__all__ = ["OPS", "answer", "connect_all", "either", "harness_of", "headless", "pause", "rerun", "setup", "unpause"]
