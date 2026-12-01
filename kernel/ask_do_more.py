"""Ask Rihma's do-requests about decisions, code, machines and the rest, by rule (FR-ASK1; kernel/ask_do.py has the
checks, automations and the assessment). Each one is the cockpit's own signed write for the person to confirm, or,
where the cockpit keeps the act to its own place (filing a finding, closing an incident), the record named and Take
me there to it.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.govern_reads import title as _title

_CID = re.compile(r"\bC-\d{1,9}\b", re.I)
VERDICT = re.compile(r"\b(retry|approve|accept|reject|refuse|defer|decline|stop|keep|park|acknowledge|validate)\b",
                     re.I)
DECIDE_WORDS = re.compile(r"^\W*(?:please\s+)?(?:approve|accept|reject|decline|refuse|retry)\s+(?:the\s+)?"
                          r"(?P<what>.{3,80}?)\s*[.!]?$", re.I)
DECISIONS = re.compile(r"\b(?:show|list|see|open)\b[^?.!]{0,20}\b(?:open |pending |waiting )?(?:decisions|cards)\b"
                       r"|\b(?:which|what) (?:cards|decisions)\b[^?.!]{0,20}\bwait"
                       r"|\bnäytä\b[^?.!]{0,20}\bpäätökset\b", re.I)
GRAPH = re.compile(r"\b(?:show|open|see)\b[^?.!]{0,20}\b(?:knowledge )?graph\b", re.I)
# "update" only with where from: "update its code to log errors" asks for a change, not a sync
SYNC = re.compile(r"\b(?:sync|pull|fetch)\b[^?.!]{0,30}\b(?:upstream|latest commits|from (?:github|origin|the remote|"
                  r"where it lives)|its code)\b|\bupdate\b[^?.!]{0,30}\b(?:from (?:upstream|github|origin|the remote|"
                  r"where it lives)|latest commits)\b|\bsynkronoi\w*\b", re.I)
MACHINE = re.compile(r"\bconnect\b[^?.!]{0,30}\b(?:gpu machine|machine)\b|\badd\b[^?.!]{0,20}\bmachine\s+(?:this|it|"
                     r"that)\s+(?:comes|lives|is)\b|"
                     r"\b(?:add|register)\s+(?:the\s+)?(?P<name>[\w.-]+)\s+as\s+a\s+machine\b",
                     re.I)
FEEDBACK = re.compile(r"\b(?:collect|gather|get|ask for)\b[^?.!]{0,25}\bfeedback\b", re.I)
# "create a task to add X": the words after "to" are the change; "a change for the login page" names none
TASK = re.compile(r"\b(?:create|add|make|file|open)\s+(?:a\s+|an\s+)?(?:new\s+)?(?:task|change|card)\s+(?:to|that)\s+"
                  r"(?P<text>.{3,300})$", re.I)
_FID = re.compile(r"\bF-\d{1,6}\b", re.I)
_IID = re.compile(r"\bI-\d{1,6}\b", re.I)
INCIDENTS = re.compile(r"\b(?:close|resolve|clear|mark)\b[^?.!]{0,25}\b(?:incidents?|I-\d{1,6})\b", re.I)
FINDING = re.compile(r"\bfile\b[^?.!]{0,30}\b(?:findings?|F-\d{1,6})\b", re.I)
FINDINGS = re.compile(r"\b(?:show|list|see|what are)\b[^?.!]{0,25}\bfindings\b", re.I)
PART = re.compile(r"\badd\s+(?P<path>[\w:./\\~-]+)\s+as\s+a\s+part\b", re.I)
INSTALL = re.compile(r"\binstall\b[^?.!]{0,20}\b(?:packages|dependencies|requirements|deps)\b", re.I)


def _out(text: str, route: str | None, control: str | None = None, propose: list[Any] | None = None) -> dict[str, Any]:
    from kernel.ask_do import out

    return out(text, route, control, propose)


def _action(factory: Any, project: Any, persona: str, action: str, args: dict[str, Any], label: str
            ) -> tuple[dict[str, Any] | None, str | None]:
    """An assistant action (decide, report a change, a website chat), checked as Confirm will send it."""
    from kernel.rule_propose import _checked

    p, why = _checked(factory, project, persona, {"action": action, "args": args, "why": "you asked for it"}, label)
    if p is not None:
        p.setdefault("args", {})["summary"] = p.get("summary") or label
    return p, why or None


def decide_ids(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any]:
    """"retry C-0061": the decision on each card named, with the verdict the words say."""
    from kernel.canon import Canon

    verdict = VERDICT.search(question).group(1).lower()     # type: ignore[union-attr]
    named = list(dict.fromkeys(c.upper() for c in _CID.findall(question)))
    made = []
    for cid in named:
        try:
            card = Canon(project).get_card(cid)
        except (KeyError, OSError):
            made.append((None, f"there is no card {cid} on {_title(project)}"))
            continue
        if card["state"] != "open":
            made.append((None, f"{cid} is already decided"))
            continue
        made.append(_action(factory, project, persona, "decide", {"card": cid, "verdict": verdict, "reason": ""},
                            "Decide"))
    return _offered(made, f"#/p/{project.pid}/inbox/{named[0]}", "decide")


def _offered(made: list[tuple[dict[str, Any] | None, str | None]], route: str, control: str, text: str = ""
             ) -> dict[str, Any]:
    from kernel.ask_do import offer

    return offer(text, made, route, control)


def _card_words(c: dict[str, Any]) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", f"{c['title']} {c.get('body') or ''}".lower()))


def _verdict(verb: str, card: dict[str, Any]) -> str:
    """The verdict the verb says, as the card takes it: "approve" a change card is its "accept"."""
    said = verb.lower()
    return "accept" if said == "approve" and said not in card["verdicts"] and "accept" in card["verdicts"] else said


def decide_words(factory: Any, project: Any, persona: str, what: str, verb: str) -> dict[str, Any] | None:
    """"approve the upstream change": the one open card whose title the words name, decided as said."""
    from kernel.canon import Canon

    said = {w for w in re.findall(r"[a-z0-9]+", what.lower()) if len(w) > 2} - {"the", "this", "that", "change",
                                                                                 "card", "one"}
    cards = Canon(project).cards(state="open")
    hits = [c for c in cards if said and said <= _card_words(c)]
    if not hits and said:
        return None
    if len(hits) != 1:
        listed = "; ".join(f"{c['id']} {c['title'][:80]}" for c in (hits or cards)[:5]) or "none"
        return _out(f"Say which card: the open ones that fit are {listed}. For example \"{verb} C-...\".",
                    f"#/p/{project.pid}/inbox", "decide")
    c = hits[0]
    made = [_action(factory, project, persona, "decide", {"card": c["id"], "verdict": _verdict(verb, c), "reason": ""},
                    "Decide")]
    return _offered(made, f"#/p/{project.pid}/inbox/{c['id']}", "decide", f"That is {c['id']}: {c['title'][:140]}.")


def _whose(card: dict[str, Any], persona: str, deciders: tuple[str, ...]) -> str:
    return "yours" if persona in deciders else "for " + ", ".join(deciders)


def open_decisions(project: Any, persona: str) -> dict[str, Any]:
    """The open cards by id, what each asks and whether it is the asking persona's to decide."""
    from kernel.canon import Canon, deciders_of

    cards = Canon(project).cards(state="open")
    if not cards:
        return _out(f"Nothing is open on {_title(project)}: no decision waits.", f"#/p/{project.pid}/inbox", "decide")
    lines = [f"{c['id']} {c['title'].splitlines()[0][:100]} ({_whose(c, persona, deciders_of(c))})" for c in cards[:8]]
    mine = next((c for c in cards if persona in deciders_of(c)), None)
    step = f" Next: decide {mine['id']} (Take me there)." if mine else " None is yours to decide as this persona."
    return _out(f"{len(cards)} open on {_title(project)}: " + "; ".join(lines) + "." + step,
                f"#/p/{project.pid}/inbox" + (f"/{mine['id']}" if mine else ""), "decide")


