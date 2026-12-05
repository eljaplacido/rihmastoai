"""Ask Rihma's records router (FR-ASK1): a question about how something stands is answered from the record that holds
it, never from a view's description.

The by-rule answerers (kernel/assistant_chain.py) take the phrasings they know; what none of them took used to fall to
the cockpit's map, which describes a view ("Track shows whether a project stays on track...") when the person asked
"any risks?". Before the map answers, a state question is read here by what it asks about, on word stems, and
answered from the same records the views read: the open project's when one is open, every project's when none is.
A question about where something is, or what a thing in the cockpit is ("what is a posture?"), stays the map's.

When no record answers it, ``nothing`` says so, says what Rihma can answer from the records, and gives the nearest
real next step from the project's state (or, across projects, which project needs what). Nothing is written.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import ask_records_across as across
from kernel import ask_records_more as more
from kernel import ask_records_read as read
from kernel.ask_state import _rule

# "whats on the board" and "whats blocking" are typed without the apostrophe
_WHATS = re.compile(r"\bwhats\b", re.I)
WHAT_IS = re.compile(r"^\W*what(?:'s| is| are)\s+(?:the\s+)?(.+?)\s*\??\s*$", re.I)
# A record named by its id ("what does C-0003 mean?") is that record's question, never the map's
RECORD_ID = re.compile(r"\b(?:C|T|FB|I|F|Q|AU)-\d{1,7}\b", re.I)
# A request to read, said without a question word: "give me a short summary", "anything for compliance?"
READ = re.compile(r"^\W*(?:any(?:thing)?|show(?: me)?|explain|tell me|list|summari[sz]e|give me)\b", re.I)
# What a thing in the cockpit is ("what is a posture?", "what does the analyst do?"): the map's description says it
DEFINE = re.compile(r"^\W*(?:what(?:'s| is| are) (?:a|an)\s+[\w-]+(?:\s+[\w-]+){0,2}|what (?:does|do)\s+"
                    r"(?:(?:a|an|the)\s+)?"
                    r"[\w-]+(?:\s+[\w-]+){0,3}\s+(?:do|mean))\s*\??\s*$", re.I)
BARE_WORDS = 4      # a phrase this short naming a topic ("open tasks") asks how it stands



# (the words, what answers them), first match first, inside a project. A handler may return None to let the next try.
PROJECT: tuple[tuple[re.Pattern[str], Any], ...] = (
    (_rule(r"\bC-\d{3,6}\b"), more.card),
    (_rule(r"\bT-\d{3,6}\b"), read.task),
    (_rule(r"\bFB-\d{3,6}\b"), across.feedback_item),
    (_rule(r"\b(?:rihmasto|rihma|you) (?:not|cannot|can'?t|does ?n[o']t|do ?n[o']t) see\b|\bcannot see here\b|"
           r"\bblind spots?\b"), more.cannot_see),
    (_rule(r"\barchived?\b"), more.archived),
    (_rule(r"\bduplicates?\b|\bsame (?:project|repo) as\b|\btwo \S+(?: \S+)? projects\b|"
           r"\bwhich one is (?:real|right)\b"),
     more.duplicate),
    (_rule(r"\bwho (?:decides|approves|may decide|can decide|signs)\b"), read.deciders),
    (_rule(r"\bwhy\b[^?.!]{0,25}\b(?:\d+|so many)\b[^?.!]{0,12}\b(?:decisions|cards|proposals)\b|"
           r"\bhow many (?:decisions|cards|proposals)\b"), read.many_cards),
    (_rule(r"\bsecrets?\b|\bleak\w*\b|\bpasswords?\b|\bcredentials? in\b"), read.secrets),
    (_rule(r"\bnot measured\b|\bunmeasured\b|\bnot checked\b"), read.not_measured),
    (_rule(r"\b(?:did|when did|have|has)\b[^?.!]{0,30}\b(?:checks?|ci|tests?)\b[^?.!]{0,30}\b(?:run|ran)\b|"
           r"\blast (?:ci )?run\b|\bchecks? (?:ran|run) today\b"), read.checks_ran),
    (_rule(r"\bwhich checks\b[^?.!]{0,20}\bfail\w*|\bfailing checks\b|"
           r"\bis (?:anything|something) (?:broken|failing)\b"),
     lambda f, p, who, q: more.reask(f, p, who, "is it healthy?")),
    (_rule(r"\bhealth\b"), lambda f, p, who, q: more.reask(f, p, who, "is it healthy?")),
    (_rule(r"\bblock\w*\b|\bstuck\b|\bholding (?:it|us|things) up\b"), read.blocking),
    (_rule(r"\b(?:what|who|anything)\b[^?.!]{0,25}\b(?:waits?|waiting|needs?)\b[^?.!]{0,12}\b(?:on |for )?(?:me|us|it|"
           r"compliance|operations|ops|developers?|product owner|business owner)\b|\bwhat (?:should|do|must) i "
           r"(?:decide|approve|work on|do here)\b|\banything for (?:me|you|compliance|it|ops|operations|"
           r"developers?)\b|\b(?:decisions?|cards?) (?:waiting|open)\b|^\W*what (?:waits|is waiting)\W*$"),
     read.waiting),
    (_rule(r"\brisk\w*\b|\bon track\b|\boff track\b|\bready to (?:release|ship)\b"), read.risks),
    (_rule(r"\b(?:parts?|folders?|repositor(?:y|ies))\b[^?.!]{0,30}\b(?:have|has|made|of|is it|are|up to date|"
           r"contain)\b|\bmade of\b|\bwhich (?:parts|folders)\b|\bpart of this\b"), more.parts),
    (_rule(r"\bposture\b"), more.posture),
    (_rule(r"\b(?:kind|type|sort) of (?:project|work|thing)\b|\bwhat (?:kind|type) is (?:it|this)\b"), more.kind),
    (_rule(r"\bboard\b|\bin progress\b|\bwork in progress\b|\bworked on\b"),
     lambda f, p, who, q: more.reask(f, p, who, "what is on the board?")),
    # "the contract" is its spec, though "contract tests" and "environment variables" are not those (M-276)
    (_rule(r"\brequirements?\b|\bspec(?:ification)?\b|\bcontracts?\b(?!\s+(?:tests?|checks?))"), more.spec),
    (_rule(r"\benvironments?\b(?!\s+variables?)|\bdev,? test,? (?:and )?prod\w*\b"),
     lambda f, p, who, q: _by_rule(more.reask(f, p, who, "what are the levels per environment?"))),
    (_rule(r"\bfindings?\b|\bissues? (?:open|found)\b"), read.findings),
    (_rule(r"\bquestions?\b[^?.!]{0,25}\b(?:open|answered|left|asked|unanswered)\b|\bopen questions\b"),
     read.questions),
    (_rule(r"\btasks?\b[^?.!]{0,30}\b(?:left|done|remain\w*|open|finished)\b|\bwhen will it be (?:done|finished|"
           r"ready)\b|\bhow far along\b|\b(?:open|remaining|unfinished) tasks?\b"), read.tasks),
    (_rule(r"\bcomplian\w*\b|\bcontrols?\b[^?.!]{0,20}\bmissing\b|\battest\w*\b"), read.compliance),
    (_rule(r"\bautomations?\b[^?.!]{0,25}\b(?:should|could|suggest\w*|add|missing)\b|\bwhat (?:should|could) (?:i|we) "
           r"automate\b"), lambda f, p, who, q: more.reask(f, p, who, "what should I automate?")),
    (_rule(r"\bautomations?\b|\bruns? (?:going|doing)\b|\bhow are (?:the )?runs\b"),
     lambda f, p, who, q: more.reask(f, p, who, "what runs by itself here?")),
    (_rule(r"\bledger\b|\baudit trail\b"), lambda f, p, who, q: more.reask(f, p, who, "is the ledger intact?")),
    (_rule(r"\bincidents?\b|\bwhat (?:broke|went wrong)\b"), lambda f, p, who, q: more.incidents(f, p, who, q)),
    (_rule(r"\bwhich machine\b|\bwhat machine\b|\bwhere (?:does|is) (?:it|the code) (?:run|live)\b"), more.origin),
    (_rule(r"\bwho (?:works|is working|worked|has worked|made changes|changed)\b|\bwho (?:is|are) on (?:it|this)\b"),
     lambda f, p, who, q: more.reask(f, p, who, "who acted here?")),
    (_rule(r"\bopen changes?\b|\bchanges? (?:open|waiting)\b|\bin the (?:open )?change\b"), read.changes),
    (_rule(r"\bin production\b|\breleases?\b|\bdeploy\w*\b|\bwhat is running here\b|\bis it live\b"),
     lambda f, p, who, q: more.reask(f, p, who, "where is this running?")),
    (_rule(r"\bwhat data\b|\bdata (?:does it|sources?)\b|\bwhich data\b|\bwhat does it read\b"),
     lambda f, p, who, q: more.reask(f, p, who, "what is connected vs needed?")),
    (_rule(r"\bknowledge graph\b|\bthe graph\b"), more.graph),
    (_rule(r"\b(?:agents?'?|its) context\b|\bcontext (?:health|window|packs?)\b|\bwhat does (?:the|an) agent see\b"),
     lambda f, p, who, q: more.reask(f, p, who, "what is the builder given?")),
    (_rule(r"\bcost\w*\b|\bspend\b|\bper month\b|\bin models\b"),
     lambda f, p, who, q: more.reask(f, p, who, "what did the agents cost")),
    (_rule(r"\bsummar\w*\b|\bfor my boss\b|\bbrief me\b|\boverview of (?:it|this)\b"), more.summary),
    (_rule(r"\w"), more.part_named),      # "what are the build runs?": one of its parts, by its label
)


def question_of(question: str) -> str:
    """The question itself: the context a card's Why? adds is left out, and the spelling is evened."""
    q = " ".join(str(question or "").rsplit("\n\nNow: ", 1)[-1].split())
    return _WHATS.sub("what's", q)


