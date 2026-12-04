"""Ask Rihma about Insights per persona, by rule from the records (FR-INS2): guide, don't describe.

The natural questions of the area, answered from the same reads the page draws (no model):

- **a lens**: "what should I look at as a tester?", "what does the developer see?", "how do my projects stand now
  against what they should be?", "insights for IT": the lens's questions each answered in one line, the one action
  that moves the needle most proposed (kernel/insights_lens.py);
- **play-test**: "what should I play-test today?", "what should I try?": the parts changed since they were last
  played, with their open issues and the build under test (kernel/insights_playtest.py);
- **record a play-test**: "I played the ford: it failed, the followers got stuck" proposes ``record_playtest``,
  signed by the person when they confirm; nothing is written into the project's folder;
- **report an issue**: "report an issue in the ford: wolves run away" proposes ``report_playtest_issue``, filed for
  the developer as a card tied to the part, signed (kernel/playtest_issue_chat.py, FR-INS2-AC-10);
- **infrastructure**: "what infrastructure does the game run?", "is its multiplayer server checked?": each
  part its files say it runs, whether a check watches it, and the fix proposed (kernel/insights_infra.py);
- **set it up for me**: "set it up for me", "set up the loans app for me", "fill the gaps": every fix Rihma has for the
  project (or for every project), proposed as one ``apply_fixes``, signed once; a critical fix is left for its own
  confirmation.

Anything else returns None and Ask Rihma answers as before.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import playtest_issue_chat
from kernel.work_structures import plural

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "record_playtest": ("Record a play-test", "POST", "/api/projects/{pid}/playtest", ("subsystem", "verdict"),
                        ("subsystem", "verdict", "notes"), "playtest_record"),
    # an issue found in play, filed for the developer and tied to its part (kernel/playtest_issue.py, FR-INS2-AC-10)
    "report_playtest_issue": ("Report a play-test issue", "POST", "/api/projects/{pid}/playtest/issue",
                              ("subsystem", "text"), ("subsystem", "text"), "playtest_report"),
}
PLAY = re.compile(r"\b(what (should|do|can|could) (i|we) (play[- ]?test|test|try)( today| now| first)?\b|play[- ]?test "
                  r"map|what (needs|is there) to (play[- ]?test|try)|which (parts?|subsystems?) (to|should i) "
                  r"(play[- ]?)?test|what should (my|the|our) (testers?|players?) (look at|test|try|play)|"
                  r"mitä (pelitestaan|testaan|kokeilen))", re.I)
RISK = re.compile(r"\b(which|what) projects? (is|are) (in the worst shape|worst off|in trouble|at risk)\b", re.I)
# Without a project, "is anything at risk?" asks it of every project: the same card (FR-PST1-AC-7).
ANY_RISK = re.compile(r"^\W*((is|are) )?(anything|any projects?|something|what) (is |are )?(at risk|off track|in "
                      r"trouble)( now| right now| today| across (the |my |our )?projects)?\W*$", re.I)
RECORD = re.compile(r"\bi (?:played|play[- ]?tested|tested|tried) (?:the )?(?P<part>[\w -]{2,40}?)\s*[:,.;-]\s*"
                    r"(?P<rest>.+)", re.I)
FAILED = re.compile(r"\b(fail\w*|broke\w*|broken|stuck|crash\w*|bug\w*|freez\w*|wrong|not work\w*|doesn'?t work)\b",
                    re.I)
COULD_NOT = re.compile(r"\b(could ?n[o']t|cannot|can'?t) (check|test|play|reach|get)\b", re.I)
INFRA = re.compile(r"\b(what infrastructure|infrastructure (of|for|in|does)|which infrastructure|multiplayer (server|"
                   r"backend|networking)|is (its|the) (multiplayer|server|infrastructure|database) checked|"
                   r"what (does|do) "
                   r"(it|this|they|the project|the app|the service) run\b|deploy targets?|infrastructure concerns?|"
                   r"infra map|"
                   r"mikä infra)", re.I)
LENS = re.compile(r"\b(now (vs|versus|against) (what it )?should|now vs\.? should|how do (my|our|the) projects stand|"
                  r"what (matters|should i look at|is actionable) (for me|as (an?|the) [\w ]+)|my lens|insights for "
                  r"(an?|the)? ?[\w ]+|what does (?:(?:an?|the) )?[\w ]+ see\b|(tester|developer|it|business owner|ai "
                  r"architect|product owner|operations|compliance)'?s? (lens|view|insights))", re.I)
SETUP = re.compile(r"\b(set (it|this|them|everything|\w+( \w+)?) up for me|set up [\w ]+ for me|fill (the|its|their) "
                   r"gaps|set up what is missing|aseta (se|kaikki) kuntoon)\b", re.I)
PERSONA_WORDS = ((r"\bai architect", "ai_architect"), (r"\bproduct owner", "product_owner"),
                 (r"\bbusiness owner|\bthe owner\b", "business_owner"), (r"\btesters?\b|\bplayers?\b", "end_user"),
                 (r"\bdevelopers?\b", "developer"), (r"\b(it|admin)'?s? (lens|view|insights)|\bas (it|admin)\b|"
                                                     r"\bfor (it|admin)\b|\bit and admin\b|\bit admin\b|"
                                                     r"\bit (person|people|team|staff|side)\b", "it"),
                 (r"\boperations\b", "operations"), (r"\bcompliance\b", "compliance"))
SHOWN = 4


def _out(text: str, route: str, propose: list[Any], pid: str | None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": "insights_lens"},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there",
                                    "project": pid}],
            "dropped": [], "sources": [], "by": "rule", "matches": ["insights_lens"]}


def _here(factory: Any, project: Any, question: str) -> Any:
    """The project the question names by its title, else the open one (not Rihmasto's own), else none."""
    from kernel.assistant_howto import named_project

    own = project is not None and project.pid.startswith("_")
    return named_project(factory, question, None if project is None else project.pid) or (None if own else project)


def persona_in(question: str, persona: str) -> str:
    """The persona a question names ("as a tester", "the developer's lens"), else the asker's."""
    return next((p for word, p in PERSONA_WORDS if re.search(word, question, re.I)), persona)


def _fix_proposal(factory: Any, fix: dict[str, Any] | None, persona: str, project: Any) -> list[dict[str, Any]]:
    from kernel import assistant_ops

    if not fix:
        return []
    pids = [project.pid] if project is not None else (fix["projects"][:1] if fix["critical"] else fix["projects"])
    p = assistant_ops.proposal(factory, "apply_fixes", {"fixes": [fix["id"]], "projects": pids}, persona=persona,
                               project=project, summary=f"{fix['title']}: {plural(len(pids), 'project')}")
    return [p] if p else []


def lens_answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any]:
    """A persona's lens in Ask Rihma: each question answered in a line, the needle's fix proposed."""
    from kernel import insights_lens

    who = persona_in(question, persona)
    m = insights_lens.lens(factory, who, project)
    lines = [f"{m['title']}'s view of {project.meta.get('title') if project is not None else 'every project'}:"]
    lines += [f"- {q['question']} {q['answer']}" for q in m["questions"]]
    lines.append(f"Now against what it should be: {m['line']}.")
    fix = next((q["action"]["fix"] for q in m["questions"] if (q.get("action") or {}).get("kind") == "fix"), None)
    pid = project.pid if project is not None else None
    route = (f"#/p/{pid}/insights?lens={m['lens']}" if pid else f"#/insights?lens={m['lens']}")
    return _out("\n".join(lines), route, _fix_proposal(factory, fix, persona, project), pid)


