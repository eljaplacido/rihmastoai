"""Ask Rihma answers state questions from the records, with a next step (FR-ASK1): "guide from state, never only
describe a view".

A question about how something stands ("how many requirements are covered by tests?", "which branch is it on?", "any
incidents?", "is it confidential?", "where does it deploy?") is read here by rule, in English and Finnish, and answered
from the same records the views read: Health's checks, the knowledge graph's coverage, the repository's commits and
branch, the project's origin, its incidents, its decided cards, its confidentiality and models, its destinations, its
spend. Where an answerer already says it well (the agents' spend, where it runs, the Gnomon posture, the agents at
work) the question is put to it in the words it reads (``reask``). When the records do not hold the answer, it says so
plainly with where it would be.

Finnish questions are read into the same topics (kernel/ask_state_fi.py) and answered the same way.
"""

from __future__ import annotations

import contextvars
import re
from typing import Any

from kernel import agent_workflow_chat as agent_flow
from kernel import ask_state_more as more
from kernel import board_facts_chat as board_facts
from kernel import structure_signals_chat as signals

_INSIDE: contextvars.ContextVar[bool] = contextvars.ContextVar("ask_state_inside", default=False)
# Whether this question has a model to ask: decisions are proposed by rule only without one, so the model (and the
# red team's worst case) still meets every request to decide.
MODEL: contextvars.ContextVar[bool] = contextvars.ContextVar("ask_state_model", default=False)


def reask(factory: Any, project: Any, persona: str, words: str) -> dict[str, Any] | None:
    """The answer Ask Rihma gives to ``words`` by rule, with this router left out (no loop)."""
    from kernel import assistant

    token = _INSIDE.set(True)
    try:
        return assistant.ask(factory, words, persona=persona, project_id=project.pid if project is not None else None,
                             model=None)
    finally:
        _INSIDE.reset(token)


def _rule(words: str) -> re.Pattern[str]:
    return re.compile(words, re.I)


# (the words, what answers them): the first that matches answers. ``reask`` topics name the words an answerer reads.
TOPICS: tuple[tuple[re.Pattern[str], Any], ...] = (
    # the scan's reads (FR-STA1-AC-17..21): the Board since yesterday, priorities and sizes, owners, decisions,
    # contracts, the agents' PRs, evals and tools (kernel/board_facts_chat.py, structure_signals_chat.py,
    # agent_workflow_chat.py), each from the latest scan with its next step
    (_rule(r"\S"), lambda f, p, who, q: board_facts.answer(f, p, who, q)),
    (signals.DECISIONS, signals.decisions), (signals.CONTRACTS, signals.contracts),
    (_rule(r"\S"), lambda f, p, who, q: agent_flow.answer(f, p, who, q)),
    (_rule(r"\b(?:how many|which|what)\b[^?.!]{0,40}\b(?:requirements?|criteria)\b[^?.!]{0,40}\b(?:covered|tested|"
           r"tests?)\b|\btest coverage\b|\bwhich tests? (?:fail|are failing|failed|is failing)\b|\b(?:state|status) of "
           r"(?:the |its )?tests\b|\bare (?:the|its) tests (?:passing|green|ok)\b"), more.tests),
    (_rule(r"\bspec(?:ification)? says?\b|\bsummari[sz]e (?:the |its )?spec\b|"
           r"\bwhat (?:is|are) in (?:the |its )?spec\b|"
           r"\bwhat (?:do|does) (?:the |its )?requirements say\b"), more.spec),
    (_rule(r"\bis (?:the )?ci\b|\bci (?:set up|green|passing|status)\b|\bis ci set up\b"), more.ci),
    (_rule(r"\bexplain\b[^?.!]{0,40}\b(?:fail\w*|red)\b"), more.explain),
    (_rule(r"\b(?:which|what) branch\b|\bwhat changed\b|\blatest commits?\b|\blast commit\b|\brecent commits\b|"
           r"\bwhat'?s new in the code\b|\bis (?:the code|it) up to date\b"), more.code),
    (_rule(r"\bwhere (?:does|did) (?:this|it|the) (?:project|code)? ?come from\b|\bwhere is (?:the|its) code\b|"
           r"\bwhere (?:does|is) (?:the code|it) live\b|\borigin of\b"), more.origin),
    (_rule(r"\bduplicate\b|\bsame (?:project|repo) as\b"), more.duplicate),
    (_rule(r"\bconfidential\b|\bhosted models?\b|\b(?:what|which) models? (?:may|can) it use\b"),
     more.confidential),
    (_rule(r"\bwho (?:approved|decided|signed)\b"), more.approved),
    (signals.OWNERS, signals.owners),     # never "the business owner", a persona (FR-STA1-AC-20)
    (_rule(r"\bany incidents\b|\b(?:open|which|what) incidents\b|\bincidents? open\b"), more.incidents),
    (_rule(r"\bsecurity (?:problems|issues|findings|risks)\b|\bis it secure\b"), more.security),
    (_rule(r"\b(?:the |its )?evidence\b"), more.evidence),
    (_rule(r"\bgnomon\b[^?.!]{0,20}\b(?:set up|installed|configured|on)\b|\bis gnomon\b"),
     lambda f, p, who, q: reask(f, p, who, "what is the gnomon posture?")),
    (_rule(r"\bwhat (?:does|did) it cost\b|\bhow much (?:does|did) (?:it|this|the project) (?:cost|spend)\b|\bspend\b"),
     lambda f, p, who, q: reask(f, p, who, "what did the agents cost")),
    (_rule(r"\bis (?:the )?(?:site|app|service|it) (?:live|up|deployed|running)\b|\bwhere (?:does|is) it deploy\w*\b|"
           r"\bdeploy target\b"), lambda f, p, who, q: reask(f, p, who, "where is this running?")),
    (_rule(r"\bwhat agents? (?:are|is) (?:running|working|active)\b|\bwhat are the agents doing\b"),
     lambda f, p, who, q: reask(f, p, who, "which agents worked here")),
    (_rule(r"\b(?:which|what) automations\b[^?.!]{0,30}\b(?:running|on|active|set up)\b"),
     lambda f, p, who, q: reask(f, p, who, "what runs by itself here?")),
    (_rule(r"\bself-?hosted runner\b|\bci runners?\b[^?.!]{0,20}\b(?:ok|up|working)\b"), more.runner),
)


