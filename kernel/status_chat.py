"""Ask Rihma, by rule, for a project's status, its board, its hand-offs and the model presets (FR-STA1).

The status area's natural questions, answered from the records, never from a model's guess:

- "scan softwarefactory", "scan this project" proposes ``scan_project`` (the open project, or the one the question
  names); a person confirms it and the scan runs, signed;
- "what's the status of X", "where does this project stand", "is X up to date?" answers from the latest scan:
  what was read, the work by column, the deploy targets, what is missing with how to get it, and how fresh it is;
  never scanned, it says so and proposes the scan;
- "what's on the board", "what is in progress" answers from the organic board, with the first cards in progress;
- "did my hand-off work?", "what happened to my hand-off?", "did Claude Code pick up T-002?", "is T-002 done?"
  answers with each hand-off's steps (copied or launched live, picked up, working, answered, done, or nothing back
  yet) and the next step; a task or agent named narrows it to that hand-off (asked of an agent or a task, only when
  one was handed off);
- "use OpenRouter for every role", "switch the models to the GPU machine" proposes ``set_models_preset`` with what each
  role would get; "which models does OpenRouter have?" lists the endpoint's models.

Nothing is written until a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.work_structures import plural as n

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "scan_project": ("Scan the project", "POST", "/api/projects/{pid}/scan", (), (), "project_scan"),
    "set_models_preset": ("Use a model preset for every role", "PUT", "/api/models/presets/use", ("preset",),
                          ("preset", "roles", "models"), "models_preset_all"),
    "link_handoff": ("Link a reply to a hand-off", "POST", "/api/projects/{pid}/handoffs/link",
                     ("handoff", "message"), ("handoff", "message"), "handoff_link"),
}
OPS.update(__import__("kernel.scan_readiness_chat", fromlist=["OPS"]).OPS)   # accept the proposed sources (STA1-AC-25)
SCAN = re.compile(r"\b(scan|rescan|re-scan)\b(?!\s+(?:source|the source|a source|folder for))", re.I)
STATUS = re.compile(r"\b(status of (?:this|the|my) project|project(?:'s)? status|where (?:does|do|is) .{0,40}\bstand|"
                    r"is .{0,40}\bup to date|what did the scan find|tilanne)\b", re.I)
BOARD = re.compile(r"\b(on the board|board|what is (?:open|in progress|being worked on)|what's (?:open|in progress)|"
                   r"open work|backlog)\b", re.I)
HANDOFF = re.compile(r"\b(hand-?offs?|handed (?:off|over)?)\b.*\b(work|working|picked|answer|done|status|"
                     r"stand|back)\b|\bdid (?:my|the) hand-?off\b", re.I)
# Asked of the hand-off in other words: always the hand-off's.
HANDOFF_SAID = re.compile(r"\bwhat happened to (?:my|the|our) hand-?offs?\b|\bstatus of (?:the|my|our) hand-?offs?\b|"
                          r"\bdid (?:the|my) brief (?:reach|get to|arrive)\b", re.I)
_AGENT = r"(?:the (?:coding )?agent|claude(?: code)?|codex|opencode|cursor)"
_TASK = r"\b[TC]-\d+\b"
# Asked of an agent or a task: the hand-off's only when one was handed off (to that agent, or for that task).
# "work", "start" and "get" alone ask of the agent itself ("is codex working?"), so only with a task named (M-275).
HANDOFF_ASKED = re.compile(rf"\b(?:did|has|have|is|was)\s+{_AGENT}\s+(?:pick(?:ed)?(?: it)? up|answer(?:ed)?|"
                           r"done|finish(?:ed)?|repl(?:y|ied))\b|"
                           rf"\b(?:did|has|have|is|was)\s+{_AGENT}\s+(?:work(?:ing|ed)?|start(?:ed)?|get|got)\b"
                           rf".*{_TASK}|"
                           rf"\bwhat did {_AGENT} do with (?:it|the (?:brief|task|hand-?off)|{_TASK})|"
                           rf"\bis {_TASK} (?:done|finished|ready)\b", re.I)
_NAMED_AGENT = re.compile(r"\b(?:claude|codex|opencode|cursor)\b", re.I)    # a specific agent, not "the agent"
PRESET_USE = re.compile(r"\b(use|switch|move|set|point)\b.*\b(every|all|each)\b.*\broles?\b|"
                        r"\bswitch (?:the )?models? to\b|\bmodel preset\b", re.I)
PRESET_LIST = re.compile(r"\bwhich models\b|\blist (?:the )?models\b|\bmodels (?:does|do|can)\b", re.I)
PRESET_WORDS = (("opencode zen", "opencode_zen"), ("zen", "opencode_zen"), ("opencode go", "opencode_go"),
                ("opencode", "opencode_go"), ("openrouter", "openrouter"), ("open router", "openrouter"),
                ("gpu machine", "gpu_machine"), ("gpu box", "gpu_machine"), ("lm studio", "lm_studio"),
                ("ollama", "ollama"), ("llama.cpp", "llama_cpp"),
                ("llama cpp", "llama_cpp"), ("vllm", "vllm"), ("openai", "openai"))
CARDS_SHOWN = 6


def _preset_in(question: str) -> str | None:
    low = question.lower()
    return next((pid for words, pid in PRESET_WORDS if words in low), None)


def _out(text: str, route: str, control: str | None = None, propose: list[Any] | None = None,
         **more: Any) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, **({"control": control} if control else {})},
            "propose": [p for p in propose or [] if p], "dropped": [], "sources": [], "by": "rule",
            "matches": [control] if control else []} | more


def _project(factory: Any, project: Any, question: str) -> Any:
    from kernel.assistant_work import named_project
    from kernel.learn import FACTORY_PID

    named = named_project(factory, question)
    here = project if project is not None and project.pid != FACTORY_PID else None
    return named or here


def _title(p: Any) -> str:
    return str(p.meta.get("title") or p.pid)


def scan_proposal(factory: Any, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import assistant_ops

    return assistant_ops.proposal(factory, "scan_project", {"project": project.pid}, persona=persona,
                                  project=project, summary=f"Scan {_title(project)}")


def _scan_answer(factory: Any, p: Any, persona: str) -> dict[str, Any]:
    from kernel import project_scan

    here = project_scan.readable(p)   # its folders here, else Rihmasto's copy of its source, as the scan reads
    text = (f"I will read {_title(p)} where it is: {n(len(here), 'folder')} on this computer ("
            + ", ".join(f"{f['label']}" for f in here[:6]) + "), the to-do lists and memory of the coding-agent "
            "sessions that worked in them, its own task lists, epics, owners, decisions and deploy files. Nothing is "
            "written into its folders; the result feeds the Board. Confirm below.")
    if not here:
        text = (f"{_title(p)} has no folder on this computer to read: add the folder it lives in (Overview, What "
                "this project is made of), then scan it.")
        return _out(text, f"#/p/{p.pid}/overview", "parts")
    return _out(text, f"#/p/{p.pid}/overview", "project_scan", [scan_proposal(factory, p, persona)])


def _status_answer(factory: Any, p: Any, persona: str) -> dict[str, Any]:
    from kernel import project_scan

    s = project_scan.summary(p)
    if not s["scanned"] and not project_scan.readable(p):     # no folder: nothing to scan (sweep SW-board-3)
        return _scan_answer(factory, p, persona)
    if not s["scanned"]:   # what Rihmasto's own records say (FR-V1-AC-7), then the scan for the project's own work
        from kernel.assistant_status import status_answer

        said = status_answer(p)["answer"]
        return _out(f"{said} It was never scanned, so its own work is not read yet. Scan it: I read its folders and "
                    "agents where they are and put the work on the Board.",
                    f"#/p/{p.pid}/overview", "project_scan", [scan_proposal(factory, p, persona)])
    lines = [s["said"], "Confidence: none, it read no folder." if s["confidence"] == "nothing" else
             f"Confidence: {s['confidence']} (high under a day old, medium under a week, low beyond)."]
    for r in s.get("roots") or []:
        a = r.get("activity") or {}
        if a.get("here") is False:
            lines.append(f"- {r['label']}: {a.get('why')}")
        else:
            lines.append(f"- {r['label']}: {a.get('recent', 0)} {a.get('unit', 'changes')} in 7 days, last "
                         f"{str(a.get('last_at') or 'never')[:10]}"
                         + (f", {a['uncommitted']} uncommitted" if a.get("uncommitted") else ""))
    for m in s.get("missing") or []:
        lines.append(f"Missing: {m['what']}. How: {m['how']}.")
    propose = [scan_proposal(factory, p, persona)] if s["confidence"] in ("low", "medium") else []
    return _out("\n".join(lines), f"#/p/{p.pid}/overview", "project_scan", propose)


def _board_answer(factory: Any, p: Any, persona: str) -> dict[str, Any]:
    from kernel import organic_board, project_scan

    b = organic_board.board(p)
    if not b["scanned"] and not project_scan.readable(p):    # no folder: nothing to scan, add one (sweep SW-board-3)
        out = _scan_answer(factory, p, persona)
        return out | {"answer": out["answer"] + _contract_tasks(p)}
    if not b["scanned"]:
        return _out(b["empty"]["what"] + " " + b["empty"]["how"] + _contract_tasks(p), f"#/p/{p.pid}/board",
                    "project_scan", [scan_proposal(factory, p, persona)])
    lines = _board_lines(p, b)
    gap = next((m for m in b["scan"].get("missing") or [] if m.get("key") == "folders"), None)
    if gap:                     # the scan read no folder: the next step is adding one
        return _out("\n".join([*lines, f"Next step: {gap['how']}."]), f"#/p/{p.pid}/overview", "parts")
    return _out("\n".join(lines), f"#/p/{p.pid}/board", "dev_filters")


def _board_lines(p: Any, b: dict[str, Any]) -> list[str]:
    """The board's counts, the cards in progress and the open work by part; a scan that read no folder is no
    picture, so it says so instead of a confidence."""
    from kernel import organic_board

    c = b["counts"]
    doing = [x for x in b["cards"] if x["column"] == "in_progress"][:CARDS_SHOWN]
    conf = b["scan"].get("confidence")
    conf = "which read no folder" if conf == "nothing" else f"{conf} confidence"
    lines = [f"{_title(p)}'s board (from scan {b['scan'].get('id')}, {conf}): "
             f"{c.get('backlog', 0)} backlog, {c.get('in_progress', 0)} in progress, {c.get('review', 0)} in review, "
             f"{c.get('done', 0)} done."]
    lines += [f"- In progress: {x.get('code') or ''} {x['title']} ({x['source']['said']}, {x['part']}"
              + (f", {x['owner']}" if x.get("owner") else "") + ")" for x in doing]
    groups = organic_board.groups(b["cards"], "part")
    if len(groups) > 1:
        lines.append("By part: " + ", ".join(f"{g['key']} {g['total'] - g['counts']['done']} open" for g in groups))
    from kernel import board_more_chat  # by source, live sessions, what is not read (FR-OBD1-AC-1, AC-6)

    return lines + board_more_chat.board_lines(p, b)


def _contract_tasks(p: Any) -> str:
    """" Its tasks in Rihmasto meanwhile: T-001 done." from the tasks Rihmasto keeps, or nothing."""
    tasks = p.read("tasks.json", {}) or {}
    rows = [(t, s) for t, s in tasks.items() if isinstance(s, dict)]
    said = [f"{t} {str(s.get('status') or 'open').replace('_', ' ')}" for t, s in rows[:6]]
    more = f", and {len(rows) - 6} more (Tasks)" if len(rows) > 6 else ""
    return f" Its tasks in Rihmasto meanwhile ({len(rows)}): {', '.join(said)}{more}." if said else ""


def _asked_of(question: str, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The hand-offs the question names: by its task, else by its agent (none when that agent had none); every one
    when it names neither ("the agent", "my hand-off")."""
    tasks = {t.upper() for t in re.findall(_TASK, question, re.I)}
    low = question.lower()
    named = [r for r in rows if r.get("task") and str(r["task"]).upper() in tasks]
    if named or tasks:
        return named
    agents = [r for r in rows if _to_agent_named(r, low)]
    return agents if agents or _NAMED_AGENT.search(question) else rows


