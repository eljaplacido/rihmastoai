"""Ask Rihma about agent reviews and audits, and the brief's test command, by rule (FR-ARV1, FR-ARV2, FR-BTC1).

- "have codex on build-server audit the payment flow", "hand the security audit of the API to codex", "start an
  independent security review of the API": a proposal to start the review (``agent_review_start``), ahead of the plain
  ask (``ask_do``'s "have/ask …") and the plain hand-off (``ask_do_verbs``' "hand … to codex");
- "C-0012 is an audit, not a defect", "file C-0012 as a review": ``agent_review_from_change``;
- "where are the agent reviews?", "my reviews": counts by state and the next step for the most urgent one;
- "what did RW-0001 find?": the headline, the top findings with their evidence, and a proposal to accept the critical
  and high ones as proposed; "accept F1 and F3 of RW-0001" (``as a defect on FR-4``), "dismiss F2 of RW-0001 because
  …", "withdraw RW-0001", "the findings report for RW-0001: …", "file AK-0007's answer as the report of RW-0001";
- "which test command does the brief give?": the command and where it comes from (kernel/brief_tests.py).

It answers only what it claims: a review word with a named agent, "independent", or an RW-/C- id. "Audit this
project" (Gnomon's audits), "run the optimise audit", "mark the review done" (the Review page) and "context audit"
stay with their own answerers. It writes nothing: every proposal is confirmed by a person through the same signed
route a click calls (cockpit/static/agentreview_proposals.js).
"""

from __future__ import annotations

import re
from typing import Any

from kernel import agent_review as ar
from kernel import agent_review_findings as arf
from kernel import machines
from kernel.asks_chat import _project_of as _here  # a project, never Rihmasto's own
from kernel.handoff_chat import AGENT_NAMES

WORD = re.compile(r"\b(audit|review|inspect|assess)\w*\b", re.I)
NOT_OURS = re.compile(r"\b(optimi[sz]e|gnomon|context|security posture) audit\b|\brun the\b.*\baudit\b"
                      r"|\bmark the review\b|\bsince i last looked\b|\baudit (this|the) project\b", re.I)
RW = re.compile(r"\bRW-\d{4,6}\b", re.I)
CARD = re.compile(r"\b(C-\d{1,6})\b", re.I)
REFILE = re.compile(r"\b(audit|review)\b.*\bnot an? (defect|bug|change)\b|\bfile\b.*\bas an? (agent )?(review|audit)\b"
                    r"|\b(audit|review) instead\b", re.I)
WHERE = re.compile(r"\bagent reviews?\b|\breviews? (by|from) (an )?agents?\b|\baudits? by an agent\b|\bmy reviews\b",
                   re.I)
FIND = re.compile(r"\bwhat did\b.*\bfind\b|\bfindings (of|from|in)\b|\bwhat came back\b", re.I)
ACCEPT = re.compile(r"\baccept\b(?P<ids>(?:\s*(?:,|and)?\s*F\d{1,3})+)", re.I)
DISMISS = re.compile(r"\bdismiss\b(?P<ids>(?:\s*(?:,|and)?\s*F\d{1,3})+).*?\b(?:because|as|since)\b\s*(?P<why>.+)$",
                     re.I | re.S)
WITHDRAW = re.compile(r"\b(withdraw|cancel|drop)\b", re.I)
REPORT = re.compile(r"\bfindings report (for|of)\s+RW-\d{4,6}\s*:\s*(?P<text>.+)$", re.I | re.S)
FROM_ASK = re.compile(r"\b(AK-\d{4,6})'?s? answer\b.*\b(report|findings)\b", re.I)
TESTS = re.compile(r"\b(which|what) test command\b.*\bbrief\b|\bhow will the agent run the tests\b"
                   r"|\bbrief'?s? test command\b", re.I)
CLASS_WORDS = {"defect": "defect", "bug": "defect", "change request": "change_request",
               "new requirement": "new_requirement", "infra change": "infra_change",
               "infrastructure change": "infra_change", "question": "question"}
AS_CLASS = re.compile(r"\bas an? (?P<cls>defect|bug|change request|new requirement|infra change|infrastructure change"
                      r"|question)(?:\s+on\s+(?P<req>(?:FR|R|NFR)-[\w-]+))?", re.I)