def machine(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """The machine the project's code comes from, registered from its origin (kernel/connect_chat.py)."""
    from kernel import connect_chat

    return connect_chat.register(factory, project, persona)


def sync(factory: Any, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel import adopt, project_origin
    from kernel.ask_do import op

    if not adopt.is_adopted(project):
        return _out(f"{_title(project)} was not adopted from a repository, so there is no upstream to sync: its code "
                    "is built here.", f"#/p/{project.pid}/overview", None)
    org = project_origin.origin(project)
    where = (f" Its code comes from {org.get('url')}, on another machine: the sync fetches from there over ssh, "
             "so that machine must be reachable (Connections, Test)." if org.get("kind") == "machine" else "")
    made = [op(factory, "sync_upstream", {}, persona, project, f"Sync {_title(project)}'s code from where it lives")]
    return _offered(made, f"#/p/{project.pid}/data", "data_sync",
                    "A sync fetches the upstream again and records what moved; main is not moved, and new commits "
                    "come to Review as a change." + where)


def feedback(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    made = [_action(factory, project, persona, "create_embed", {"kind": "feedback", "origins": []},
                    "Make a feedback chat for your website")]
    return _offered(made, "#/square", "create_embed",
                    "End users give feedback through a chat on your website; each message lands on the Square, where "
                    "it becomes a change. Name the website's address (https://...) in the form that opens.")


def task(factory: Any, project: Any, persona: str, text: str) -> dict[str, Any]:
    made = [_action(factory, project, persona, "report_change", {"text": text.strip().rstrip(".")},
                    f"Report a change: {text.strip()[:80]}")]
    return _offered(made, f"#/p/{project.pid}/changes", "report",
                    "It goes through the gate as a change, as Report a change does.")


def incidents(factory: Any, project: Any, persona: str, q: str = "") -> dict[str, Any]:
    """Open incidents close on the Incidents view once their cause is fixed; a check's once it passes again. An
    incident named ("mark I-0044 fixed") is that one only."""
    from kernel import incidents as inc
    from kernel.ask_do import op

    named = {x.upper() for x in _IID.findall(q)}
    rows = [i for i in inc.incidents(factory, pid=project.pid) if i["state"] not in inc.DONE
            and (not named or i["id"] in named)]
    if not rows:
        return _out(f"No incident {'of those named ' if named else ''}is open on {_title(project)}.",
                    f"#/p/{project.pid}/incidents", "incidents_open")
    checks = sorted({str(i.get("where") or "").split("check:", 1)[1] for i in rows if "check:" in str(i.get("where"))})
    made = [op(factory, "run_check", {"check": c}, persona, project, f"Run {c} again") for c in checks]
    text = (f"Open: {'; '.join(i['id'] + ' ' + str(i.get('summary'))[:80] for i in rows[:5])}. A check's incident is "
            "marked fixed on Incidents once that check passes again" + (": run them again first." if checks else "."))
    return _offered(made, f"#/p/{project.pid}/incidents", "incidents_open", text) if checks else \
        _out(text + " Take me there opens them.", f"#/p/{project.pid}/incidents", "incidents_open")


def findings(project: Any) -> dict[str, Any]:
    """The open findings of the latest assessment, most severe first, and what to do with the first."""
    from kernel.assistant_live import open_findings

    rows = open_findings(project)
    if not rows:
        return finding(project)
    listed = "; ".join(f"{r['id']} ({r['severity']}, {r['perspective']}) {r['title']}" for r in rows[:6])
    return _out(f"{len(rows)} open finding(s) on {_title(project)}, most severe first: {listed}. Next: open "
                f"{rows[0]['id']} on Assessment and file it as a change, or mark it not relevant there.",
                f"#/p/{project.pid}/assessment", "assessment")


def finding(project: Any, q: str = "") -> dict[str, Any]:
    """The finding the words name ("file F-7 as a change"), else the most severe open one, and where it is filed."""
    from kernel.assistant_live import open_findings

    rows = open_findings(project)
    if not rows:
        return _out(f"{_title(project)} has no open assessment finding: run the assessment first.",
                    f"#/p/{project.pid}/assessment", "run_assessment")
    named = {x.upper() for x in _FID.findall(q)}
    top = next((r for r in rows if str(r["id"]).upper() in named), None) if named else rows[0]
    if top is None:
        return _out(f"{', '.join(sorted(named))} is not an open finding of {_title(project)}'s latest assessment; "
                    f"the most severe open one is {rows[0]['id']}.", f"#/p/{project.pid}/assessment", "assessment")
    lead = "That finding" if named else "The most severe open finding"
    return _out(f"{lead} is {top['id']} ({top['severity']}, {top['perspective']}): {top['title']}. "
                "Filing it as a change is your judgement on the Assessment, beside its evidence: Take me there "
                "opens it, then File as a change.", f"#/p/{project.pid}/assessment", "assessment_changes")


def part(factory: Any, project: Any, persona: str, path: str) -> dict[str, Any]:
    from pathlib import Path

    from kernel.ask_do import op

    if not Path(path).expanduser().is_dir():     # the route refuses a folder that is not here: never offered
        return _out(f"There is no folder {path} on this computer: name the folder the part lives in, as \"add "
                    "C:/work/app-deploy as a part\".", f"#/p/{project.pid}/overview", "parts")
    made = [op(factory, "add_part", {"path": path}, persona, project, f"Add {path} as a part")]
    return _offered(made, f"#/p/{project.pid}/overview", "parts",
                    "A part is read where it is, with the main folder; nothing is written there.")


def install(project: Any) -> dict[str, Any]:
    from kernel.assistant_work import _stated

    stated = _stated(project, ("install", "setup", "build"))
    said = (f" Its own instructions state: {', '.join(f'`{c}`' for c in stated[:3])}." if stated else
            " Its own instructions state no install command.")
    return _out("Rihmasto never installs packages into your folder: run the install in the Console (a working copy) or "
                f"your own terminal." + said, f"#/p/{project.pid}/console", "console_run")


def _in_project(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel.ask_state import MODEL

    by_rule = not MODEL.get()        # with a model, a decision is the model's to propose, checked as ever
    m = DECIDE_WORDS.match(q)
    rules = ((by_rule and _CID.search(q) and VERDICT.search(q), lambda: decide_ids(factory, q, project, persona)),
             (by_rule and m and not _CID.search(q), lambda: decide_words(factory, project, persona, m.group("what"),
                                                                         q.split()[0])),
             (by_rule and DECISIONS.search(q), lambda: open_decisions(project, persona)),
             (GRAPH.search(q), lambda: _out(f"{_title(project)}'s knowledge graph: what each requirement rests on and "
                                            "what checks it, issues highlighted.", f"#/p/{project.pid}/graph")),
             (SYNC.search(q), lambda: sync(factory, project, persona)),
             (MACHINE.search(q), lambda: machine(factory, project, persona)),
             (FEEDBACK.search(q), lambda: feedback(factory, project, persona)),
             (INCIDENTS.search(q), lambda: incidents(factory, project, persona, q)),
             (FINDING.search(q), lambda: finding(project, q)),
             (FINDINGS.search(q), lambda: findings(project)),
             (PART.search(q), lambda: part(factory, project, persona, PART.search(q).group("path"))),
             (INSTALL.search(q), lambda: install(project)))
    for hit, handle in rules:
        if hit:
            got = handle()
            if got is not None:
                return got
    t = TASK.search(q)
    return task(factory, project, persona, t.group("text")) if t else None


def answer(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    """A do-request about decisions, code, machines and the rest; None when the words are none of these."""
    from kernel.ask_do import ASKING

    if not q or project is None or (ASKING.match(q) and not (DECISIONS.search(q) or FINDINGS.search(q))):
        return None
    return _in_project(factory, q, project, persona)