def _to_agent_named(row: dict[str, Any], low: str) -> bool:
    """Whether the hand-off went to the agent the (lower-case) question names."""
    return (str(row.get("agent") or "").lower() in low or str(row.get("to") or "") in low
            or (row.get("to") == "claude-code" and re.search(r"\bclaude\b", low) is not None))


def _handoff_answer(p: Any, question: str = "") -> dict[str, Any]:
    from kernel import handoff_state

    every = handoff_state.states(p)
    rows = _asked_of(question, every) or every
    if not rows:
        return _out(f"Nothing was handed to a coding agent on {_title(p)} yet. On a task, Hand it to a coding agent "
                    "copies the brief; its steps then show here and on the Board.", f"#/p/{p.pid}/board")
    lines = []
    for r in rows[:5]:
        steps = " > ".join(f"{s['word']}{' (inferred)' if s['inferred'] else ''} {str(s['at'] or '')[11:16]}"
                           for s in r["steps"])
        nxt = "; next: " + ", ".join(a["label"] for a in r["next"][:3]) if r["next"] else ""
        lines.append(f"- {r['said']} {steps}{nxt}")
    return _out(f"{n(len(rows), 'hand-off')} on {_title(p)}, newest first:\n" + "\n".join(lines), f"#/p/{p.pid}/board")