SPECIFIC = {key for word, key in AGENT_NAMES if key != "generic"}
ASKING = re.compile(r"^\W*(what|which|did|does|do|is|are|was|were|when|where|who|why|how|has|have you)\b", re.I)


def _out(answer: str, *, propose: list[dict[str, Any]] | None = None, nav: dict[str, Any] | None = None
         ) -> dict[str, Any]:
    return {"answer": answer, "steps": [], "navigate": nav, "propose": propose or [], "dropped": [], "sources": [],
            "by": "rule", "matches": ["agent_reviews"]}




def _nav(project: Any, control: str = "agent_reviews_list") -> dict[str, Any]:
    return {"route": f"#/p/{project.pid}/agent_reviews", "control": control}


def _prop(action: str, why: str, project: Any, persona: str, **args: Any) -> dict[str, Any]:
    return {"action": action, "why": why, "persona": persona, "project": project.pid, "args": args}


def _agent(q: str, factory: Any) -> str | None:
    low = q.lower()
    found = next((key for word, key in AGENT_NAMES if key in SPECIFIC and re.search(rf"\b{re.escape(word)}\b", low)),
                 None)
    if found:
        return found
    named = {a for m in machines.listed(factory) for a in m.get("agents") or []}
    return next((a for a in sorted(named, key=len, reverse=True) if re.search(rf"\b{re.escape(a)}\b", low)), None)


def _machine(q: str, factory: Any, agent: str | None) -> tuple[str | None, str | None]:
    """(the machine named "on" it, the unknown word when "<agent> on <word>" names no machine)."""
    words = [w for w, k in AGENT_NAMES if k == agent] + ([agent] if agent else [])
    for w in words:
        near = re.search(rf"\b{re.escape(w)}\s+on\s+(?:the\s+)?(?P<m>[a-z0-9][\w.-]*)", q, re.I)
        if near:
            found = machines.resolve(factory, near.group("m"))
            return (found["name"], None) if found else (None, near.group("m").lower())
    for m in re.finditer(r"\bon\s+(?:the\s+)?(?P<m>[a-z0-9][\w.-]*)", q, re.I):
        found = machines.resolve(factory, m.group("m"))
        if found:
            return found["name"], None
    return None, None


def _what(q: str, agent: str | None, machine: str | None) -> str:
    text = re.sub(r"^\W*(please\s+)?(have|ask|tell|get|let|hand|give|start)\s+", "", q.strip(), flags=re.I)
    for word in [w for w, key in AGENT_NAMES if key == agent] + ([agent] if agent else []):
        text = re.sub(rf"\b(to\s+)?{re.escape(word)}\b", "", text, flags=re.I)
    if machine:
        text = re.sub(rf"\bon\s+(the\s+)?{re.escape(machine)}\b", "", text, flags=re.I)
    return " ".join(text.split()).strip(" ,.?!") or q.strip()


def _start(factory: Any, project: Any, q: str, persona: str) -> dict[str, Any] | None:
    agent = _agent(q, factory)
    if ASKING.search(q) or (agent is None and not re.search(r"\bindependent\b", q, re.I)):
        return None
    here = _here(project)
    if here is None:
        return _out("Open the project to review, then ask again: an agent review lives in its project.",
                    nav={"route": "#/projects", "control": None})
    machine, unknown = _machine(q, factory, agent)
    if unknown:
        names = ", ".join(m["name"] for m in machines.listed(factory)) or "none yet"
        return _out(f"There is no machine {unknown!r}: your machines are {names}. Add it in Settings > Machines "
                    "first, then ask again.", nav={"route": "#/settings", "control": "machines_page"})
    to = agent or "generic"
    who = agent or "a coding agent"
    text = _what(q, agent, machine)
    reqs = sorted({str(arf.requirement(r)) for r in re.findall(r"\b(?:FR|R|NFR)-[\w-]+", q, re.I)})
    where = f" on {machine}" if machine else ""
    return _out(f"I'll hand an agent review to {who}{where}: \"{text}\". It breaks no requirement; its findings come "
                "back ranked, and you choose which become changes. Confirm it, signed with your name.",
                propose=[_prop("agent_review_start", f"Start an agent review by {who}{where}.", here, persona,
                               to=to, machine=machine, text=text, requirements=reqs)],
                nav=_nav(here, "agent_review_start"))