def is_state(question: str, act: bool) -> bool:
    """Whether the words ask how something stands (not to act, not where a thing is in the cockpit)."""
    from kernel.ask_do import ASKING
    from kernel.ask_state import PLACE

    q = question_of(question)
    if (act and READ.match(q) is None) or not q or q.startswith("[UI focus") or PLACE.search(q):
        return False      # "show me the incidents" reads, though "show" is a request: the records answer it
    return q.endswith("?") or ASKING.match(q) is not None or READ.match(q) is not None or _bare_topic(q)


def _by_rule(got: dict[str, Any] | None) -> dict[str, Any] | None:
    """An answerer's state answer, read from the records by rule (enforcement's says "map" for its own view)."""
    return got if not got or got.get("no_record") else got | {"by": "rule"}


def _bare_topic(q: str) -> bool:
    """"open tasks", "environments", "the contract": a short phrase naming a topic the records hold is a state
    question too, unless it is a view's or a control's own name (the map's)."""
    if len(q.split()) > BARE_WORDS or _is_label(q):
        return False
    return any(pattern.search(q) for pattern, _ in PROJECT[:-1])     # never by the catch-all alone


def _is_label(q: str) -> bool:
    from kernel.assistant_rules import ui_map

    said = q.strip(" ?.!").lower()
    m = ui_map()
    return any(str(x.get("label") or "").lower() == said for x in [*m["views"], *m["controls"]])


