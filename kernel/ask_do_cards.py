"""Ask Rihma decides the cards a person names in words, by rule (FR-ASK1, SW-ask-do-4).

"accept the research proposal", "park the test idea", "accept the latest upstream change", "defer all the old upstream
cards", "approve all the notes upstream changes": the open cards the words name are found by what each card says
(its title, its body, its kind and where it came from), never only by an id. One card named is decided as said; "the
latest" or "the oldest" picks one of several; "all" decides each of them, up to ``BULK``, and says how many more wait.
Each decision is the Inbox's own signed verdict, checked as Confirm sends it (kernel/rule_propose.py ``_checked``).
"""

from __future__ import annotations

import re
from typing import Any

BULK = 8
# Words a person uses for a card's kind or source that its own words may not say.
KIND_WORDS = {"concept": {"idea", "concept"}, "change": {"change", "proposal"}, "approval": {"plan", "approval"},
              "update": {"update", "upgrade"}, "validation": {"validation", "acceptance"}}
QUIET = {"the", "this", "that", "card", "cards", "one", "all", "new", "old", "older", "latest", "newest", "last",
         "oldest", "first", "of", "and", "for", "please", "them", "its", "every", "now", "here"}
NEWEST = re.compile(r"\b(?:latest|newest|last|most recent)\b", re.I)
OLDEST = re.compile(r"\b(?:oldest|first|earliest)\b", re.I)
ALL = re.compile(r"\b(?:all|every|each)\b", re.I)


def _words(text: str) -> set[str]:
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in re.findall(r"[a-z0-9]+", text.lower())}


def card_words(c: dict[str, Any]) -> set[str]:
    """What a card says of itself: its title and body, its kind and the words for it, and where it came from."""
    source = str((c.get("refs") or {}).get("source") or "")
    return (_words(f"{c.get('title') or ''} {c.get('body') or ''} {c['kind']} {source}")
            | KIND_WORDS.get(c["kind"], set()))


def verdict_of(verb: str, card: dict[str, Any]) -> str | None:
    """The verdict the verb says, as the card takes it ("approve" a change is its "accept"); None when it takes none."""
    said = verb.lower()
    if said in card["verdicts"]:
        return said
    return "accept" if said == "approve" and "accept" in card["verdicts"] else None


def matching(cards: list[dict[str, Any]], what: str) -> list[dict[str, Any]]:
    """The open cards the words name: the card says each meaningful word. A word no card says never falls away, so
    "approve all the security changes" decides no change that is not about security."""
    said = {w for w in _words(what) if len(w) > 2} - QUIET
    return [c for c in cards if said <= card_words(c)] if said else []


def picked(hits: list[dict[str, Any]], what: str) -> list[dict[str, Any]]:
    """Of several cards that fit: all of them when the words say so, the newest or the oldest when they say which."""
    if len(hits) <= 1 or ALL.search(what):
        return hits
    by_age = sorted(hits, key=lambda c: str(c.get("created") or c.get("id")))
    if NEWEST.search(what):
        return by_age[-1:]
    if OLDEST.search(what):
        return by_age[:1]
    return hits


def _why_none(takes: list[dict[str, Any]], hits: list[dict[str, Any]], what: str, verb: str) -> str:
    """Why no card is decided: several fit, none takes the verdict, or none says every word named."""
    if len(takes) > 1:
        return f"{len(takes)} open cards fit"
    return f"no open card that takes \"{verb}\" fits" if hits else f"no open card says all of \"{what.strip()}\""


def decide(factory: Any, project: Any, persona: str, what: str, verb: str) -> dict[str, Any] | None:
    """The cards the words name decided as said, to confirm; what is open instead when none fits."""
    from kernel.ask_do_more import _action, _offered, _out
    from kernel.canon import Canon
    from kernel.govern_reads import title

    cards = Canon(project).cards(state="open")
    if not cards:
        return _out(f"Nothing is open on {title(project)}: no card waits for a decision, so there is nothing to "
                    f"{verb}.",
                    f"#/p/{project.pid}/inbox", "decide")
    hits = picked(matching(cards, what), what)
    takes = [c for c in hits if verdict_of(verb, c)]
    if not takes or (len(takes) > 1 and not ALL.search(what)):
        listed = "; ".join(f"{c['id']} {c['title'][:80]}" for c in (takes or hits or cards)[:5])
        why = _why_none(takes, hits, what, verb)
        return _out(f"Say which card: {why}. The open ones: {listed}. For example \"{verb} C-...\", \"{verb} the "
                    f"latest ...\" or \"{verb} all ...\".", f"#/p/{project.pid}/inbox", "decide")
    made = [_action(factory, project, persona, "decide",
                    {"card": c["id"], "verdict": verdict_of(verb, c), "reason": ""}, "Decide") for c in takes[:BULK]]
    more = f" {len(takes) - BULK} more fit: decide them on the Inbox, or ask again after these." if len(takes) > BULK \
        else ""
    lead = (f"That is {takes[0]['id']}: {takes[0]['title'][:140]}." if len(takes) == 1 else
            f"{len(takes)} open cards on {title(project)} fit.{more}")
    return _offered(made, f"#/p/{project.pid}/inbox" + (f"/{takes[0]['id']}" if len(takes) == 1 else ""), "decide",
                    lead)


def across(factory: Any, persona: str, what: str, verb: str) -> dict[str, Any] | None:
    """With no project open: the project the words name ("all the notes upstream changes"), then its cards."""
    from kernel import setup_chat

    named = setup_chat._named(factory, what.lower())
    if named is None:
        return None
    rest = what.lower().replace(str(named.meta.get("title") or "").lower(), " ").replace(named.pid, " ")
    return decide(factory, named, persona, rest, verb)


__all__ = ["BULK", "across", "card_words", "decide", "matching", "picked", "verdict_of"]