def _refile(project: Any, q: str, persona: str) -> dict[str, Any] | None:
    from kernel.canon import Canon

    m = CARD.search(q)
    here = _here(project)
    if not m or here is None or not REFILE.search(q):
        return None
    cid = m.group(1).upper()
    try:
        card = Canon(here).get_card(cid)
    except (KeyError, ValueError, OSError):
        return _out(f"{here.pid} has no card {cid}.", nav=_nav(here))
    if card["kind"] != "change" or card["state"] != "open" or card.get("decision"):
        return _out(f"{cid} is {card['state']}: it is decided, and its decision stands.", nav=_nav(here))
    by = (card.get("payload") or {}).get("person") or "its submitter"
    who = f"{by}, or a business or product owner"
    return _out(f"I'll file {cid} as an agent review: its words carry over, the card is withdrawn with why, and its "
                f"which-requirement question goes with it. {who.capitalize()} may do this; confirm it, signed.",
                propose=[_prop("agent_review_from_change", f"File {cid} as an agent review.", here, persona,
                               card=cid, to="generic")], nav=_nav(here, "agent_review_from_change"))


def _next_step(r: dict[str, Any]) -> str:
    hd = r.get("handoff") or {}
    if r["state"] == "answered":
        return f"{r['id']}: {r['to']} answered on {r['ask']}: file it as the findings report"
    if r["state"] == "reported":
        rep = r.get("report") or {}
        return f"{r['id']}: {rep.get('headline')}; {rep.get('undecided')} wait for you to accept or dismiss"
    if hd.get("stale"):
        return (f"{r['id']} was handed to {r['to']} and nothing came back: copy it again, make a reply link, or test "
                "the connection")
    if r["state"] == "asked":
        return f"{r['id']} waits to be handed to {r['to']}: hand it off, or make a reply link for an agent elsewhere"
    return f"{r['id']}: {r['waits_for']}"


URGENT = ("answered", "reported", "handed", "asked", "working")


def _where(factory: Any, project: Any) -> dict[str, Any]:
    here = _here(project)
    if here is None:
        rows = ar.waiting(factory)
        said = ("No agent review waits on you." if not rows else
                f"{len(rows)} agent review(s) wait on you: " + "; ".join(f"{r['project_title']}: {_next_step(r)}"
                                                                         for r in rows[:4]) + ".")
        return _out(said, nav={"route": "#/projects", "control": None})
    rows = ar.listed(here)
    if not rows:
        return _out("No review or audit has been handed to an agent in this project yet. Say what to review and which "
                    "agent does it (\"have codex audit the payment flow\"), or start one in Agent reviews.",
                    nav=_nav(here, "agent_review_start"))
    counts = ", ".join(f"{n} {s}" for s, n in ((s, sum(1 for r in rows if r["state"] == s)) for s in ar.STATES) if n)
    first = min(rows, key=lambda r: (URGENT.index(r["state"]) if r["state"] in URGENT else 9,
                                     not (r.get("handoff") or {}).get("stale"), r["at"]))
    return _out(f"Agent reviews here: {counts}. Next: {_next_step(first)}.", nav=_nav(here))


def _review(project: Any, q: str) -> dict[str, Any] | None:
    """The review a question names (RW-n), else the newest one with a report."""
    m = RW.search(q)
    if m:
        try:
            return ar.get(project, m.group(0).upper())
        except ar.AgentReviewRefused:
            return None
    return next((r for r in ar.listed(project) if r.get("report")), None)


def _top(f: dict[str, Any]) -> str:
    seen = "; ".join(f"{e['text']} {e['verdict']}" for e in f["evidence"][:2])
    return f"{f['id']} ({f['severity']}) {f['title']}" + (f": {seen}" if seen else "")