# Outside any project: how the projects stand ("what's the status?", "how are my projects doing?").
ACROSS = re.compile(r"\b(?:status|how are (?:my|our|the) projects|how is everything|where do (?:we|things) stand)\b",
                    re.I)
# The status of one thing that is not the projects ("what is my feedback status?"): that thing's answerer's
OTHER_STATUS = re.compile(r"\b(?:feedback|scan|ci|tests?|checks?|ledger|release)\b", re.I)
# Words that ask to read how something stands without a question mark: "any incidents", "show me the evidence".
READ = re.compile(r"^\W*(?:any|show(?: me)?|explain|tell me|list|summari[sz]e)\b", re.I)
# "What is X?" or "what does X do?": what a thing in the cockpit is, which the map's description says.
DEFINE = re.compile(r"^\W*(?:what(?:'s| is| are)\s+(?:(?:a|an|the)\s+)?[\w-]+(?:\s+[\w-]+){0,3}|what (?:does|do)\s+"
                    r"(?:(?:a|an|the)\s+)?[\w-]+(?:\s+[\w-]+){0,3}\s+(?:do|show|mean))\s*\??\s*$", re.I)
# A question about where something is in the cockpit, or how to do something there: the map answers it.
PLACE = re.compile(r"^\W*(?:where\b|how (?:do|can|should) (?:i|we)\b)|"
                   r"\b(?:view|page|tab|button|menu|control|sidebar|palette)\b", re.I)


def strong(question: str, hits: list[dict[str, Any]], act: bool) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """The map's hits for a state question only when the best one is named by its whole label or a synonym ("how
    many requirements are covered by tests?" shares only "test" with a connection's Test button, so it is no answer).
    A record answers a state question before the map is read (kernel/ask_records.py); a hit the words only came near
    is dropped and never offered as where more is (FR-ASK1). A request, or a question about a place, keeps every hit.
    (the hits kept, None)."""
    from kernel.assistant_rules import words

    if act or not hits or PLACE.search(question) or not (question.rstrip().endswith("?") or _asking(question)):
        return hits, None
    top = hits[0]
    named = _named(question, [words(top["label"]), *(words(s) for s in top.get("synonyms") or [])])
    return (hits, None) if named else ([], None)


def _named(question: str, names: list[set[str]]) -> bool:
    """Whether the question names the map item: by its whole label or a synonym, or, asking what it is ("what is the
    square?", "what does the analyst do?"), by a word of it, which the map's description then answers."""
    from kernel.assistant_rules import words

    said = words(question)
    # one word of a longer question ("is the coffee machine warm?" and Machines) is not the question named
    if any(n and said >= n and (len(n) > 1 or len(said) <= 2) for n in names):
        return True
    return DEFINE.match(question) is not None and any(said & n for n in names)


def _asking(question: str) -> bool:
    from kernel.ask_do import ASKING

    return ASKING.match(question) is not None or READ.match(question) is not None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The state answer by rule, or None when the question is not one of these (or is a request to act)."""
    from kernel import ask_state_fi
    from kernel.ask_do import ASKING
    from kernel.learn import FACTORY_PID

    q = " ".join(str(question or "").rsplit("\n\nNow: ", 1)[-1].split())
    if not q or q.startswith("[UI focus"):
        return None
    here = None if project is None or project.pid == FACTORY_PID else project
    english = None if _INSIDE.get() else ask_state_fi.english(q)
    if english is not None:       # the same answer as the English question gets, from the same records and scope
        return reask(factory, project, persona, english)
    if not (ASKING.match(q) or q.endswith("?") or READ.match(q)):
        return None
    if here is None:              # across projects: which project needs what, each with its next step
        across = project is None and ACROSS.search(q) and not OTHER_STATUS.search(q)   # Rihmasto itself is its own
        return reask(factory, None, persona, "what should I do next?") if across else None
    return _topic(factory, here, persona, q)


def _topic(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """The first topic whose words the question uses and that answers it; a machine not yet known first."""
    up = more.REACH.search(q)
    if up and (got := more.unknown_machine(factory, up.group(1), persona, project)) is not None:
        return got
    for pattern, handle in TOPICS:
        got = handle(factory, project, persona, q) if pattern.search(q) else None
        if got is not None:
            return got
    return None