def defines(question: str) -> bool:
    """Whether it asks what a thing in the cockpit is, which the map's description answers."""
    q = question_of(question)
    if RECORD_ID.search(q) is not None:
        return False
    return DEFINE.match(q) is not None or _names_a_view(q)


def _names_a_view(q: str) -> bool:
    """"What is Spec & contract?": what a view is, by its whole label after "what is"."""
    from kernel.assistant_rules import ui_map

    said = WHAT_IS.match(q)
    name = said.group(1).strip().lower() if said else ""
    return bool(name) and any(v["label"].lower() == name for v in ui_map()["views"])


def answer(factory: Any, question: str, project: Any, persona: str | None, act: bool) -> dict[str, Any] | None:
    """The answer from the records, or None when the question is not a state question or no record holds it."""
    from kernel.learn import FACTORY_PID

    persona = persona or "developer"
    if factory is None or more.AGAIN.get() or not is_state(question, act) or defines(question):
        return None
    q = question_of(question)
    if project is None or project.pid == FACTORY_PID:
        return across.answer(factory, project, persona, q)
    for pattern, handle in PROJECT:
        got = handle(factory, project, persona, q) if pattern.search(q) else None
        if got is not None:
            return got
    return None


CAN = ("how it stands, its risks and what blocks it, what waits on you, its parts, checks and secret scan, its "
       "findings, tests and CI, commits, spec, incidents, automations and cost")