def _accept_high(project: Any, r: dict[str, Any], persona: str) -> list[dict[str, Any]]:
    """The proposal to accept the undecided critical and high findings as proposed, or none."""
    high = [f for f in r["report"]["findings"] if f["severity"] in ("critical", "high") and not f["decision"]]
    if not high:
        return []
    return [_prop("agent_review_accept", f"Accept the critical and high findings of {r['id']} as proposed.", project,
                  persona, review=r["id"], report=r["report"]["sha256"][:12], findings=[f["id"] for f in high],
                  classes={f["id"]: f["proposed"]["class"] for f in high},
                  requirements={f["id"]: f["proposed"]["requirement"] for f in high
                                if f["proposed"].get("requirement")})]


def _not_found(project: Any, q: str) -> dict[str, Any] | None:
    named = RW.search(q)
    if not named and not ar.listed(project):
        return None
    return _out(f"{project.pid} has no agent review {named.group(0).upper()}." if named else
                "No agent review has a findings report yet.", nav=_nav(project))


def _found(project: Any, q: str, persona: str) -> dict[str, Any] | None:
    r = _review(project, q)
    if r is None:
        return _not_found(project, q)
    if not r.get("report"):
        return _out(f"{r['id']} has no findings report yet: it waits for {r['waits_for']}.", nav=_nav(project))
    rep = r["report"]
    top = [_top(f) for f in rep["findings"][:5]]
    props = _accept_high(project, r, persona)
    return _out(f"{r['id']} found {rep['headline']}. " + ("; ".join(top) + ". " if top else "")
                + f"{rep['undecided']} wait for a decision.", propose=props, nav=_nav(project, "agent_review_findings"))


def _ids(text: str) -> list[str]:
    return [x.upper() for x in re.findall(r"\bF\d{1,3}\b", text, re.I)]


def _chosen(q: str, ids: list[str], by: dict[str, Any]) -> tuple[dict[str, str], dict[str, Any]]:
    """Each named finding's class and requirement: what the question says ("as a defect on FR-2"), else as proposed."""
    said = AS_CLASS.search(q)
    cls = CLASS_WORDS.get(said.group("cls").lower()) if said else None
    req = said.group("req").upper() if said and said.group("req") else None
    known = [i for i in ids if i in by]
    return ({i: cls or by[i]["proposed"]["class"] for i in known},
            {i: req or by[i]["proposed"].get("requirement") for i in known})


def _accept(project: Any, q: str, persona: str) -> dict[str, Any] | None:
    m = ACCEPT.search(q)
    r = _review(project, q) if m else None
    if not m or r is None or not r.get("report"):
        return None
    classes, reqs = _chosen(q, _ids(m.group("ids")), {f["id"]: f for f in r["report"]["findings"]})
    lines = [f"{i} becomes a {classes[i].replace('_', ' ')}" + (f" on {reqs[i]}" if reqs.get(i) else "")
             for i in classes]
    return _out(f"I'll accept {', '.join(classes)} of {r['id']}: " + "; ".join(lines) + ". Each becomes a change card "
                "that follows the usual decisions. Confirm it, signed.",
                propose=[_prop("agent_review_accept", f"Accept {', '.join(classes)} of {r['id']}.", project, persona,
                               review=r["id"], report=r["report"]["sha256"][:12], findings=list(classes),
                               classes=classes, requirements={k: v for k, v in reqs.items() if v})],
                nav=_nav(project, "agent_review_accept"))


def _dismiss(project: Any, q: str, persona: str) -> dict[str, Any] | None:
    from kernel.agent_review_accept import DISMISSERS_HIGH

    m = DISMISS.search(q)
    r = _review(project, q) if m else None
    if not m or r is None or not r.get("report"):
        return None
    ids = [i for i in _ids(m.group("ids")) if i in {f["id"] for f in r["report"]["findings"]}]
    high = [f["id"] for f in r["report"]["findings"] if f["id"] in ids and f["severity"] in ("critical", "high")]
    if high and persona not in DISMISSERS_HIGH:
        who = ", ".join(d.replace("_", " ") for d in DISMISSERS_HIGH)
        return _out(f"{', '.join(high)} of {r['id']} is critical or high: a {who} dismisses it.", nav=_nav(project))
    why = m.group("why").strip(" .")
    return _out(f"I'll dismiss {', '.join(ids)} of {r['id']} because {why}. The reason stays with the review. "
                "Confirm it, signed.", propose=[_prop("agent_review_dismiss", f"Dismiss {', '.join(ids)}.", project,
                                                      persona, review=r["id"], report=r["report"]["sha256"][:12],
                                                      findings=ids, reason=why)],
                nav=_nav(project, "agent_review_dismiss"))