def _preset_answer(factory: Any, question: str, persona: str) -> dict[str, Any] | None:
    from kernel import assistant_ops, models_presets, models_setup

    pid = _preset_in(question)
    if pid is None:
        return _out("Name the preset: OpenCode Go, OpenCode Zen, OpenRouter, Ollama, llama.cpp, LM Studio or a GPU "
                    "machine on your network. Models setup has each as one click with Find models and Test.",
                    "#/models",
                    "models_preset_all")
    try:
        planned = models_presets.plan(pid, factory)
    except models_setup.ModelsRefused as exc:
        return _out(f"{exc}. On Models setup, Find models lists what the endpoint offers.", "#/models",
                    "models_preset_all")
    roles = ", ".join(f"{r}: {m}" for r, m in planned["roles"].items())
    kept = f" The {', '.join(planned['kept'])} keep what they have (no second model family there)." \
        if planned["kept"] else ""
    p = assistant_ops.proposal(factory, "set_models_preset", {"preset": pid, "roles": "all",
                                                              "models": planned["roles"]}, persona=persona,
                               summary=f"Use {planned['label']} for every role")
    return _out(f"With {planned['label']} ({planned['base_url']}) every role would answer: {roles}.{kept} The "
                "verifier stays on another model family than the builder. Confirm below, then Test each role.",
                "#/models", "models_preset_all", [p])