def _part_named(question: str, project: Any) -> dict[str, Any] | None:
    """The part of the project's play-test map the question names ("... play-test the ford?"), or None."""
    from kernel.insights_playtest import view

    if project is None:
        return None
    low = f" {re.sub(r'[^a-z0-9]+', ' ', question.lower())} "
    named = [r for r in view(project)["rows"] if len(r["key"]) >= 3 and f" {r['label'].lower()} " in low]
    return max(named, key=lambda r: len(r["key"]), default=None)


def _part_answer(project: Any, r: dict[str, Any]) -> dict[str, Any]:
    """One part: why to play it now, the behaviours to check in play, and its open issues."""
    lines = [f"{r['label']}: {r['why']}."]
    if r.get("laws"):
        lines.append(f"Check these in play ({plural(r['laws'], 'behaviour')} stated in {r.get('path')}, first ones):")
        lines += [f"- {s['said']}" for s in r.get("sample") or []]
    lines += [f"- open: {i['id']}: {i['title']}" for i in (r.get("issues") or [])[:SHOWN]]
    lines.append(f"Then tell me how it went (\"I played {r['label']}: ...\") and I record it, signed.")
    return _out("\n".join(lines), f"#/p/{project.pid}/insights?lens=end_user", [], project.pid)


def play_answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any]:
    """What to play-test (or try) now, on the project (one part when the question names it), or across every
    project with the games first."""
    from kernel import insights_lens

    part = _part_named(PLAY.sub(" ", question), project)    # a part named like the asking words ("look") is not asked
    if part is not None:
        return _part_answer(project, part)
    m = insights_lens.lens(factory, "end_user", project)
    play = next(q for q in m["questions"] if q["id"] == "play")
    lines = [play["answer"]] + [f"- {r['label']}: {r['value']} ({r['why']})" for r in play["rows"][:SHOWN]]
    other = [q["answer"] for q in m["questions"] if q["id"] in ("open_issues", "build")]
    pid = project.pid if project is not None else None
    if pid:
        lines.append("Tell me how it went (\"I played <part>: it passed / failed, ...\") and I record it, signed.")
    return _out("\n".join(lines + other), f"#/p/{pid}/insights?lens=end_user" if pid else "#/insights?lens=end_user",
                [], pid)


