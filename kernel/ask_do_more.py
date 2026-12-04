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
DECIDE_WORDS = re.compile(r"^\W*(?:please\s+)?(?:approve|accept|reject|decline|refuse|retry|defer|park|validate|"
                          r"acknowledge)\s+(?:the\s+)?"
                          r"(?P<what>.{3,80}?)\s*[.!]?$", re.I)
OTHER_ID = re.compile(r"\b(?:IN|RW|IF|XI)-\d")   # another area's record (an insight, a review, a feed): its answerer's
DECISIONS = re.compile(r"\b(?:show|list|see|open)\b[^?.!]{0,20}\b(?:open |pending |waiting )?(?:decisions|cards)\b"
                       r"|\b(?:which|what) (?:cards|decisions)\b[^?.!]{0,20}\bwait"
                       r"|\bnäytä\b[^?.!]{0,20}\bpäätökset\b"
                       r"|\banything (?:for|waiting (?:on|for)) me\b|\bwhat(?:'s| is)? wait(?:s|ing)? (?:on|for) me\b"
                       r"|\b(?:mikä|mitä) odottaa minua\b", re.I)
GRAPH = re.compile(r"\b(?:show|open|see)\b[^?.!]{0,20}\b(?:knowledge )?graph\b", re.I)
# "update" only with where from: "update its code to log errors" asks for a change, not a sync
SYNC = re.compile(r"\b(?:sync|pull|fetch)\b[^?.!]{0,30}\b(?:upstream|latest commits|from (?:github|origin|the remote|"
                  r"where it lives)|its code)\b|\bupdate\b[^?.!]{0,30}\b(?:from (?:upstream|github|origin|the remote|"
                  r"where it lives)|latest commits)\b|\bsynkronoi\w*\b", re.I)