def _list_answer(factory: Any, question: str) -> dict[str, Any] | None:
    from kernel import models_presets

    pid = _preset_in(question)
    if pid is None:
        return None
    got = models_presets.list_models(pid, factory)
    if not got["ok"]:
        return _out(f"{got['label']} could not list its models: {got['error']}.", "#/models", "models_list")
    shown = ", ".join(got["models"][:30])
    return _out(f"{got['label']} ({got['host']}) offers {n(got['count'], 'model')}: {shown}"
                + ("…" if got["count"] > 30 else "") + ".", "#/models", "models_list")


def _asks_handoff(p: Any, q: str) -> bool:
    """Whether the words ask where a hand-off stands: by its name, or of an agent or a task that was handed off
    (else "is T-002 done?" is the task's own answer)."""
    if HANDOFF.search(q) or HANDOFF_SAID.search(q):
        return True
    if not HANDOFF_ASKED.search(q):
        return False
    from kernel import handoff_state

    return bool(_asked_of(q, handoff_state.states(p)))


_OTHER_SCAN = re.compile(r"\b(secret|security|vulnerab|feedback|signals?|where\b.{0,20}\busers?)", re.I)


def _is_project_scan(q: str) -> bool:
    if not SCAN.search(q) or _OTHER_SCAN.search(q):
        return False
    from kernel.signals_chat_more import LOOK as SIGNAL_LOOK

    return not SIGNAL_LOOK.search(q)


def _scan_more(factory: Any, q: str, project: Any, persona: str,
               person: str | None = None) -> dict[str, Any] | None:
    """The scan's other answers: the questions and updates a project keeps, readiness and the sources it proposes,
    and what it is missing with a starter (kernel/board_talk_chat.py, scan_readiness_chat.py, scan_missing_chat.py)."""
    from kernel import board_talk_chat, scan_missing_chat, scan_readiness_chat

    for run in (lambda: board_talk_chat.answer(factory, q, project, persona, person=person),
                lambda: scan_readiness_chat.answer(factory, q, project, persona),
                lambda: scan_missing_chat.answer(factory, q, project, persona)):
        got = run()
        if got is not None:
            return got
    return None


def _project_answer(factory: Any, p: Any, q: str, persona: str, named: bool) -> dict[str, Any] | None:
    if _is_project_scan(q):
        from kernel.ask_do import ASKING

        # "scan it" proposes a scan; "what does the scan say?" reads the latest one (a scan proposed when none ran)
        return _status_answer(factory, p, persona) if ASKING.match(q) else _scan_answer(factory, p, persona)
    if _asks_handoff(p, q):
        return _handoff_answer(p, q)
    if STATUS.search(q) or (named and re.search(r"\bstatus\b", q, re.I)):
        return _status_answer(factory, p, persona)
    if BOARD.search(q) and re.search(r"\b(what(?:s|'s|’s)?|show|how many|which)\b", q, re.I):   # "whats" too
        return _board_answer(factory, p, persona)   # never scanned: says so and proposes the scan (SW-ask-13)
    return None


def answer(factory: Any, question: str, project: Any, persona: str,
           person: str | None = None) -> dict[str, Any] | None:
    """The status area's answer by rule, or None when the question is not its own."""
    q = str(question or "")
    if PRESET_LIST.search(q) and _preset_in(q):
        return _list_answer(factory, q)
    if PRESET_USE.search(q):
        return _preset_answer(factory, q, persona)
    more = _scan_more(factory, q, project, persona, person)   # questions waiting, readiness, missing (STA1-AC-15..25)
    if more is not None:
        return more
    p = _project(factory, project, q)
    return None if p is None else _project_answer(factory, p, q, persona, p is not project)


__all__ = ["OPS", "answer", "scan_proposal"]