def record_answer(factory: Any, question: str, project: Any, persona: str, found: re.Match) -> dict[str, Any] | None:
    """'I played the ford: it failed ...' as a record_playtest proposal, signed when the person confirms."""
    from kernel import assistant_ops
    from kernel.insights_playtest import VERDICTS, view

    keys = {r["key"]: r for r in view(project)["rows"]}
    part = found.group("part").strip().lower().replace(" ", "_")
    said = found.group("part").strip().lower()
    sub = part if part in keys else next((k for k in keys if k.replace("_", " ") == said),
                                         "*" if said in ("game", "build", "whole game", "whole build") else None)
    if sub is None:
        return None
    rest = found.group("rest").strip()
    verdict = "could_not_check" if COULD_NOT.search(rest) else "failed" if FAILED.search(rest) else "passed"
    p = assistant_ops.proposal(factory, "record_playtest", {"subsystem": sub, "verdict": verdict, "notes": rest[:500]},
                               persona=persona, project=project,
                               summary=f"Play-test of {sub if sub != '*' else 'the whole build'}: {VERDICTS[verdict]}")
    text = (f"I can record it: {sub if sub != '*' else 'the whole build'} {VERDICTS[verdict]}, with your notes. "
            "Confirm and it is signed with your name; nothing is written into the project's folder.")
    return _out(text, f"#/p/{project.pid}/insights?lens=end_user", [p] if p else [], project.pid)


def infra_answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any]:
    """What a project runs, whether each part is checked, and the fix proposed; across projects when none is named."""
    from kernel import insights_lens

    m = insights_lens.lens(factory, "it", project)
    q = next(x for x in m["questions"] if x["id"] == "infra")
    lines = [q["answer"]] + [f"- {r['label']}: {r['value']}" + (f" ({r['why']})" if r["why"] else "")
                             for r in q["rows"][:6]]
    pid = project.pid if project is not None else None
    fix = (q.get("action") or {}).get("fix")
    return _out("\n".join(lines), f"#/p/{pid}/insights?lens=it" if pid else "#/insights?lens=it",
                _fix_proposal(factory, fix, persona, project), pid)