def _withdraw(project: Any, q: str, persona: str) -> dict[str, Any] | None:
    m = RW.search(q)
    if not m or not WITHDRAW.search(q):
        return None
    rid = m.group(0).upper()
    return _out(f"I'll withdraw {rid}; its ask is withdrawn too, and it takes no report. Confirm it, signed.",
                propose=[_prop("agent_review_withdraw", f"Withdraw {rid}.", project, persona, review=rid)],
                nav=_nav(project, "agent_review_withdraw"))


def _report(project: Any, q: str, persona: str, raw: str = "") -> dict[str, Any] | None:
    """File a pasted report, its lines kept: ``raw`` is the question as asked (``q`` has its whitespace joined)."""
    m, a = REPORT.search(raw or q), FROM_ASK.search(q)
    rid = RW.search(q)
    if not rid or not (m or a):
        return None
    rid_s = rid.group(0).upper()
    if a and not m:
        return _out(f"I'll file {a.group(1).upper()}'s answer as the findings report of {rid_s}. Confirm it, signed.",
                    propose=[_prop("agent_review_report", f"File the answer as {rid_s}'s report.", project, persona,
                                   review=rid_s, from_ask=True)], nav=_nav(project, "agent_review_report"))
    text = m.group("text").strip()[:8000]
    parsed = arf.parse(text)
    return _out(f"Filed, it gives {arf.headline(parsed['findings'])}"
                + (" (no findings could be read: it can still be filed whole)" if parsed["unstructured"] else "")
                + ". Confirm it, signed.", propose=[_prop("agent_review_report", f"File the report of {rid_s}.",
                                                          project, persona, review=rid_s, text=text)],
                nav=_nav(project, "agent_review_report"))


def _tests(project: Any) -> dict[str, Any] | None:
    from kernel import brief_tests

    here = _here(project)
    if here is None:
        return _out("Open a project, then ask again: the brief's test command is the project's own.",
                    nav={"route": "#/projects", "control": None})
    s = brief_tests.said(here)
    src = {"ci": "from the project's CI workflow", "earlier": "the brief's earlier rule: no CI or mapping states one"}
    how = src.get(s["source"], "mapped by a person in the test-runner record")
    return _out(f"The brief gives: {s['words']} ({how}).", nav={"route": f"#/p/{here.pid}/overview",
                                                                 "control": "handoff"})


def _in_project(here: Any, q: str, persona: str, raw: str) -> dict[str, Any] | None:
    """The rules that act on a review or card in this project, in order."""
    if RW.search(q):
        out = _report(here, q, persona, raw)
        for rule in (_accept, _dismiss, _withdraw):
            out = out or rule(here, q, persona)
        if out:
            return out
    if FIND.search(q) and (RW.search(q) or re.search(r"\breview\b", q, re.I)):
        return _found(here, q, persona)
    if CARD.search(q) and REFILE.search(q):
        return _refile(here, q, persona)
    return None


def _about_review(factory: Any, project: Any, q: str, persona: str, raw: str) -> dict[str, Any] | None:
    here = _here(project)
    out = _in_project(here, q, persona, raw) if here is not None else None
    if out:
        return out
    if WHERE.search(q) and not ACCEPT.search(q):
        return _where(factory, project)
    if here is not None and (ACCEPT.search(q) or DISMISS.search(q)) and ar.listed(here):
        return _accept(here, q, persona) or _dismiss(here, q, persona)
    return _start(factory, project, q, persona) if WORD.search(q) else None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = " ".join(str(question or "").split())
    if not q or NOT_OURS.search(q):
        return None
    if TESTS.search(q):
        return _tests(project)
    if not (WORD.search(q) or RW.search(q) or ACCEPT.search(q) or DISMISS.search(q) or WHERE.search(q)):
        return None
    return _about_review(factory, project, q, persona, str(question))


__all__ = ["answer"]
