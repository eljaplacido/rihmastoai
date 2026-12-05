"""Ask Rihma about machines, asks between agents and machines, and reachability, by rule (FR-XAG1, FR-RCH1).

- "what am I waiting on from other agents?", "open asks": the asks open or delivered across projects;
- "which machines do I have?", "list machines": the machines, how each is reached and its agents;
- "is the laptop reachable?", "test the connection to build-server", "can you reach github?": the doctor's verdict, its
  fix and, when not reachable, the drafted ask offered to send (kernel/reach.py; one read-only test, nothing kept);
- "ask the agent on laptop to run git status", "ask codex on build-server whether the tests pass": a proposal
  (``ask_put``) the person confirms, signed; the answer comes back into the agent channel;
- "the answer to AK-0002 is …": a proposal (``ask_answer``) to file it; "withdraw AK-0002": ``ask_withdraw``;
- "add the machine laptop, reached by ssh laptop, windows": ``machine_add`` (", also known as dgx", ", runner label
  build-box" give its other names and its CI runner's labels); "remove the machine laptop": ``machine_remove``.

Copying an ask for the other agent and making a reply link stay clicks beside the ask (the clipboard is the person's,
and a reply link is shown once): Ask Rihma takes the person there. It writes nothing itself.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import asks, machines, reach
from kernel.learn import FACTORY_PID

WAITING = re.compile(r"\b(?:what|which)\b.*\bwait\w*\b.*\b(?:other |another |remote )?agents?\b"
                     r"|\bopen asks?\b|\basks? (?:waiting|open)\b|\bwaiting on (?:other |the )?agents?\b", re.I)
# About the list itself ("which machines?", "list my machines"), never a question that only mentions a machine
# ("which data leaves the machine?" is about integrations).
LIST_MACHINES = re.compile(r"\b(?:which|what|list|show)\s+(?:are\s+)?(?:my\s+|our\s+|the\s+)?machines\b"
                           r"|\bmy machines\b|\bmachines\s+(?:do|have|are)\s+(?:i|we|there)\b", re.I)
REACH = re.compile(r"\b(?:is|are)\s+(?:the\s+|my\s+)?(?P<a>[\w.-]+)\s+(?:reachable|up|online|connected)\b"
                   r"|\b(?:test|check)\s+(?:the\s+)?(?:connection|ssh|reach)\s+(?:to|with|of)\s+(?:the\s+)?(?P<b>[\w.:/-]+)"
                   r"|\bcan (?:you|rihmasto|it) (?:reach|connect to)\s+(?:the\s+)?(?P<c>[\w.:/-]+)", re.I)
# "test the machine" (the one the open project's code comes from), "test gpubox" (a registered machine) (SW-ask-do-7)
TEST_MACHINE = re.compile(r"^\W*(?:please\s+)?(?:test|check|ping)\s+(?:the\s+|my\s+|this\s+|its\s+)?(?P<m>[\w.-]+)"
                          r"(?:\s+machine)?\s*[?.!]*\s*$", re.I)
ASK = re.compile(r"\bask\s+(?:the\s+)?(?P<agent>[\w.-]+?)?\s*(?:agent\s+)?on\s+(?:the\s+)?(?P<machine>[\w.-]+)\s+"
                 r"(?:to\s+|whether\s+|if\s+|about\s+|:\s*)?(?P<text>.+)$", re.I | re.S)
ANSWER = re.compile(r"\b(?:the\s+)?answer\s+(?:to|for)\s+(?P<aid>AK-\d{4,6})\s*(?:is|was|:)\s*(?P<text>.+)$",
                    re.I | re.S)
WITHDRAW = re.compile(r"\b(?:withdraw|cancel|drop)\s+(?:the\s+ask\s+)?(?P<aid>AK-\d{4,6})\b", re.I)
ADD = re.compile(r"\badd\s+(?:a\s+|the\s+)?machine\s+(?:called\s+|named\s+)?(?P<name>[a-z0-9][\w.-]*)"
                 r"(?:.*?\b(?:ssh|alias)\s+(?P<address>[\w.@\\-]+))?(?:.*?\b(?P<os>windows|linux|macos|mac)\b)?", re.I)
# "…, also known as builder and dgx", "…, runner label build-box": a machine's other names and its CI runner labels.
_LIST = r"(?P<v>[a-z0-9][\w.-]*(?:\s*(?:,|\band\b)\s*[a-z0-9][\w.-]*)*)"
KNOWN_AS = re.compile(r"\b(?:also\s+)?known\s+as\s+" + _LIST, re.I)
LABELS = re.compile(r"\brunner\s+labels?\s+" + _LIST, re.I)
NOT_A_NAME = {"windows", "linux", "macos", "mac", "runner", "reached", "ssh", "also", "known", "with", "its"}
PRONOUNS = {"this", "it", "that", "the", "its", "where", "which", "from", "here", "there", "my", "our", "a", "an"}
REMOVE = re.compile(r"\b(?:remove|delete)\s+(?:the\s+)?machine\s+(?P<name>[a-z0-9][\w.-]*)", re.I)
GENERIC_AGENT = {"the", "an", "a", "my", "agent", "coding"}
# "Add the runner label build-box to the machine it runs on" (the map's runner band), "... to laptop", "... on this
# computer", "which machine runs the runner label build-box?": where a self-hosted runner label runs (FR-AUM1)
_LABEL = r"(?P<label>[a-z0-9][\w.-]{0,40})"
RUNNER_LABEL = re.compile(r"\b(?:add|put|give)\s+(?:the\s+)?(?:ci\s+)?runner\s+label\s+" + _LABEL + r"\s+(?:to|on)\s+"
                          r"(?:the\s+)?(?:(?:machine|computer|pc)\s+)?(?P<name>[a-z0-9][\w.-]*)", re.I)
WHICH_RUNNER = re.compile(r"\b(?:which|what)\s+(?:machine|computer)\s+(?:runs|carries|has)\s+(?:the\s+)?(?:ci\s+)?"
                          r"(?:(?:self-hosted\s+)?runner\s+(?:labell?ed\s+|label\s+)?|label\s+)" + _LABEL, re.I)
THIS = {"this", "here", "my"}


def _out(answer: str, *, propose: list[dict[str, Any]] | None = None, nav: dict[str, Any] | None = None,
         steps: list[str] | None = None) -> dict[str, Any]:
    return {"answer": answer, "steps": [{"text": s, "action": "navigate"} for s in steps or []], "navigate": nav,
            "propose": propose or [], "dropped": [], "sources": [], "by": "rule", "matches": ["asks"]}


def _project_of(project: Any) -> Any:
    return project if project is not None and project.pid != FACTORY_PID else None


def _waiting(factory: Any) -> dict[str, Any]:
    s = asks.summary(factory)
    return _out(s["said"], nav={"route": "#/home", "control": "asks_waiting"})


def _machines(factory: Any) -> dict[str, Any]:
    rows = machines.listed(factory)
    if not rows:
        return _out(machines.describe(factory)["said"], nav={"route": "#/settings", "control": "machines_page"})
    lines = [f"{m['name']}: by {m['reach']}{' (' + m['address'] + ')' if m.get('address') else ''}, "
             f"{m.get('os', 'unknown')}{', agents ' + ', '.join(m['agents']) if m.get('agents') else ''}"
             f"{', also known as ' + ', '.join(m['aliases']) if m.get('aliases') else ''}"
             f"{', CI runner labels ' + ', '.join(m['labels']) if m.get('labels') else ''}"
             for m in rows]
    return _out("Your machines (all projects share them): " + "; ".join(lines) + ".",
                nav={"route": "#/settings", "control": "machines_page"})


def _reach(factory: Any, project: Any, target: str, persona: str) -> dict[str, Any] | None:
    raw = target.strip(" ?.!")
    name = raw if raw.lower().startswith("https://") else raw.lower()
    known = machines.get(factory, name) is not None or name == "github" or name.lower().startswith("https://") or (
        name in {p.pid for p in factory.projects()})
    if not known:
        return None
    r = reach.doctor(factory, name)
    text = r["said"] + ("" if r.get("ok") else " To fix it: " + " ".join(f"({i}) {s}" for i, s in
                                                                           enumerate(r.get("fix") or [], 1)))
    props = []
    draft, here = r.get("draft"), _project_of(project)
    if draft and here is not None:
        props.append(_ask_prop(here, draft, persona))
        text += f" I drafted an ask to {draft['to']} on {draft['machine']} with these steps: confirm it to send."
    return _out(text, propose=props, nav={"route": "#/settings", "control": "reach_test"})


def _ask_prop(project: Any, d: dict[str, Any], persona: str) -> dict[str, Any]:
    return {"action": "ask_put", "why": f"Ask {d['to']}{' on ' + d['machine'] if d.get('machine') else ''}.",
            "persona": persona, "project": project.pid,
            "args": {"to": d["to"], "machine": d.get("machine"), "text": d["text"], "why": d.get("why") or "",
                     "expects": d.get("expects") or "", "source": d.get("source")}}


def _ask(factory: Any, project: Any, m: re.Match[str], persona: str) -> dict[str, Any] | None:
    machine = machines.get(factory, m.group("machine"))
    if machine is None:
        return None
    here = _project_of(project)
    if here is None:
        return _out(f"Open the project the ask is about, then ask again: an ask to the agent on {machine['name']} "
                    "lives in that project's agent channel.", nav={"route": "#/projects"})
    word = (m.group("agent") or "").lower()
    agent = word if word and word not in GENERIC_AGENT else (machine.get("agents") or ["coding-agent"])[0]
    text = " ".join(m.group("text").split()).rstrip("?")
    d = {"to": agent, "machine": machine["name"], "text": text, "why": "asked in Ask Rihma", "expects": ""}
    return _out(f"I'll put this to {agent} on {machine['name']}: \"{text}\". Confirm it, signed with your name; the "
                f"answer comes back into the agent channel. If nothing connects to {machine['name']}, copy it for the "
                "agent there from the ask.", propose=[_ask_prop(here, d, persona)],
                nav={"route": f"#/p/{here.pid}/agents", "control": "asks_list"})


def _answer(project: Any, m: re.Match[str], persona: str) -> dict[str, Any] | None:
    here = _project_of(project)
    if here is None:
        return None
    aid = m.group("aid").upper()
    text = m.group("text").strip()
    prop = {"action": "ask_answer", "why": f"File the answer to {aid}.", "persona": persona, "project": here.pid,
            "args": {"aid": aid, "text": text}}
    return _out(f"I'll file this as the answer to {aid}. Confirm it, signed with your name.", propose=[prop])


def _withdraw(project: Any, m: re.Match[str], persona: str) -> dict[str, Any] | None:
    here = _project_of(project)
    if here is None:
        return None
    aid = m.group("aid").upper()
    prop = {"action": "ask_withdraw", "why": f"Withdraw {aid}.", "persona": persona, "project": here.pid,
            "args": {"aid": aid}}
    return _out(f"I'll withdraw {aid}. Confirm it, signed with your name.", propose=[prop])


def _words(pattern: re.Pattern[str], text: str) -> list[str] | None:
    """The names a phrase lists, up to the first word that starts another part of the sentence ("…, linux")."""
    found = pattern.search(text)
    if not found:
        return None
    out = []
    for w in (x.lower() for x in re.split(r"\s*(?:,|\band\b)\s*", found.group("v")) if x):
        if w in NOT_A_NAME:
            break
        out.append(w)
    return out or None


def _machine_add(factory: Any, m: re.Match[str], persona: str) -> dict[str, Any] | None:
    name = m.group("name").lower()
    if name in PRONOUNS:      # "add the machine this comes from": the origin's machine, not one named "this"
        return None
    address, said_os = m.group("address"), (m.group("os") or "").lower()
    system = {"mac": "macos"}.get(said_os, said_os)
    args = {"name": name, "reach": "ssh" if address else "hand", "address": address, "os": system or None,
            "aliases": _words(KNOWN_AS, m.string), "labels": _words(LABELS, m.string)}
    prop = {"action": "machine_add", "why": f"Add the machine {name}.", "persona": persona, "project": None,
            "args": {k: v for k, v in args.items() if v}}
    who = " or ".join(machines.editors(factory))
    return _out(f"I'll add the machine {name}" + (f", reached by ssh {address}" if address else ", reached by hand")
                + f". The machine list is kept by {who}; confirm it, signed with your name.", propose=[prop],
                nav={"route": "#/settings", "control": "machines_page"})


def _machine_remove(factory: Any, m: re.Match[str], persona: str) -> dict[str, Any] | None:
    name = m.group("name").lower()
    if machines.get(factory, name) is None:
        return None
    prop = {"action": "machine_remove", "why": f"Remove the machine {name}.", "persona": persona, "project": None,
            "args": {"name": name}}
    return _out(f"I'll remove the machine {name}; asks already sent there keep their record. Confirm it.",
                propose=[prop], nav={"route": "#/settings", "control": "machines_page"})


def _label_prop(m: dict[str, Any], label: str, persona: str, why: str) -> dict[str, Any]:
    """machine_add on a listed machine: only its labels change, the label added beside those it carries."""
    labels = [*(m.get("labels") or []), label]
    return {"action": "machine_add", "why": why, "persona": persona, "project": None,
            "args": {"name": m["name"], "labels": labels}}


def _this_prop(factory: Any, project: Any, persona: str, label: str, host: str) -> list[dict[str, Any]]:
    """This computer, not listed yet, added with the label: the CI runner proposal kernel/connect_chat.py makes for
    the project whose workflow names it, else the machine added by hand."""
    from kernel import connect_chat

    made = [p for p in connect_chat.runner_here(factory, project, persona, label).get("propose") or []
            if p.get("action") == "act"]
    return made or [{"action": "machine_add", "why": f"This computer ({host}) runs the runner {label}.",
                     "persona": persona, "project": None, "args": {"name": host, "reach": "hand", "labels": [label]}}]


def _runner_label(factory: Any, project: Any, label: str, name: str | None, persona: str) -> dict[str, Any]:
    """Where a self-hosted runner label runs: the machine that carries it, or the label proposed for the machine
    named (its other labels kept), or for each listed machine and this computer when none is named."""
    from kernel import project_origin

    label, rows = label.lower(), machines.listed(factory)
    has = next((m for m in rows if label in (m.get("labels") or [])), None)
    if has is not None:
        return _out(f"The runner label {label} is already carried by {has['name']} (reached {has['reach']}): what "
                    f"runs on it is placed there. To move it, remove the label from {has['name']} first.", nav=MACHINES)
    here = project_origin.this_machine(rows)
    mine = machines.get(factory, here["machine"]) if here.get("machine") else None
    word = (name or "").lower()
    if word in THIS:
        props = [_label_prop(mine, label, persona, f"This computer ({mine['name']}) runs the runner {label}.")] \
            if mine else _this_prop(factory, project, persona, label, here["host"])
        return _out(f"I'll add the runner label {label} to this computer ({here['host']}). Confirm it, signed with "
                    "your name.", propose=props, nav=MACHINES)
    named = machines.get(factory, word) if word and word not in PRONOUNS else None
    if named is not None:
        return _out(f"I'll add the runner label {label} to {named['name']}, keeping the labels it has. Confirm it, "
                    "signed with your name.", propose=[_label_prop(named, label, persona, f"{named['name']} runs the "
                                                                   f"runner {label}.")], nav=MACHINES)
    return _label_choices(factory, project, persona, label, word if word not in PRONOUNS else "", here, mine)


MACHINES = {"route": "#/settings", "control": "machines_page"}


def _label_choices(factory: Any, project: Any, persona: str, label: str, word: str, here: dict[str, Any],
                   mine: dict[str, Any] | None) -> dict[str, Any]:
    """No machine named: the label proposed for each listed machine (this computer first, three at most), and for
    this computer when it is not listed yet."""
    rows = machines.listed(factory)
    first = ([mine] if mine else []) + [m for m in rows if m["name"] != (mine or {}).get("name")]
    props = [_label_prop(m, label, persona, f"{m['name']} runs the runner {label}.") for m in first[:3]]
    props += [] if mine else _this_prop(factory, project, persona, label, here["host"])
    names = [m["name"] for m in first[:3]] + ([] if mine else ["this computer"])
    missing = f"No machine named {word} is in your list. " if word else ""
    return _out(f"{missing}No machine in your list carries the runner label {label}. Which one runs it? Confirm the "
                f"one it runs on ({', '.join(names)}): the label is added beside its others, signed, and the map "
                "places that runner's jobs there.", propose=props, nav=MACHINES)


def _machine_named(factory: Any, project: Any, word: str) -> str | None:
    """The registered machine a word names; "machine" is the open project's own (its code's origin), else the only
    one registered. None when the word names no machine."""
    from kernel import project_origin

    if word.lower() not in ("machine", "computer", "box", "host"):
        found = machines.resolve(factory, word)
        return found["name"] if found else None
    here = _project_of(project)
    org = project_origin.origin(here) if here is not None else {}
    rows = machines.listed(factory)
    return org.get("machine") or (rows[0]["name"] if len(rows) == 1 else None)


def _test_machine(factory: Any, project: Any, m: re.Match[str], persona: str) -> dict[str, Any] | None:
    name = _machine_named(factory, project, m.group("m"))
    return _reach(factory, project, name, persona) if name else None


def _reach_q(factory: Any, project: Any, m: re.Match[str], persona: str) -> dict[str, Any] | None:
    return _reach(factory, project, m.group("a") or m.group("b") or m.group("c") or "", persona)


# In this order: the first pattern that matches and gets an answer wins.
RULES: tuple[tuple[re.Pattern[str], Any], ...] = (
    (ANSWER, lambda f, p, m, who: _answer(p, m, who)),
    (WITHDRAW, lambda f, p, m, who: _withdraw(p, m, who)),
    (ASK, _ask),
    (RUNNER_LABEL, lambda f, p, m, who: _runner_label(f, p, m.group("label"), m.group("name"), who)),
    (WHICH_RUNNER, lambda f, p, m, who: _runner_label(f, p, m.group("label"), None, who)),
    (REMOVE, lambda f, p, m, who: _machine_remove(f, m, who)),
    (ADD, lambda f, p, m, who: _machine_add(f, m, who)),
    (WAITING, lambda f, p, m, who: _waiting(f)),
    (REACH, _reach_q),
    (TEST_MACHINE, _test_machine),
    (LIST_MACHINES, lambda f, p, m, who: _machines(f)),
)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = " ".join(str(question or "").split())
    for pattern, handle in RULES if q else ():
        m = pattern.search(q)
        out = handle(factory, project, m, persona) if m else None
        if out:
            return out
    return None
