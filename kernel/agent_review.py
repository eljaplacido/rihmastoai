"""Agent reviews and audits as their own kind of work (FR-ARV1, FR-ARV2): asked, handed to an agent, reported, settled.

An independent review or audit an agent does is not a change: it breaks no requirement, and its deliverable is a
findings report. A person starts one (``start``): what to review, the agent (on this or another machine, from the
platform-wide list of kernel/machines.py) and optionally the requirements in scope. It is kept as ``RW-0001`` in the
project's ``agent_reviews.json`` and delivered as an ask (kernel/asks.py): a question in the project's agent channel
that an agent here reads over MCP, an agent elsewhere through a one-use reply link, or a person copies. The hand-off
brief (kernel/agent_bridge.py, change ``RW-0001``) says it is read-only, gives the findings format, the project's own
test command and how to deliver. Rihmasto itself reaches no other machine for a review.

Where a review stands is read on every read, never stored: withdrawn, settled, reported, answered (its ask was
answered and no report is filed yet), expired, working, handed or asked. Reading runs no git and writes nothing.

The report comes back over MCP (``rihma_review_report``), from the ask's answer (one signed click), or pasted. It is
parsed and its evidence checked once, from the text as it came, in memory (kernel/agent_review_findings.py), then kept
with secrets masked (never the raw text) in ``agent_reviews/RW-0001.json`` with its sha256. A change card filed for
a review by mistake becomes one (``from_change``), and its "Which requirement does this defect break?" question is
withdrawn with it. Every write is signed by a named person; the ledger holds ids, counts and hashes, never words.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import agent_channel as ch
from kernel import agent_review_findings as arf
from kernel import asks, machines
from kernel.canon import CARD_DECIDERS, DecisionRefused
from kernel.people import PERSONAS
from kernel.redteam.masking import mask
from kernel.store import read_json, updating_json

FILE = "agent_reviews.json"
FOLDER = "agent_reviews"
STATES = ("asked", "handed", "working", "answered", "reported", "settled", "withdrawn", "expired")
OPEN = ("asked", "handed", "working", "answered")
MAX_OPEN = 20
MAX_REPORT = 60_000
KEEP_REPORTS = 5
TEXT_LIMIT = 4000
ID = re.compile(r"RW-\d{4,6}\Z")
STARTERS = PERSONAS
DECIDERS = CARD_DECIDERS["change"]
REVIEW_WORDS = re.compile(r"\b(audit|review|inspect|assess)\w*\b.*\b(of|on|for)\b|\bsecurity review\b|\bcode review\b"
                          r"|\bindependent (review|audit)\b", re.I)
NOT_REVIEW = re.compile(r"\b(optimi[sz]e|gnomon|context) audit\b|\brun the\b.*\baudit\b", re.I)


class AgentReviewRefused(ValueError):
    """A review, or a change to one, that is not taken, with the reason (400)."""


class ReviewUnknown(AgentReviewRefused):
    """No such review or card in the project (404)."""


class ReviewConflict(AgentReviewRefused):
    """It is settled otherwise: withdrawn, decided, or a newer report came back (409)."""


_signed = asks._signed       # a write is signed by a named person and a persona, as an ask is


def _rows(project: Any) -> list[dict[str, Any]]:
    return read_json(project.path(FILE), {"reviews": []}).get("reviews") or []


def _detail_path(project: Any, rid: str) -> Any:
    return project.path(FOLDER, f"{rid}.json")


def _detail(project: Any, rid: str) -> dict[str, Any]:
    return read_json(_detail_path(project, rid), {"reports": [], "decisions": {}}) or {"reports": [], "decisions": {}}


def _row(project: Any, rid: str) -> dict[str, Any]:
    key = str(rid or "").strip().upper()
    row = next((r for r in _rows(project) if r["id"] == key), None) if ID.match(key) else None
    if row is None:
        raise ReviewUnknown(f"{project.pid} has no agent review {rid!r}")
    return row


def looks_like_review(text: str) -> bool:
    """Words that ask for a review or an audit of something, never a Gnomon, optimise or context audit."""
    t = str(text or "")
    return bool(REVIEW_WORDS.search(t)) and not NOT_REVIEW.search(t)


# -- reading -----------------------------------------------------------------------------------------------------

def _handed_ids(project: Any) -> set[str]:
    return {str(((r.get("event") or {}).get("payload") or {}).get("change") or "")
            for r in project.ledger().of_kind("agent_handoff")}


def _handoffs(project: Any) -> dict[str, dict[str, Any]]:
    from kernel import handoff_state

    out: dict[str, dict[str, Any]] = {}
    for h in handoff_state.states(project):          # newest first: the newest hand-off of each review
        if str(h.get("task") or "").startswith("RW-"):
            out.setdefault(h["task"], h)
    return out


def _settled(report: dict[str, Any] | None, decisions: dict[str, Any]) -> bool:
    if not report:
        return False
    sha = report["sha256"][:12]
    if f"{sha}:ALL" in decisions:
        return True
    return bool(report.get("findings")) and all(f"{sha}:{f['id']}" in decisions for f in report["findings"])


def state_of(project: Any, row: dict[str, Any], *, ask: dict[str, Any] | None = None,
             handoff: dict[str, Any] | None = None, report: dict[str, Any] | None = None,
             decisions: dict[str, Any] | None = None, handed: bool = False) -> str:
    """Where a review stands, derived from its ask, its hand-off, its reports and their decisions."""
    said = (ask or {}).get("state")
    if row.get("withdrawn") or (said == "withdrawn" and not report):
        return "withdrawn"
    if report:
        return "settled" if _settled(report, decisions or {}) else "reported"
    if said in ("answered", "expired"):
        return str(said)
    if handoff and handoff.get("current") in ("picked_up", "working", "answered"):
        return "working"
    return "handed" if handoff or handed or said == "delivered" else "asked"


def _ask_of(asked: dict[str, dict[str, Any]], row: dict[str, Any]) -> dict[str, Any] | None:
    return asked.get(str(row.get("ask") or ""))


def _report_view(report: dict[str, Any] | None, decisions: dict[str, Any], live: set[str]) -> dict[str, Any] | None:
    if not report:
        return None
    sha = report["sha256"][:12]
    rows = []
    for f in arf.ranked(report.get("findings") or []):
        rows.append(f | {"proposed": arf.proposed(f, live, live), "decision": decisions.get(f"{sha}:{f['id']}")})
    return {k: report.get(k) for k in ("sha256", "at", "via", "by", "agent", "harness", "chars", "text", "revision",
                                       "checked_at", "which", "unstructured", "more")} | {
        "findings": rows, "headline": arf.headline(report.get("findings") or []),
        "whole": decisions.get(f"{sha}:ALL"),
        "undecided": sum(1 for f in rows if not f["decision"])}


def live_requirements(project: Any) -> set[str]:
    """The requirements a finding or a scope may name: the spec's live ones and the contract's."""
    spec = project.read("spec.json", {}) or {}
    contract = project.read("contract.json", {}) or {}
    return ({str(r["id"]) for r in spec.get("requirements") or [] if r.get("provenance") != "withdrawn"}
            | {str(r["id"]) for r in contract.get("requirements") or []})


def _view(project: Any, row: dict[str, Any], ctx: dict[str, Any]) -> dict[str, Any]:
    detail = _detail(project, row["id"])
    report = (detail.get("reports") or [None])[-1]
    decisions = detail.get("decisions") or {}
    ask = _ask_of(ctx["asks"], row)
    hd = ctx["handoffs"].get(row["id"])
    state = state_of(project, row, ask=ask, handoff=hd, report=report, decisions=decisions,
                     handed=row["id"] in ctx["handed"])
    answer = (ask or {}).get("answer")
    return dict(row) | {
        "state": state, "handoff": hd, "ask_state": (ask or {}).get("state"),
        "link": (ask or {}).get("link"), "expires": (ask or {}).get("expires"),
        "answer": ({"id": answer["id"], "at": answer["at"], "via": answer["via"], "text": mask(answer["text"])[:600]}
                   if answer else None),
        "report": _report_view(report, decisions, ctx["live"]), "reports": len(detail.get("reports") or []),
        "waits_for": WAITS.get(state, "")}


WAITS = {"asked": "the agent to pick it up: hand it off, or make a reply link for an agent elsewhere",
         "handed": "the agent to start: nothing came back yet", "working": "the agent's findings report",
         "answered": "a person to file the agent's answer as the findings report",
         "reported": "a person to accept or dismiss each finding", "settled": "nothing: every finding is decided",
         "withdrawn": "nothing: it was withdrawn", "expired": "a new review: its ask expired"}


def _context(project: Any) -> dict[str, Any]:
    return {"asks": {a["id"]: a for a in asks.listed(project)}, "handoffs": _handoffs(project),
            "handed": _handed_ids(project), "live": live_requirements(project)}


def listed(project: Any, *, state: str | None = None) -> list[dict[str, Any]]:
    """The project's reviews, newest first, each with its state, ask, hand-off and latest report."""
    rows = _rows(project)
    if not rows:
        return []
    ctx = _context(project)
    out = [_view(project, r, ctx) for r in rows]
    return sorted([r for r in out if state is None or r["state"] == state], key=lambda r: r["at"], reverse=True)


