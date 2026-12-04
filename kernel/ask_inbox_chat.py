"""Ask Rihma to deliver asks to an agent elsewhere without a person copying them (FR-XAG2), by rule.

- "deliver asks to codex on build-box automatically", "give codex on build-box an inbox", "let the agent on
  shop:prod fetch its asks": ``issue_ask_inbox`` proposed (agent, place, this project or every project), signed when
  confirmed; the token is shown once on the Agent channel's Asks card with the poller's command line;
- "which agents fetch their asks?", "inbox tokens": each token with its agent, place, projects, last fetch and counts,
  and the scope (platform-wide, each token scoped to its projects);
- "revoke inbox token XQ-1a2b3c": ``revoke_ask_inbox`` proposed.

Who may issue or revoke is the machines list's rule (a developer or IT alone, IT in a team): any other persona is told
whose it is, and nothing is proposed. Take me there opens the project's Agent channel at its inbox list, or
Settings > Machines with no project open
(control ``ask_inbox_new``).
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "issue_ask_inbox": ("Give an agent an inbox token", "POST", "/api/asks/inbox", ("agent", "place"),
                        ("agent", "place", "projects", "days"), "ask_inbox_new"),
    "revoke_ask_inbox": ("Revoke an inbox token", "POST", "/api/asks/inbox/{id}/revoke", ("id",), ("why",),
                         "ask_inbox_revoke"),
}
AGENT = r"(?P<agent>claude(?:[ -]?code)?|cursor|codex|open ?code|[a-z0-9][a-z0-9-]{1,30})"
_PLACE = r"[a-z0-9][a-z0-9._-]{0,60}(?::[a-z0-9][a-z0-9._-]{0,30})?"
ISSUE = re.compile(r"\b(?:deliver|send|push)\b.{0,20}\basks?\b.{0,10}\bto\s+" + AGENT + r"\s+(?:on|at|in)\s+"
                   r"(?P<place>" + _PLACE + r")(?=[\s.,?!]|\Z)(?!\s*:)|"
                   r"\b(?:give|issue|make)\b.{0,10}\b" + AGENT.replace("agent>", "agent2>") +
                   r"\s+(?:on|at|in)\s+(?P<place2>" + _PLACE + r")\s+an?\s+inbox\b|"
                   r"\blet\b.{0,10}\b" + AGENT.replace("agent>", "agent3>") + r"\s+(?:on|at|in)\s+"
                   r"(?P<place3>" + _PLACE + r")\s+fetch\b", re.I)
AUTO = re.compile(r"\b(?:automatically|by (?:itself|themselves)|without copying|inbox|poller)\b", re.I)
LIST = re.compile(r"\binbox tokens?\b|\bwhich (?:agents?|machines?)\b.{0,20}\b(?:get|fetch|poll|pull)\b.{0,10}"
                  r"\basks?\b|\basks? (?:delivered|reach(?:es)?) (?:automatically|by (?:itself|themselves))\b", re.I)
REVOKE = re.compile(r"\brevoke\b[^?.!]{0,30}\b(?P<id>XQ-[0-9a-f]{6})\b", re.I)
ASK_ID = re.compile(r"\b(AK-\d{4,6})\b", re.I)
WHY_NOT = re.compile(r"\bwhy\b.{0,60}?\b(?:hasn'?t|has not|didn'?t|did not|haven'?t|not)\b.{0,60}?\banswered\b", re.I)
TOOLS = {"claude": "claude-code", "cursor": "cursor", "codex": "codex", "open": "opencode"}


def _out(text: str, propose: list | None = None, control: str = "ask_inbox_new",
         project: Any = None) -> dict[str, Any]:
    route = f"#/p/{project.pid}/agents" if project is not None and not project.pid.startswith("_") else "#/settings"
    return {"answer": text, "navigate": {"route": route, "control": control}, "propose": propose or [],
            "dropped": [], "sources": ["the asks", "the machines list"], "by": "rule", "matches": ["ask_inbox"]}


def _agent(word: str) -> str:
    low = word.lower().replace(" ", "-")
    return next((v for k, v in TOOLS.items() if low.startswith(k)), low)


def _act(factory: Any, persona: str, op: str, args: dict[str, Any], summary: str) -> list:
    from kernel import assistant_ops

    p = assistant_ops.proposal(factory, op, args, persona=persona, project=None, summary=summary)
    return [p] if p else []


def _whose(factory: Any, persona: str) -> str | None:
    from kernel import machines

    who = machines.editors(factory)
    return None if persona in who else (f"Inbox tokens are the machines list's to give: {' or '.join(who)}. As "
                                        f"{persona} you see them; ask one of them to issue it.")


def listed(factory: Any, project: Any = None) -> dict[str, Any]:
    from kernel import ask_inbox

    rows = ask_inbox.listed(factory)
    live = [r for r in rows if r["state"] == "live"]
    if not live:
        return _out("No agent fetches its asks by itself yet: asks to agents elsewhere wait for a person to copy them. "
                    "Say \"deliver asks to codex on <machine> automatically\" or press Deliver asks automatically on "
                    "the Agent channel's Asks card. Platform-wide: one list of inbox tokens, each scoped to the "
                    "projects named.", project=project)
    lines = [f"- {r['id']}: {r['agent']} on {r['place']}, projects {', '.join(r['projects'] or [])}, "
             + (f"last fetched {str(r['last_polled'])[:16].replace('T', ' ')}" if r.get("last_polled")
                else "never fetched yet: its poller is not running") + f", {r['delivered']} delivered, "
             f"{r['answered']} answered, until {str(r['expires'])[:10]}" for r in live[:10]]
    return _out(f"{len(live)} agent{'s' if len(live) != 1 else ''} fetch their asks by themselves (platform-wide, each "
                "token scoped to its projects):\n" + "\n".join(lines), project=project)


def issue(factory: Any, project: Any, persona: str, agent: str, place: str) -> dict[str, Any]:
    from kernel import ask_inbox, scoped_tokens

    whose = _whose(factory, persona)
    if whose:
        return _out(whose, project=project)
    try:
        where = ask_inbox.place_of(factory, place)
    except scoped_tokens.TokenRefused as exc:
        return _out(f"Not yet: {exc}.", project=project)
    scope = [project.pid] if project is not None and not project.pid.startswith("_") else ["*"]
    args = {"agent": _agent(agent), "place": where, "projects": scope, "days": 30}
    return _out(f"I will give {args['agent']} on {where} an inbox token for "
                f"{'every project' if scope == ['*'] else scope[0]}, for 30 days, signed by you. It is shown once with "
                "the poller's command for that machine; from then on its asks reach it without a copy. Confirm below.",
                _act(factory, persona, "issue_ask_inbox", args, f"Inbox for {args['agent']} on {where}"),
                project=project)


def _why_token(factory: Any, project: Any, persona: str, row: dict[str, Any]) -> dict[str, Any]:
    from kernel import ask_inbox

    where = f" on {row['machine']}" if row.get("machine") else ""
    tokens = [t for t in ask_inbox.live_for(factory, row["to"], row.get("machine"))
              if "*" in (t.get("projects") or []) or project.pid in (t.get("projects") or [])]
    got = (row.get("delivered") or [])[-1:]
    if not tokens:
        base = (f"{row['id']} to {row['to']}{where} has no inbox token covering {project.pid}, so nothing fetches it "
                "automatically.")
        if row.get("machine") and _whose(factory, persona) is None:
            offer = issue(factory, project, persona, row["to"], row["machine"])
            return offer | {"answer": f"{base} {offer['answer']}"}
        return _out(f"{base} Copy it for the agent, or give {row['to']}{where} an inbox token.", project=project)
    tok = tokens[0]
    polled = (f"last fetched {str(tok['last_polled'])[:16].replace('T', ' ')}" if tok.get("last_polled")
              else "has never fetched yet (start the poller there)")
    if got:
        d = got[0]
        return _out(f"{row['id']} to {row['to']}{where} was delivered ({d['how']}) at "
                    f"{str(d['at'])[:16].replace('T', ' ')}; inbox token {tok['id']} {polled}. Waiting for the agent "
                    "to post its answer (or paste it on the Asks card).", project=project)
    return _out(f"{row['id']} to {row['to']}{where} is still open and not delivered yet; inbox token {tok['id']} "
                f"{polled}.", project=project)


def why_unanswered(factory: Any, project: Any, persona: str, aid: str) -> dict[str, Any]:
    """Why an ask has not been answered yet, from its state, delivery and inbox token (FR-XAG2)."""
    from kernel import asks

    if project is None or project.pid.startswith("_"):
        return _out(f"Open the project {aid} belongs to so I can check its ask and inbox token.", project=project)
    try:
        row = asks.get(project, aid)
    except asks.AskRefused:
        return _out(f"There is no ask {aid} in this project.", project=project)
    if row["state"] == "answered":
        ans = row.get("answer") or {}
        return _out(f"{aid} is already answered ({ans.get('via') or 'channel'}): open the Agent channel to read it.",
                    project=project)
    if row["state"] in ("expired", "withdrawn"):
        return _out(f"{aid} is {row['state']}: no answer is expected now.", project=project)
    return _why_token(factory, project, persona, row)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = " ".join(str(question or "").replace("\u2019", "'").split())
    if not q:
        return None
    r = REVOKE.search(q)
    if r:
        from kernel import ask_inbox

        whose = _whose(factory, persona)
        tid = ask_inbox.stored_id(r.group("id"))
        return _out(whose, project=project) if whose else _out(
            f"{tid}'s poller will be refused from then on. Confirm below.",
            _act(factory, persona, "revoke_ask_inbox", {"id": tid}, f"Revoke inbox token {tid}"), "ask_inbox_revoke",
            project=project)
    aid = ASK_ID.search(q)
    if aid and WHY_NOT.search(q):
        return why_unanswered(factory, project, persona, aid.group(1).upper())
    m = ISSUE.search(q)
    if m and (not m.group("place") or AUTO.search(q)):
        agent = m.group("agent") or m.group("agent2") or m.group("agent3")
        place = m.group("place") or m.group("place2") or m.group("place3")
        return issue(factory, project, persona, agent, place.rstrip(".:"))
    if LIST.search(q):
        return listed(factory, project)
    return None


__all__ = ["OPS", "answer"]
