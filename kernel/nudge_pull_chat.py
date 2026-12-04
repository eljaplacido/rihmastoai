"""Ask Rihma to make a coding agent on another machine hear nudges (FR-RMN1), by rule from kernel/nudge_pull.py.

- "make Claude Code on gpu-box hear nudges", "set up the remote hook on gpu-box", "pull token for gpu-box":
  ``issue_pull_token`` proposed for that machine, this project, Claude Code, 30 days; signed when confirmed, shown once
  on the Swarm's Agents on other machines card with what to set up there;
- "which machines hear nudges?", "pull tokens": each token with its machine, projects, last pull and whether a
  session there hears you now; platform-wide, each token scoped to its projects;
- "revoke pull token NP-1a2b3c": ``revoke_pull_token`` proposed;
- "why can't my agent on gpu-box hear me?": from its pull token's last pull, it hears you, or the next step (install
  the remote hook, or the token proposed when the machine has none).

A machine not on the machines list is told to add it first; a persona not among the machines list's editors is told
whose it is. Take me there opens the Swarm (control ``swarm_pull_token_new``).
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "issue_pull_token": ("Let a machine's agents hear nudges", "POST", "/api/projects/{pid}/swarm/pull-tokens",
                         ("machine",), ("machine", "projects", "tools", "days"), "swarm_pull_token_new"),
    "revoke_pull_token": ("Revoke a pull token", "POST", "/api/projects/{pid}/swarm/pull-tokens/revoke", ("id",),
                          ("id", "why"), "swarm_pull_token_revoke"),
}
_TOOL = r"(?P<tool>claude(?:[ -]?code)?|cursor|codex|open ?code|(?:the|my) (?:coding )?agents?|agents?)"
ISSUE = re.compile(r"\b(?:make|let)\s+" + _TOOL + r"\s+on\s+(?P<m>[a-z0-9][a-z0-9._-]{0,40})\s+hear\b|"
                   r"\bset\s*up\s+(?:the\s+)?remote\s+hook\s+(?:on|for)\s+(?P<m2>[a-z0-9][a-z0-9._-]{0,40})|"
                   r"\bpull\s+token\s+for\s+(?P<m3>[a-z0-9][a-z0-9._-]{0,40})", re.I)
LIST = re.compile(r"\bpull tokens\b|\bwhich machines?\b.{0,20}\bhear\b|\bremote hooks?\b", re.I)
REVOKE = re.compile(r"\brevoke\b[^?.!]{0,30}\b(?P<id>NP-[0-9a-f]{6})\b", re.I)
_NOT = r"(?:can'?t|cannot|doesn'?t|does\s+not|won'?t|isn'?t|not)"
WHY = re.compile(r"\bwhy\b.{0,40}?\bon\s+(?P<m>[a-z0-9][a-z0-9._-]{0,40})\b.{0,40}?\b" + _NOT + r"\b.{0,20}?\bhear|"
                 r"\bwhy\b.{0,20}?\b" + _NOT + r"\b.{0,40}?\bon\s+(?P<m2>[a-z0-9][a-z0-9._-]{0,40})\b.{0,20}?\bhear",
                 re.I)
TOOLS = {"claude": "claude-code", "cursor": "cursor", "codex": "codex", "open": "opencode"}


def _pid(project: Any) -> str | None:
    return project.pid if project is not None and not project.pid.startswith("_") else None


def _act(factory: Any, project: Any, persona: str, op: str, args: dict[str, Any], summary: str) -> list:
    from kernel import assistant_ops

    pid = _pid(project)
    p = assistant_ops.proposal(factory, op, {"project": pid or "_factory", **args}, persona=persona,
                               project=project if pid else None, summary=summary)
    return [p] if p else []


def _out(text: str, project: Any, propose: list | None = None, control: str = "swarm_pull_token_new") -> dict:
    pid = _pid(project)
    route = f"#/p/{pid}/swarm" if pid else "#/settings"
    return {"answer": text, "navigate": {"route": route, "control": control}, "propose": propose or [],
            "dropped": [], "sources": ["the machines list", "the agent swarm"], "by": "rule",
            "matches": ["nudge_pull"]}


def _whose(factory: Any, persona: str) -> str | None:
    from kernel import machines

    who = machines.editors(factory)
    return None if persona in who else (f"Pull tokens are the machines list's to give: {' or '.join(who)}. As "
                                        f"{persona} you see them; ask one of them.")


def listed(factory: Any, project: Any) -> dict[str, Any]:
    from kernel import nudge_pull

    live = [t for t in nudge_pull.listed(factory) if t["state"] == "live"]
    if not live:
        return _out("No machine pulls nudges yet: a coding agent on another machine hears an ask at best. Say \"make "
                    "Claude Code on <machine> hear nudges\", or press New pull token on the Swarm's Agents on other "
                    "machines card. Platform-wide: one store of pull tokens, each scoped to its projects.", project)
    lines = []
    for t in live[:10]:
        reach = nudge_pull.reach_of(factory, t["machine"]) or {}
        lines.append(f"- {t['id']}: {t['machine']}, {t['scope_said']}, tools {', '.join(t['tools'] or [])}; "
                     f"{reach.get('said') or 'never pulled yet'}")
    return _out(f"{len(live)} pull token{'s' if len(live) != 1 else ''}:\n" + "\n".join(lines), project)


def issue(factory: Any, project: Any, persona: str, tool: str, word: str) -> dict[str, Any]:
    from kernel import machines

    whose = _whose(factory, persona)
    if whose:
        return _out(whose, project)
    m = machines.resolve(factory, word)
    if m is None:
        return _out(f"{word} is not on the machines list: add it first (Machines, Add a machine), then ask again.",
                    project)
    low = str(tool or "").lower()
    harness = next((v for k, v in TOOLS.items() if low.startswith(k)), "claude-code")
    pid = _pid(project)
    scope = [pid] if pid else ["*"]
    args = {"machine": m["name"], "projects": scope, "tools": [harness], "days": 30}
    return _out(f"I will issue a pull token for {m['name']}, for {pid or 'every project'} and {harness}, for 30 days, "
                "signed by you. It is shown once with the hooks snippet; set RIHMA_PULL_TOKEN and RIHMA_COCKPIT there, "
                "and a nudge reaches a session on that machine at its next prompt, tool call or stop. Confirm below.",
                project, _act(factory, project, persona, "issue_pull_token", args, f"Pull token for {m['name']}"))


def why(factory: Any, project: Any, persona: str, word: str) -> dict[str, Any]:
    """Why a coding agent on that machine cannot hear a nudge, from its pull token's last pull, and the next step."""
    from kernel import machines, nudge_pull

    m = machines.resolve(factory, word) or machines.get(factory, word)
    if m is None:
        return _out(f"{word} is not on the machines list, so nothing reaches an agent there but a copied ask: add it "
                    "first (Machines, Add a machine), then give it a pull token.", project)
    pid = _pid(project)
    reach = nudge_pull.reach_of(factory, m["name"], pid=pid)
    if reach is None:
        offer = issue(factory, project, persona, "", m["name"])
        for_who = f" covering {pid}" if pid else ""
        return offer | {"answer": f"{m['name']} has no pull token{for_who}, so no remote hook there asks for nudges: "
                                  f"a session there hears you only through an ask. {offer['answer']}"}
    if reach["level"] == "remote_live":
        return _out(f"It can: {reach['said']} If it still does not answer, look at the nudge's steps on the Swarm "
                    "(delivered, seen) and send it again from there.", project)
    return _out(f"{reach['said']} Next: {reach['fix']['said']}, in the agent's environment on {m['name']}.", project)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = " ".join(str(question or "").split())
    if not q:
        return None
    r = REVOKE.search(q)
    if r:
        from kernel import nudge_pull

        whose = _whose(factory, persona)
        tid = nudge_pull.stored_id(r.group("id"))
        return _out(whose, project) if whose else _out(
            f"{tid}'s remote hook will be refused from then on. Confirm below.", project,
            _act(factory, project, persona, "revoke_pull_token", {"id": tid}, f"Revoke pull token {tid}"),
            "swarm_pull_token_revoke")
    w = WHY.search(q)
    if w:
        return why(factory, project, persona, w.group("m") or w.group("m2"))
    m = ISSUE.search(q)
    if m:
        return issue(factory, project, persona, m.group("tool") or "", m.group("m") or m.group("m2") or m.group("m3"))
    if LIST.search(q):
        return listed(factory, project)
    return None


__all__ = ["OPS", "answer"]