def get(project: Any, rid: str) -> dict[str, Any]:
    row = _row(project, rid)
    return _view(project, row, _context(project))


def waiting(factory: Any) -> list[dict[str, Any]]:
    """Across projects: reviews reported and not settled, answered and not filed, or handed and stale; oldest first."""
    from kernel.learn import FACTORY_PID

    out = []
    for p in factory.projects():
        if p.pid == FACTORY_PID:
            continue
        for r in listed(p):
            if r["state"] in ("reported", "answered") or (r.get("handoff") or {}).get("stale"):
                out.append(r | {"project": p.pid, "project_title": p.meta.get("title") or p.pid})
    return sorted(out, key=lambda r: r["at"])


def reports(project: Any, rid: str) -> list[dict[str, Any]]:
    """The filed reports, newest first (older ones keep their sha256, time and way only)."""
    _row(project, rid)
    return list(reversed(_detail(project, rid.upper()).get("reports") or []))


def latest_report(project: Any, rid: str) -> dict[str, Any] | None:
    got = reports(project, rid)
    return got[0] if got else None


def scope(project: Any, rid: str) -> dict[str, Any]:
    """The brief's "change" for a review (kernel/agent_bridge.py ``_change``)."""
    try:
        row = _row(project, rid)
    except ReviewUnknown:
        raise ValueError(f"No agent review {str(rid).upper()} in this project: give the id of one in Agent reviews, "
                         "or leave Change empty") from None
    return {"id": row["id"], "kind": "review", "title": row["title"], "state": "review", "verdict": None,
            "deciders": [], "text": row["text"], "requirements": list(row.get("requirements") or []),
            "to": row["to"], "machine": row.get("machine"), "ask": row.get("ask"), "message": row.get("message")}


