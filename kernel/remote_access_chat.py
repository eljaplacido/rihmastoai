"""Ask Rihma about opening the cockpit from another device (kernel/cockpit_address.py, FR-RMT1), by rule and from the
real state.

- "open Rihmasto on my phone", "use it from another computer", "why does my link say 127.0.0.1?": where links point now
  and why (the source), then the next step of the walkthrough (kernel/cockpit_address_steps.py) with its commands, and
  Take me there opens Settings > Open from another device;
- "set the address others use to https://name.example": the address checked (https, an origin only) and a proposal
  (``reach_address_set``) the person confirms, signed; the developer or IT working alone, IT in a team;
- "test the address": the Test is a click on the card (it fetches the address once and records nothing).

A phone, another device or localhost is this answer's only when the question is about the cockpit (its name, "my
link", "open it") and names no other thing: "notifications on my phone", "the review link", "the preview's
localhost link" or another port are left to their own answers.

The assistant writes nothing itself.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import cockpit_address as address
from kernel import cockpit_address_steps as walk
from kernel.teams_chat import _step

PHONE = re.compile(r"\b(?:phone|mobile|tablet|ipad|iphone|android|smartphone)\b")
OTHER = re.compile(r"\b(?:another\s+(?:computer|device|pc|laptop|machine|browser)|other\s+(?:devices?|computers?)|"
                   r"remote\s*access|remotely|away\s+from\s+(?:my|the)\s+desk|outside\s+(?:the\s+)?(?:house|office))\b")
COCKPIT = re.compile(r"\b(?:rihmasto|rihma|cockpit|the\s+ui|this\s+page|the\s+dashboard)\b")
LOOPBACK_Q = re.compile(r"(?:127\.0\.0\.1|\blocalhost\b|\bloopback\b|only\s+(?:opens?|works?)\s+on\s+this\s+machine)")
LINK = re.compile(r"\b(?:links?|address|url|says?|point\w*|opens?)\b")
# The cockpit's own links, or "it" with a verb: a phone or localhost question about anything else is not this one's.
OURS = re.compile(r"\bmy\s+links?\b|\b(?:observer|guest|share|sign-?in)\s+links?\b|"
                  r"\b(?:open|use|reach|access)\s+it\b")
ELSE = re.compile(r"\b(?:notifications?|notices?|alerts?|review\s+links?|previews?|deploy\w*|website|site|"
                  r"api|service|server\s+of|tools?|report\w*\s+to)\b")   # a tool reporting in is development's
PORT = re.compile(r"(?::|\bport\s+)(\d{2,5})\b")
SET = re.compile(r"\b(?:set|save|use|make)\b.*\baddress\b.*(?P<url>https?://[^\s,;'\"]+)", re.IGNORECASE)
ADDRESS_Q = re.compile(r"\baddress\s+others\s+use\b|\bpublic\s+(?:address|origin)\b|\bpublic-origin\b")
NAV = dict(address.WALKTHROUGH)


def _out(answer: str, steps: list[dict[str, Any]], propose: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"answer": answer, "steps": steps, "navigate": NAV, "propose": propose or [], "dropped": [],
            "sources": [], "by": "rule", "matches": ["reach_address"]}


def asks(question: str) -> str | None:
    """``set`` (save an address), ``where`` (where links point and the next step), or None."""
    said = " ".join(str(question or "").split())
    low = said.lower()
    if SET.search(said) and ("other" in low or "public" in low or "cockpit" in low or "rihmasto" in low):
        return "set"
    if ADDRESS_Q.search(low):
        return "where"
    if not _ours(low):
        return None
    if PHONE.search(low) or OTHER.search(low) or LOOPBACK_Q.search(low) and LINK.search(low):
        return "where"
    return None


def _ours(low: str) -> bool:
    """The question is about the cockpit itself (its name, or its own links), and names no other thing or port."""
    if ELSE.search(low) or any(int(p) != address.served_port() for p in PORT.findall(low)):
        return False
    return bool(COCKPIT.search(low) or OURS.search(low))


def _may(factory: Any, persona: str, holding: tuple[str, ...] | None) -> bool:
    allowed = address.editors(factory)
    return persona in allowed or any(p in allowed for p in holding or ())


def _next_step(nxt: dict[str, Any]) -> dict[str, Any]:
    cmds = " ".join(f"`{c}`" for c in nxt.get("commands") or [])
    return _step(f"{nxt['title']}: {nxt['says']}" + (f" Commands: {cmds}" if cmds else ""),
                 nxt.get("route") or NAV["route"], nxt.get("control") or NAV["control"])


def where_answer(factory: Any) -> dict[str, Any]:
    now = walk.steps(factory, address.served_public_origin(), None, address.served_port())
    lead = f"Links made now point at {now['url']} ({now['source_words']})."
    lead += (" Others can open them." if now["reachable_elsewhere"] else
             " That opens only on this machine, so a phone or another computer cannot open it.")
    nxt = next((s for s in now["steps"] if s["id"] == now["next"]), None)
    steps = [_next_step(nxt)] if nxt is not None else []
    done = [s["title"] for s in now["steps"] if s["state"] == "done"]
    tunnel = next(s for s in now["steps"] if s["id"] == "tunnel")
    steps.append(_step(f"Fallback: {tunnel['says']} Command: `{tunnel['commands'][0]}`."))
    steps.append(_step("Open Settings > Open from another device: it shows the steps from your setup and a Test "
                       "button (Take me there opens it).", NAV["route"], NAV["control"]))
    ready = f" Ready now: {', '.join(done)}." if done else ""
    head = f"Next: {nxt['title'].lower()}." if nxt is not None else "Every step is done: open it on your device."
    return _out(f"{lead}{ready} {head}", steps)


def set_answer(factory: Any, question: str, persona: str, may: bool) -> dict[str, Any]:
    from kernel.enforcement_chat import reason_of

    m = SET.search(" ".join(question.split()))
    raw = (m.group("url") if m else "").rstrip(".)")
    try:
        url = address.check_address(raw)
    except ValueError as exc:
        return _out(f"That address cannot be used: {exc}.", [_step("Open Settings > Open from another device.",
                                                                    NAV["route"], NAV["control"])])
    if url == address.stored(factory):
        return _out(f"Links already point at {url}.", [])
    if not may:
        who = "the developer or IT" if len(address.editors(factory)) > 1 else "IT"
        return _out(f"Links would point at {url}. {who[0].upper() + who[1:]} sets the address others use, on the "
                    "card I open.", [_step("Ask them, or switch persona if you hold one.")])
    reason = reason_of(question) or f"asked in Ask Rihma: {' '.join(question.split())[:240]}"
    prop = {"action": "reach_address_set", "why": f"Links made on any machine point at {url}.", "persona": persona,
            "project": None, "args": {"url": url, "reason": reason}}
    restart = "" if address.served_public_origin() == url else (
        f" Then restart the cockpit with --public-origin {url}, so it accepts requests through that front.")
    return _out(f"Links made on any machine would point at {url}. You confirm it, signed with your name.{restart}",
                [_step("Confirm the proposal below, then press Test on the card.", NAV["route"], "reach_address_test")],
                [prop])


def answer(factory: Any, question: str, project: Any, persona: str,
           holding: tuple[str, ...] | None = None) -> dict[str, Any] | None:
    """The answer, or None when the question is not about opening the cockpit from somewhere else."""
    kind = asks(question)
    if kind is None:
        return None
    if kind == "set":
        return set_answer(factory, question, persona, _may(factory, persona, holding))
    return where_answer(factory)