def setup_answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any]:
    """Every fix Rihma has (on the project, or everywhere), proposed as one signed batch; a critical one stays apart."""
    from kernel import assistant_ops, fixes_hub

    rows = fixes_hub.suggest(factory, project)
    batch = [f for f in rows if not f["critical"]]
    pid = project.pid if project is not None else None
    where = project.meta.get("title") if project is not None else "every project"
    if not batch:
        return _out(f"Nothing to set up for {where}: Rihma has no fix it can apply there now.",
                    f"#/p/{pid}/insights" if pid else "#/insights", [], pid)
    args: dict[str, Any] = {"fixes": [f["id"] for f in batch]}
    if pid:
        args["projects"] = [pid]
    p = assistant_ops.proposal(factory, "apply_fixes", args, persona=persona, project=project,
                               summary=f"Set up {where}: {len(batch)} fix(es), signed once")
    lines = [f"I can set up {where} with {len(batch)} fix(es), signed once; each project's own route checks your "
             "rights there and one that refuses is said:"]
    lines += [f"- {f['title']} ({f['priority_said']})" for f in batch[:6]]
    held = len(rows) - len(batch)
    if held:
        lines.append(f"{held} critical fix(es) stay apart: each is confirmed on its own.")
    return _out("\n".join(lines), f"#/p/{pid}/insights" if pid else "#/insights", [p] if p else [], pid)


# Each lens card's own question (its Ask Rihma button sends it, a person may type it): the card it is.
CARDS = {"which projects are at risk and why": "risk", "which areas need something here and why": "risk",
         "what is waiting on me and what does it hold up": "waiting",
         "what does the ai cost and on which project": "cost", "what one thing moves the needle most": "needle",
         "what really fails in the build and tests now": "failing",
         "which code areas change most and which carry findings": "churn", "what runs where and is it checked": "infra",
         "which checks cannot measure and why": "cannot_measure", "are the security findings real": "security",
         "what is still open from earlier tests and players": "open_issues",
         "which build am i testing and is it green": "build",
         "where do the tokens go and how much runs locally": "tokens", "can every coding agent hear a nudge": "reach",
         # the product owner's, operations' and compliance's own lenses, and convergence (FR-INS2-AC-8, AC-9)
         "do agent runs converge or keep going round": "converge",
         "how much of what is stated has a test and how much is proven": "trace",
         "what changed and was it validated since": "changed", "which open decisions miss a viewpoint": "viewpoints",
         "are the compliance basics in place licence personal data security policy": "basics",
         "which criteria are proven which only claimed which not measured": "proven",
         "is the record intact and were the approvals real judgement": "trail",
         "what runs live and is any of it down": "live",
         "which incidents are open by cause and how fast are they resolved": "incidents",
         "which automations failed or did nothing": "automations"}
# "Do my agent runs converge?", "are the agents stuck retrying?": the AI architect's convergence card (FR-INS2-AC-8).
CONVERGE = re.compile(r"\b(do (my|our|the) (agent )?runs converge|how many rounds do (the )?(tasks|agents) need|"
                      r"are (the )?agents (stuck )?retrying|do (the )?agents get it right (the )?first time|"
                      r"do (agent )?runs converge)\b", re.I)
SUFFIX = re.compile(r"\s*\(([^()]{1,200})\)\s*$")


def card_of(question: str) -> str | None:
    """The lens card a question is (its own words, with or without the '(project or row)' its button adds)."""
    q = SUFFIX.sub("", str(question or ""))
    return CARDS.get(re.sub(r"[^a-z0-9]+", " ", q.lower()).strip())