def done_step(project: Any, rid: str) -> dict[str, Any] | None:
    """The hand-off's "done" step once a findings report is filed (kernel/handoff_state.py ``_done``)."""
    try:
        got = latest_report(project, rid)
    except AgentReviewRefused:
        return None
    if not got:
        return None
    return {"at": got["at"], "evidence": f"findings report {got['sha256'][:12]} filed ({got['via']})"}


# -- starting ----------------------------------------------------------------------------------------------------

def _words(text: Any) -> str:
    words = str(text or "").strip()
    if not words:
        raise AgentReviewRefused("say what to review or audit")
    if len(words) > TEXT_LIMIT:
        raise AgentReviewRefused(f"what to review is at most {TEXT_LIMIT} characters")
    return mask(words)


def _requirements(project: Any, wanted: Any) -> list[str]:
    if isinstance(wanted, str):
        wanted = re.split(r"[,\s]+", wanted)
    ids = [str(r).strip().upper() for r in (wanted or []) if str(r).strip()]
    live = live_requirements(project)
    unknown = [r for r in ids if arf.requirement(r) not in live]
    if unknown:
        named = ", ".join(sorted(live)[:12]) or "none yet"
        raise AgentReviewRefused(f"no live requirement {', '.join(unknown)}: this project's are {named}")
    return list(dict.fromkeys(str(arf.requirement(r)) for r in ids))