CAN_ACROSS = ("which project needs what, what waits on you, open incidents, archived projects, releases, the ledgers, "
              "automation runs, machines and cost")


def no_hit(factory: Any, question: str, project: Any, persona: str | None, act: bool,
           near: dict[str, Any] | None) -> dict[str, Any]:
    """Nothing on the map answers it: in a project, or for a state question with the factory, what Rihma can answer
    and the next step; else what Rihma can answer across projects, the nearest real step and questions to try
    (kernel/ask_clueless.py, FR-ASK1-AC-40): never a dead end."""
    if project is not None or (factory is not None and is_state(question, act)):
        return nothing(factory, project, persona or "developer", near)
    from kernel import ask_clueless

    return ask_clueless.answer(factory, question, persona, near)


def nothing(factory: Any, project: Any, persona: str, near: dict[str, Any] | None = None) -> dict[str, Any]:
    """No record answers it: said plainly, with what Rihma can answer here and the nearest real next step; a view the
    words named is offered as Take me there, never described as the answer."""
    from kernel.learn import FACTORY_PID

    if project is None or project.pid == FACTORY_PID:
        return across.nothing(factory, project, persona, CAN_ACROSS)
    from kernel.assistant_status import status_answer

    out = status_answer(project)
    there = f" The {near['label']} view has more: Take me there." if near and near.get("kind") == "view" else ""
    return out | {"answer": "I have no record that answers that directly. I can answer from "
                            f"{_title(project)}'s records: {CAN}. Where it stands: {out['answer']}{there}",
                  "by": "rule", "no_record": True}


def _title(project: Any) -> str:
    return str(project.meta.get("title") or project.pid)


# A factory-wide view, and the same view of one project: inside a project, Take me there opens the project's own.
PROJECT_VIEW = {"data_all": "itdata", "graph_all": "graph", "incidents_all": "incidents",
                "automations_all": "automations", "health_all": "checks", "insights_all": "insights",
                "review_all": "review", "agents_all": "agents",
                "agentops_all": "agentops", "inbox_all": "inbox", "connections": "itdata", "decide": "triage"}


def in_scope(hits: list[dict[str, Any]], project: Any, views: dict[str, Any]) -> list[dict[str, Any]]:
    """The map's hits with a factory-wide view swapped for the open project's own, when it has one."""
    from kernel.learn import FACTORY_PID

    if project is None or project.pid == FACTORY_PID:
        return hits
    out = []
    for h in hits:
        own = PROJECT_VIEW.get(h["id"]) if h.get("kind") == "view" else None
        out.append({"kind": "view", **views[own]} if own in views else h)
    return out