def _read_only(question: str, propose: list[dict[str, Any]], card: dict[str, Any], route: str, pid: str | None,
               lines: list[str]) -> list[dict[str, Any]]:
    """A card asked about, not asked to act on: its first row named, and Take me there in place of its fix."""
    from kernel.assistant_rules import asks_for_action

    if not propose or asks_for_action(question):
        return propose
    first = card["rows"][0]["label"] if card["rows"] else "the first row"
    lines.append(f"Next: open {first} on Insights; Rihma proposes its fix when you ask to apply it.")
    return [{"action": "open", "args": {"route": route}, "why": f"see {first} and its fix", "project": pid}]


def card_answer(factory: Any, question: str, project: Any, persona: str, qid: str) -> dict[str, Any]:
    """One lens card answered from the same records the card shows: its answer, impact, the first rows, and its
    action proposed (a fix as one signed apply_fixes, else the place it is done)."""
    from kernel import insights_lens as L

    own = L.lens_of(persona)
    lens = own if qid in L.LENSES[own]["asks"] else next(k for k, v in L.LENSES.items() if qid in v["asks"])
    ctx = L.Ctx(factory, project, persona if lens == own else lens)
    card = L.QUESTIONS[qid](ctx)
    card["action"] = L._fallback(card, ctx.pid)
    lines = [card["answer"]] + ([f"Impact: {card['impact']}."] if card["impact"] else [])
    lines += [f"- {r['label']}: {r['value']}" + (f" ({r['why']})" if r["why"] else "") for r in card["rows"][:SHOWN]]
    pid = project.pid if project is not None else None
    route = f"#/p/{pid}/insights?lens={lens}" if pid else f"#/insights?lens={lens}"
    act = card["action"] or {}
    propose = _fix_proposal(factory, act.get("fix"), persona, project) if act.get("kind") == "fix" else []
    propose = _read_only(question, propose, card, route, pid, lines)     # a question to read: never a write (ASK1)
    if act.get("kind") == "link":
        lines.append(f"Next: {act['label']}.")
        propose = [{"action": "open", "args": {"route": act["href"]}, "why": act["label"], "project": pid}]
    elif act.get("kind") == "playtest":
        lines.append("Tell me how it went (\"I played <part>: ...\") and I record it, signed.")
    return _out("\n".join(lines), route, propose, pid)


def _card(q: str, here: Any) -> str | None:
    """The lens card a question names: its own words, a risk question, or convergence (FR-INS2-AC-8)."""
    if card_of(q):
        return card_of(q)
    if RISK.search(q) or (here is None and ANY_RISK.search(q)):
        return "risk"
    return "converge" if CONVERGE.search(q) else None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Insights' answer to the question, or None when it is not this area's."""
    q = str(question or "")
    here = _here(factory, project, q)
    card = _card(q, here)
    if card is not None:
        return card_answer(factory, q, here, persona, card)
    issue = playtest_issue_chat.answer(factory, q, here, persona)     # "report an issue in the ford: ..."
    if issue is not None:
        return issue
    found = RECORD.search(q)
    if found and here is not None:
        got = record_answer(factory, q, here, persona, found)
        if got:
            return got
    if PLAY.search(q):
        return play_answer(factory, q, here, persona)
    if INFRA.search(q):
        return infra_answer(factory, q, here, persona)
    if SETUP.search(q) and not _connects_an_agent(q):   # "set up MCP for me" is connecting an agent (FR-IDE2)
        return setup_answer(factory, q, here, persona)
    if LENS.search(q):
        return lens_answer(factory, q, here, persona)
    return None


def _connects_an_agent(question: str) -> bool:
    from kernel import ide_chat

    return ide_chat.asks(question)


__all__ = ["CARDS", "OPS", "answer", "card_answer", "card_of", "infra_answer", "lens_answer", "persona_in",
           "play_answer", "record_answer", "setup_answer"]