def _checked_start(project: Any, text: Any, to: Any, machine: Any, requirements: Any, days: Any
                   ) -> tuple[str, str, str | None, list[str]]:
    words = _words(text)
    agent = str(to or "").strip().lower()
    if not ch.NAME.match(agent):
        raise AgentReviewRefused("a review is handed to a named agent (claude-code, codex, cursor, or a name you give)")
    place = None
    if machine:
        m = machines.get(project.factory, str(machine))
        if m is None:
            raise AgentReviewRefused(f"there is no machine {machine!r}: add it in Settings > Machines first")
        place = m["name"]
    reqs = _requirements(project, requirements)
    if days is not None and (isinstance(days, bool) or not 1 <= int(days) <= asks.MAX_DAYS):
        raise AgentReviewRefused(f"a review's ask stays open 1 to {asks.MAX_DAYS} days")
    if sum(1 for r in listed(project) if r["state"] in OPEN) >= MAX_OPEN:
        raise AgentReviewRefused(f"{project.pid} already has {MAX_OPEN} open reviews: settle some first")
    if sum(1 for a in asks.listed(project) if a["state"] in ("open", "delivered")) >= asks.MAX_OPEN:
        raise AgentReviewRefused(f"{project.pid} already has {asks.MAX_OPEN} asks waiting (each review holds one): "
                                 "settle some asks or reviews first")
    return words, agent, place, reqs


def start(project: Any, *, text: str, to: str, machine: str | None = None, requirements: Any = (),
          days: int | None = None, person: str, persona: str, from_change: str | None = None) -> dict[str, Any]:
    """Start a review, signed: RW-n with its words and scope, and an ask to the agent in the project's channel."""
    from kernel import agent_review_brief as brief

    _signed(person, persona, "a review")
    words, agent, place, reqs = _checked_start(project, text, to, machine, requirements, days)
    row = {"title": words.splitlines()[0][:90], "text": words, "requirements": reqs, "to": agent, "machine": place,
           "ask": None, "message": None, "by": person, "persona": persona, "at": project.factory.clock.stamp(),
           "days": int(days) if days is not None else None, "from_change": from_change, "withdrawn": None}
    with updating_json(project.path(FILE), {"reviews": []}) as doc:
        rows = doc.setdefault("reviews", [])
        row["id"] = f"RW-{len(rows) + 1:04d}"
        rows.append(row)
    rid = row["id"]
    try:
        made = asks.create(project, to=agent, text=brief.ask_text(row), why=f"agent review {rid}",
                           expects=brief.EXPECTS, machine=place, days=row["days"],
                           source={"kind": "agent_review", "review": rid}, person=person, persona=persona)["ask"]
    except Exception:
        with updating_json(project.path(FILE), {"reviews": []}) as doc:
            doc["reviews"] = [r for r in doc.get("reviews") or [] if r["id"] != rid]
        raise
    _update(project, rid, lambda r: r.update(ask=made["id"], message=made["message"]))
    project.log("agent_review_started", {"review": rid, "ask": made["id"], "message": made["message"], "to": agent,
                                         "machine": place, "requirements": reqs, "person": person, "persona": persona,
                                         **({"from_change": from_change} if from_change else {})})
    return {"review": get(project, rid),
            "said": f"{rid} is handed to {agent}{' on ' + place if place else ''} as ask {made['id']}: it breaks no "
                    "requirement; its findings come back ranked for you to choose. Hand it off, or make a reply link "
                    "for an agent elsewhere."}