MACHINE = re.compile(r"\bconnect\b[^?.!]{0,30}\b(?:gpu machine|machine)\b|\badd\b[^?.!]{0,20}\bmachine\s+(?:this|it|"
                     r"that)\s+(?:comes|lives|is)\b|"
                     r"\b(?:add|register)\s+(?:the\s+)?(?P<name>[\w.-]+)\s+as\s+a\s+machine\b|"
                     r"\blisää\b[^?.!]{0,20}\bkone\w*\b",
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
    made: list[tuple[dict[str, Any] | None, str | None]] = []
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


def decide_words(factory: Any, project: Any, persona: str, what: str, verb: str) -> dict[str, Any] | None:
    """"approve the upstream change", "defer all the old upstream cards": the open cards the words name, decided as
    said (kernel/ask_do_cards.py)."""
    from kernel import ask_do_cards

    return ask_do_cards.decide(factory, project, persona, what, verb)


def _whose(card: dict[str, Any], persona: str, deciders: tuple[str, ...]) -> str:
    return "yours" if persona in deciders else "for " + ", ".join(deciders)


def _decisions_said(project: Any, own: list[dict[str, Any]], repo: list[dict[str, Any]]) -> str:
    from kernel.say_join import clause, short  # cut on a word with an ellipsis, never mid-phrase (SW-ask-8)

    lines = [f"{i['ref']} {clause(short(str(i['title']).splitlines()[0], 100))} "
             f"({'yours' if i['yours'] else 'for ' + ', '.join(i['deciders'])})" for i in own[:8]]
    text = (f"{len(own)} open on {_title(project)}: " + "; ".join(lines) + "." if own else
            f"No card or question waits on a person on {_title(project)}.")
    if repo:
        text += (f" {sum(i['count'] for i in repo)} proposals from its own repository wait: "
                 + "; ".join(str(i["title"]) for i in repo[:4]) + ".")
    return text


def _decisions_next(factory: Any, project: Any, persona: str, q: dict[str, Any],
                    mine: dict[str, Any] | None) -> tuple[str, str, str | None, list[Any]]:
    """(what to do next, where, the control, the proposal): the person's own first, else Rihma's batch."""
    from kernel import decide_chat

    if mine is not None:
        verb = {"ask": "answer", "action": "approve or decline"}.get(mine["source"], "decide")
        return (f" Next: {verb} {mine['ref']} (Take me there).", mine["href"],
                "decide" if mine["source"] == "card" else None, [])
    settle, route = q["proposal"]["count"], decide_chat._route(project)
    if not settle:
        return " None is yours to decide as this persona.", route, "triage_open", []
    return (f" Rihma can settle {settle} of them by its rules: confirm below, or open Decide what matters.", route,
            "decide_apply", [decide_chat._apply_proposal(factory, project, persona, q)])


def open_decisions(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """What waits on a decision in the project, as Decide what matters and the Inbox count it (kernel/decide_queue.py):
    the open cards, the questions put to people and the agents waiting, each with whether it is the asking persona's,
    then the proposals from its own repository and what Rihma can settle of them (SW-decide-1)."""
    from kernel.decide_queue import queue

    q = queue(factory, project, persona=None if persona in (None, "*") else persona)
    own = [i for i in q["items"] if i["source"] != "repo"]
    repo = [i for i in q["items"] if i["source"] == "repo"]
    if not own and not repo:
        return _out(f"Nothing is open on {_title(project)}: no decision waits.", f"#/p/{project.pid}/inbox", "decide")
    step, route, control, propose = _decisions_next(factory, project, persona, q,
                                                    next((i for i in own if i["yours"]), None))
    return _out(_decisions_said(project, own, repo) + step, route, control, propose)


def machine(factory: Any, project: Any, persona: str, name: str | None = None) -> dict[str, Any]:
    """The machine the project's code comes from, registered from its origin; one the words name must be it
    (kernel/connect_chat.py)."""
    from kernel import connect_chat

    return connect_chat.register(factory, project, persona, name)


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
    # the Sync button is in the repository source's drawer, which Context opens for ?source= (SW-ask-do-9)
    return _offered(made, f"#/p/{project.pid}/context?source=repository", "data_sync",
                    "A sync fetches the upstream again and records what moved; main is not moved, and new commits "
                    "come to Review as a change." + where)


def feedback(factory: Any, project: Any, persona: str, q: str = "") -> dict[str, Any]:
    """Where the project's users already talk first (FR-SIG1, FB-0015): the places Rihma found, each to connect on one
    signature, and those already heard, with a chat on its website as one more option. Only when Rihma found nothing
    and nothing is connected is the website chat the answer."""
    from kernel import signal_view, signals_chat

    sq = signal_view.square(factory, project.pid)
    heard = [f for d in sq["projects"] for f in d["finds"] if f["state"] in ("connected", "built_in")]
    has_chat = any(f.get("adapter") == "embed" for f in heard)      # its website chat is there already
    embed = (None, None) if has_chat else _action(factory, project, persona, "create_embed",
                                                  {"kind": "feedback", "origins": []},
                                                  "Make a feedback chat for your website")
    if not sq["proposals"] and not heard:
        return _offered([embed], "#/square", "create_embed",
                        "End users give feedback through a chat on your website; each message lands on the Square, "
                        "where it becomes a change. Name the website's address (https://...) in the form that opens.")
    got = signals_chat.where_answer(factory, project, q, persona)
    made = [p for p in got["propose"] if p.get("action") != "open"]
    if embed[0] is None:
        return got
    return {**got, "propose": [*made, embed[0]],
            "answer": got["answer"] + " One more way: a feedback chat on your website, each message landing on the "
                                      "Square (confirm it below and name the website's address in the form)."}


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
    from kernel.say_join import clause, short

    listed = "; ".join(i["id"] + " " + clause(short(i.get("summary"), 80)) for i in rows[:5])
    text = (f"Open: {listed}. A check's incident is "
            "marked fixed on Incidents once that check passes again" + (": run them again first." if checks else "."))
    return _offered(made, f"#/p/{project.pid}/incidents", "incidents_open", text) if checks else \
        _out(text + " Take me there opens them.", f"#/p/{project.pid}/incidents", "incidents_open")


def findings(project: Any) -> dict[str, Any]:
    """The open findings of the latest assessment, most severe first, and what to do with the first."""
    from kernel.assistant_live import open_findings

    rows = open_findings(project)
    if not rows:
        return finding(project)
    listed = "; ".join(f"{r['id']} ({r['severity']}, {r['perspective']}) {r['said']}" for r in rows[:6])
    return _out(f"{len(rows)} open finding(s) on {_title(project)}, by priority: {listed}. Next: open "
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
                    f"the first open one by priority is {rows[0]['id']}.", f"#/p/{project.pid}/assessment",
                    "assessment")
    lead = "That finding" if named else "The first open finding by priority"
    return _out(f"{lead} is {top['id']} ({top['severity']}, {top['perspective']}): {top['said']}. "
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
                "your own terminal." + said, f"#/p/{project.pid}/console", "console_run")


def _decide(q: str) -> re.Match[str] | None:
    """"accept the ..." about this area's cards; None when the words name another area's record ("accept IN-0003":
    the insights from elsewhere vet it, FR-INS3)."""
    return None if OTHER_ID.search(q) else DECIDE_WORDS.match(q)


def _in_project(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    from kernel.ask_do_verbs import CI_READ  # "pull the CI results from GitHub" reads the checks, not the code
    from kernel.ask_state import MODEL

    by_rule = not MODEL.get()        # with a model, a decision is the model's to propose, checked as ever
    m = _decide(q)
    rules = ((by_rule and _CID.search(q) and VERDICT.search(q), lambda: decide_ids(factory, q, project, persona)),
             (by_rule and m and not _CID.search(q),
              lambda: decide_words(factory, project, persona, m.group("what") if m else "", q.split()[0])),
             (by_rule and DECISIONS.search(q), lambda: open_decisions(factory, project, persona)),
             (GRAPH.search(q), lambda: _out(f"{_title(project)}'s knowledge graph: what each requirement rests on and "
                                            "what checks it, issues highlighted.", f"#/p/{project.pid}/graph")),
             (SYNC.search(q) and not CI_READ.search(q), lambda: sync(factory, project, persona)),   # not the checks
             (machine_hit := MACHINE.search(q),
              lambda: machine(factory, project, persona, machine_hit["name"] if machine_hit else None)),
             (FEEDBACK.search(q), lambda: feedback(factory, project, persona, q)),
             (INCIDENTS.search(q), lambda: incidents(factory, project, persona, q)),
             (FINDING.search(q), lambda: finding(project, q)),
             (FINDINGS.search(q), lambda: findings(project)),
             (part_hit := PART.search(q),
              lambda: part(factory, project, persona, part_hit.group("path") if part_hit else "")),
             (INSTALL.search(q), lambda: install(project)))
    for hit, handle in rules:
        if hit:
            got = handle()
            if got is not None:
                return got
    t = TASK.search(q)
    return task(factory, project, persona, t.group("text")) if t else None


def _decisions(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Rihmasto's own cards (project ``_factory``), or with no project open the cards of the project the words name
    ("approve all the notes upstream changes", SW-ask-do-4)."""
    from kernel import ask_do_cards
    from kernel.ask_state import MODEL

    m = _decide(q)
    if MODEL.get() or not m or _CID.search(q):
        return decide_ids(factory, q, project, persona) if project is not None and not MODEL.get() and \
            _CID.search(q) and VERDICT.search(q) else None
    if project is None:
        return ask_do_cards.across(factory, persona, m.group("what"), q.split()[0])
    return decide_words(factory, project, persona, m.group("what"), q.split()[0])


def answer(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    """A do-request about decisions, code, machines and the rest; None when the words are none of these."""
    from kernel.ask_do import ASKING
    from kernel.learn import FACTORY_PID

    if not q or (ASKING.match(q) and not (DECISIONS.search(q) or FINDINGS.search(q))):
        return None
    if project is None or project.pid == FACTORY_PID:
        return _decisions(factory, q, project, persona)
    return _in_project(factory, q, project, persona)