def _update(project: Any, rid: str, change: Any) -> dict[str, Any]:
    with updating_json(project.path(FILE), {"reviews": []}) as doc:
        row = next((r for r in doc.setdefault("reviews", []) if r["id"] == rid), None)
        if row is None:
            raise ReviewUnknown(f"{project.pid} has no agent review {rid!r}")
        change(row)
        return dict(row)


def handed(project: Any, rid: str, via: str) -> None:
    """A hand-off of the review's brief (copy, download, Console) delivers its ask by copy (bridge_routes hook)."""
    row = _row(project, rid)
    ask = asks.get(project, row["ask"]) if row.get("ask") else None
    if ask and ask["state"] in ("open", "delivered") and via in ("copy", "download", "console"):
        asks.mark_delivered(project, ask["id"], "copy")


def copy_brief(project: Any, rid: str, *, to: str, person: str, persona: str) -> dict[str, Any]:
    """The brief for the command line: its Markdown and how to deliver, recorded as a hand-off by copy."""
    from kernel import agent_bridge as bridge
    from kernel import agent_review_brief as brief

    _signed(person, persona, "copying a review's brief")
    row = _row(project, rid)
    if state_of(project, row) == "withdrawn":
        raise ReviewConflict(f"{row['id']} is withdrawn: it takes nothing more")
    b = bridge.brief(project, change=row["id"])
    text = bridge.render(b) + "\n" + "\n".join(brief.answer_lines(row, None))
    msg = bridge.record(project, b, to=to if to in bridge.AGENTS else "generic", person_name=person, persona=persona,
                        via="copy")
    handed(project, row["id"], "copy")
    return {"review": row["id"], "markdown": text, "message": msg["id"],
            "said": f"{row['id']}'s brief is copied: paste it to the agent."}


# -- refiling and withdrawing ------------------------------------------------------------------------------------

def _refilable(project: Any, canon: Any, card_id: str, person: str, persona: str) -> dict[str, Any]:
    """The open change card to refile, or why not: unknown (404), not a change (400), decided (409), or another
    person's card and not a change decider (403)."""
    try:
        card = canon.get_card(str(card_id or "").strip().upper())
    except (KeyError, ValueError, OSError):
        raise ReviewUnknown(f"{project.pid} has no card {card_id!r}") from None
    if card["kind"] != "change":
        raise AgentReviewRefused(f"{card['id']} is a {card['kind']} card, not a change")
    if card["state"] != "open" or card.get("decision"):
        raise ReviewConflict(f"{card['id']} is {card['state']}: decided cards keep their decision")
    by = (card.get("payload") or {}).get("person")
    if person != by and persona not in DECIDERS:
        raise DecisionRefused(f"{card['id']} was filed by {by or 'someone else'}: they, or a "
                              f"{' or '.join(d.replace('_', ' ') for d in DECIDERS)}, file it as a review")
    return dict(card)


def from_change(project: Any, card_id: str, *, to: str, machine: str | None = None, person: str,
                persona: str) -> dict[str, Any]:
    """A change card filed for a review by mistake becomes one: its words carry over, the card is withdrawn with why,
    and its "Which requirement does this defect break?" question is withdrawn with it."""
    from kernel.canon import Canon
    from kernel.rewind import withdraw_questions

    _signed(person, persona, "filing a card as a review")
    canon = Canon(project)
    card = _refilable(project, canon, card_id, person, persona)
    payload = card.get("payload") or {}
    text = str(payload.get("text") or card.get("body") or card["title"])[:TEXT_LIMIT]
    out = start(project, text=text, to=to, machine=machine, person=person, persona=persona, from_change=card["id"])
    rid = out["review"]["id"]
    canon.close(card["id"], f"filed as agent review {rid}: a review or audit breaks no requirement", state="withdrawn")
    needs = (payload.get("triage") or {}).get("needs_requirement") or {}
    gone = withdraw_questions(project, [needs["question"]], f"its change {card['id']} became agent review {rid}",
                              by=person) if needs.get("question") else []
    asked = needs.get("card")
    project.log("agent_review_refiled", {"card": card["id"], "review": rid, "person": person, "persona": persona,
                                         **({"question": gone[0], "question_card": asked} if gone else {})})
    out["said"] = (f"{card['id']} is now agent review {rid}"
                   + (f"; its question {gone[0]} is withdrawn" if gone else "")
                   + f". {out['said']}")
    out["review"] = get(project, rid)
    return out


def withdraw(project: Any, rid: str, *, person: str, persona: str, why: str = "") -> dict[str, Any]:
    """Withdraw a review, signed by its starter or a change decider: its ask is withdrawn, and it takes no report."""
    _signed(person, persona, "withdrawing a review")
    row = _row(project, rid)
    if row.get("withdrawn"):
        raise ReviewConflict(f"{row['id']} is already withdrawn")
    if person != row["by"] and persona not in DECIDERS:
        raise DecisionRefused(f"{row['id']} was started by {row['by']}: they, or a "
                              f"{' or '.join(d.replace('_', ' ') for d in DECIDERS)}, withdraw it")
    ask = asks.get(project, row["ask"]) if row.get("ask") else None
    if ask and ask["state"] in ("open", "delivered"):
        asks.withdraw(project, ask["id"], person=person, persona=persona, why=str(why or "")[:300])
    stamp = project.factory.clock.stamp()
    said = mask(str(why or ""))[:300]
    _update(project, row["id"], lambda r: r.update(withdrawn={"by": person, "at": stamp, "why": said}))
    project.log("agent_review_withdrawn", {"review": row["id"], "ask": row.get("ask"), "person": person,
                                           "persona": persona})
    return {"review": get(project, row["id"]), "said": f"{row['id']} withdrawn; its ask too."}


def suggest(project: Any) -> list[dict[str, Any]]:
    """Open change cards that read like a review: offered "File as a review instead"."""
    from kernel.canon import Canon

    out = []
    for c in Canon(project).cards(state="open", kind="change"):
        payload = c.get("payload") or {}
        finding = (payload.get("origin") or {}).get("kind") == "agent_review"     # a finding made a change
        if c.get("kind") != "change" or c.get("state") != "open" or finding \
                or not looks_like_review(payload.get("text") or ""):
            continue
        needs = (payload.get("triage") or {}).get("needs_requirement") or {}
        out.append({"card": c["id"], "title": c["title"], "by": payload.get("person"),
                    "question": needs.get("question"),
                    "waits_on": "Which requirement does this defect break?" if needs else "a decision on the change"})
    return out[:12]


# -- the report (kernel/agent_review_report.py) -----------------------------------------------------------------

def file_report(project: Any, rid: str, text: str | None = None, *, via: str, person: str, persona: str,
                agent: str | None = None, harness: str | None = None, from_ask: bool = False) -> dict[str, Any]:
    """File a review's findings report, signed (kernel/agent_review_report.py ``file_report``)."""
    from kernel import agent_review_report

    return agent_review_report.file_report(project, rid, text, via=via, person=person, persona=persona, agent=agent,
                                           harness=harness, from_ask=from_ask)


__all__ = ["AgentReviewRefused", "DECIDERS", "FILE", "FOLDER", "ID", "MAX_REPORT", "ReviewConflict", "ReviewUnknown",
           "STATES", "copy_brief", "done_step", "file_report", "from_change", "get", "handed", "latest_report",
           "listed", "live_requirements", "looks_like_review", "reports", "scope", "start", "state_of", "suggest",
           "waiting", "withdraw"]
