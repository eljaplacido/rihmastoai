"""Ask Rihma about cloud and remote agents' outputs, by rule (FR-CLD1, FR-CLD2). The next step first, from the real
state; then what each agent did.

- "what did the cloud agents do today?", "what did codex push this week?", "which PRs did agents open?": the view (no
  project open: every project's outputs waiting on a person, from what the follow kept);
- "which agent PRs wait for my review?", "what waits on me from cloud agents?": the outputs whose turn is the person's;
- "is CI green on the agent's PR #12?", "did the cloud session open a PR?": that output's state, CI and review;
- "why don't I see the cloud agent's PR?", "why is cloud not measured?": what could not be read and its fix, and a
  proposal to declare a branch prefix when agent-looking branches matched no rule;
- "treat the label nightly as an agent called nightly-bot (for all projects)", "dependabot is not an agent here":
  ``declare_cloud_agent`` / ``ignore_cloud_agent``; a persona that may not change the scope is told who may, and no
  proposal is offered (kernel/cloud_rules.py ``may_write``, as the route refuses);
- "read the cloud agents now", "follow the cloud agents every 15 minutes": ``follow_cloud_agents``, or the
  ``cloud_follow_15m`` automation drafted for the project (``add_automation``);
- "tell the agent on PR 12 to add tests", "reply on #14: ...": ``reply_cloud_output`` (in a team: drafted to paste).

A question needs a cloud, remote, background, pull request, pushed or bot word, so "what are my agents doing?" stays
the Swarm's. Ask Rihma writes nothing itself: every write is a proposal the person confirms, signed.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

from kernel import cloud_agents, cloud_hook, cloud_rules

WINDOW_WORDS = (("30d", re.compile(r"\b(?:month|30 days)\b", re.I)),
                ("7d", re.compile(r"\b(?:week|7 days|seven days)\b", re.I)))
AGENTS = r"(?:claude(?: code)?|codex|copilot|cursor|devin|dependabot|renovate|jules)"
GUARD = re.compile(r"\b(?:cloud|remote|background|online|pull requests?|prs?|pushed?|bots?|merge requests?)\b"
                   r"|#\d+|\b" + AGENTS + r"\b.*\b(?:push|pushed|open|opened|commit|committed)\b", re.I)
DID = re.compile(r"\bwhat (?:did|have) (?:the )?(?:cloud|remote|background|online) agents? (?:do|done|made)\b"
                 r"|\bwhat did " + AGENTS + r"\b.*\b(?:push|open|commit|do)\b"
                 r"|\bwhich (?:prs|pull requests) did (?:the )?agents? open\b|\bcloud agents?'? (?:work|outputs?)\b",
                 re.I)
WAITING = re.compile(r"\bwhich agent (?:prs|pull requests)\b.*\bwait|\bwhat waits on me from (?:the )?cloud agents?\b"
                     r"|\bagent (?:prs|pull requests) (?:waiting|to review)\b", re.I)
STATE = re.compile(r"\bis ci (?:green|red|passing|failing) on (?:the )?(?:agent'?s? )?"
                   r"(?:pr|pull request)\s*#?(?P<n>\d+)?"
                   r"|\bdid the cloud (?:session|agent) open a (?:pr|pull request)\b", re.I)
WHY_NOT = re.compile(r"\bwhy (?:don'?t|do not|can'?t|cannot) (?:i|you|rihmasto) see (?:the )?cloud agent"
                     r"|\bwhy (?:is|are) (?:the )?cloud(?: agents?)? not measured\b", re.I)
KEYS = {"label": "labels", "login": "logins", "account": "logins", "bot": "logins", "trailer": "trailers",
        "branch prefix": "branch_prefixes", "workflow": "workflows"}
DECLARE = re.compile(r"\btreat (?:the )?(?:(?P<key>label|login|account|bot|trailer|branch prefix|workflow) )?"
                     r"(?P<v>[\w.\[\]/:-]{1,80}) as an agent(?: called (?P<name>[a-z0-9][\w.-]{0,40}))?"
                     r"(?P<all> (?:for|on|in) all projects)?", re.I)
NOT_AGENT = re.compile(r"\b(?!(?:this|that|it|rihma|rihmasto|he|she)\b)(?P<v>[a-z0-9][\w.\[\]-]{0,40}) "
                       r"is not an agent(?: here| on this project)?\b", re.I)
FOLLOW = re.compile(r"\b(?:read|follow|check) (?:the )?(?:cloud|remote) agents?\b(?P<every>.*\bevery\b.*)?", re.I)
REPLY = re.compile(r"\b(?:tell|reply to|answer) the agent on (?:pr|pull request|#)\s*#?(?P<n>\d{1,7})\s*(?:to|:|,)\s*"
                   r"(?P<text>.+)$|\breply on (?:pr\s*)?#?(?P<m>\d{1,7})\s*:\s*(?P<t>.+)$", re.I | re.S)
NAV = {"route": "#/p/{pid}/cloud", "control": "cloud_outputs"}
OPS = {
    "follow_cloud_agents": ("Read what the cloud agents did", "POST", "/api/projects/{pid}/cloud/follow", (), (),
                            "cloud_follow"),
    "declare_cloud_agent": ("Count it as an agent", "POST", "/api/projects/{pid}/cloud/identities",
                            ("identity",), ("identity", "scope"), "cloud_identity_add"),
    "forget_cloud_agent": ("Remove the agent identity", "POST", "/api/projects/{pid}/cloud/identities/remove",
                           ("name",), ("name", "scope"), "cloud_identity_remove"),
    "ignore_cloud_agent": ("Not an agent on this project", "POST", "/api/projects/{pid}/cloud/identities/ignore",
                           ("name",), ("name", "on"), "cloud_identity_ignore"),
    "reply_cloud_output": ("Reply to the agent on its pull request", "POST", "/api/projects/{pid}/cloud/reply",
                           ("output", "text"), ("output", "text"), "cloud_reply"),
}
READS = {"cloud_outputs", "cloud_window", "cloud_output", "cloud_open_github", "cloud_why", "cloud_identities",
         "cloud_across", "cloud_waiting"}
PARITY = {"cloud_follow": ("op", "follow_cloud_agents"), "cloud_identity_add": ("op", "declare_cloud_agent"),
          "cloud_identity_remove": ("op", "forget_cloud_agent"), "cloud_identity_ignore": ("op", "ignore_cloud_agent"),
          "cloud_reply": ("op", "reply_cloud_output"), "cloud_schedule": ("op", "add_automation")}
CLI_ROUTES = {"cloud follow": "post_cloud_follow", "cloud declare": "post_cloud_identity",
              "cloud forget": "post_cloud_identity_remove", "cloud ignore": "post_cloud_identity_ignore",
              "cloud reply": "post_cloud_reply"}


def _proposal(factory: Any, op: str, args: dict[str, Any], **kw: Any) -> dict[str, Any] | None:
    from kernel import assistant_ops  # here, not at the top: assistant_ops reads OPS from this module

    return assistant_ops.proposal(factory, op, args, **kw)


def _out(answer: str, *, project: Any = None, propose: Sequence[dict[str, Any] | None] | None = None,
         steps: list[str] | None = None,
         nav: dict[str, Any] | None = None) -> dict[str, Any]:
    if nav is None and project is not None:
        nav = {"route": NAV["route"].replace("{pid}", project.pid), "control": NAV["control"]}
    return {"answer": answer, "steps": [{"text": s, "action": "navigate"} for s in steps or []], "navigate": nav,
            "propose": [p for p in propose or [] if p], "dropped": [], "sources": [], "by": "rule",
            "matches": ["cloud"]}


def _window(question: str) -> str:
    return next((w for w, rx in WINDOW_WORDS if rx.search(question)), "24h")


def _lines(v: dict[str, Any]) -> list[str]:
    return [f"{o['by']}: {o['kind'] if o['kind'] != 'pr' else 'PR #' + str(o['number'])} "
            f"{cloud_agents.STATE_WORDS[o['state']]}" for o in v["outputs"][:6]]


def _across(factory: Any) -> dict[str, Any]:
    a = cloud_agents.across(factory)
    steps = [f"{w['project_title']}: {'PR #' + str(w['number']) if w.get('number') else w['id']} by {w.get('label')}"
             for w in a["waiting"][:5]]
    return _out(a["said"], steps=steps, nav={"route": "#/agents", "control": "cloud_across"})


def _did(factory: Any, project: Any, question: str, only_waiting: bool = False) -> dict[str, Any]:
    if project is None:
        return _across(factory)
    v = cloud_agents.view(project, _window(question))
    if only_waiting and not v["measured"]["forge"]:
        return _out(_not_measured(v), project=project, steps=[c["fix"][0] for c in v["cannot_see"] if c["fix"]][:3])
    if only_waiting:
        mine = [o for o in v["outputs"] if o["turn"] == "person"]
        head = (f"{len(mine)} agent output(s) wait on you on {v['title']}: open each and review it." if mine else
                f"Nothing from cloud agents waits on you on {v['title']}.")
        return _out(head, project=project, steps=[f"PR #{o['number']} by {o['by']}" if o.get("number") else
                                                  f"{o['id']} by {o['by']}" for o in mine[:6]],
                    nav={"route": f"#/p/{project.pid}/cloud", "control": "cloud_waiting"})
    return _out(v["said"], project=project, steps=_lines(v))


def _not_measured(v: dict[str, Any]) -> str:
    return f"Not measured: {v['cannot_see'][0]['said'] if v['cannot_see'] else 'GitHub was not read'}."


def _state(project: Any, m: re.Match[str]) -> dict[str, Any]:
    v = cloud_agents.view(project, "7d")
    prs = [o for o in v["outputs"] if o["kind"] == "pr"]
    n = m.group("n")
    o = next((x for x in prs if str(x["number"]) == n), None) if n else (prs[0] if prs else None)
    if not v["measured"]["forge"]:
        return _out(_not_measured(v), project=project)
    if o is None:
        return _out(f"No agent pull request{' #' + n if n else ''} on {v['title']} in the last 7 days.",
                    project=project)
    return _out(f"PR #{o['number']} by {o['by']} {cloud_agents.STATE_WORDS[o['state']]}: CI {o['ci']}, review "
                f"{o['review']}.", project=project)


def _why_not(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    v = cloud_agents.view(project, "7d")
    steps = [c["said"] + (f": {c['fix'][0]}" if c["fix"] else "") for c in v["cannot_see"]]
    props = []
    prefix = next((b.split("/")[0] + "/" for b in v["unmatched"] if "/" in b), None)
    if prefix and not cloud_rules.may_write(factory, "project", persona):
        props.append(_proposal(factory, "declare_cloud_agent", {"identity": {
            "name": prefix.strip("/").lower(), "kind": "coding_agent", "match": {"branch_prefixes": [prefix]}},
            "scope": "project"}, persona=persona, project=project, summary=f"Count branches {prefix}… as an agent"))
        steps.append(f"Branches such as {v['unmatched'][0]} matched no rule: declare the branch prefix {prefix}?")
    head = steps[0] if steps else ("Everything was read: no output matched an agent rule. Declare the account, label "
                                   "or branch prefix your agent uses.")
    return _out(head, project=project, propose=props, steps=steps[1:],
                nav={"route": f"#/p/{project.pid}/cloud", "control": "cloud_why"})


def _declare(factory: Any, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any]:
    scope = "platform" if m.group("all") else "project"
    refused = cloud_rules.may_write(factory, scope, persona)
    if refused:
        return _out(refused[0].upper() + refused[1:] + ".", project=project)
    value = m.group("v")
    name = (m.group("name") or re.sub(r"[^a-z0-9.-]+", "-", value.lower())).strip("-")[:40] or "agent"
    key = (m.group("key") or "account").lower()       # "treat nightly-bot as an agent": its account
    identity = {"name": name, "kind": "coding_agent", "match": {KEYS[key]: [value]}}
    p = _proposal(factory, "declare_cloud_agent", {"identity": identity, "scope": scope}, persona=persona,
                  project=project, summary=f"Count the {key} {value} as the agent {name}")
    return _out(f"Confirm to count the {key} {value} as the agent {name} for "
                f"{'all projects' if scope == 'platform' else 'this project'}.", project=project, propose=[p])


def _ignore(factory: Any, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any]:
    refused = cloud_rules.may_write(factory, "project", persona)
    if refused:
        return _out(refused[0].upper() + refused[1:] + ".", project=project)
    name = cloud_rules.login(m.group("v"))
    p = _proposal(factory, "ignore_cloud_agent", {"name": name, "on": True}, persona=persona, project=project)
    return _out(f"Confirm and {name}'s work stops counting as an agent's on this project.", project=project,
                propose=[p])


def _follow(factory: Any, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any]:
    if m.group("every"):
        draft = dict(next(t for t in cloud_hook.TEMPLATES if t["id"] == "cloud_follow_15m")["draft"])
        draft["scope"] = {"kind": "project", "projects": [project.pid]}
        p = _proposal(factory, "add_automation", {"automation": draft}, persona=persona, project=project,
                         summary="Follow the cloud agents every 15 minutes")
        return _out("Confirm to follow the cloud agents every 15 minutes: what is new or changed is recorded and "
                    "posted in the agent channel.", project=project, propose=[p])
    p = _proposal(factory, "follow_cloud_agents", {}, persona=persona, project=project)
    return _out("Confirm to read what the cloud agents did now: what is new or changed is recorded and posted in the "
                "agent channel.", project=project, propose=[p])


def _reply(factory: Any, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any]:
    from kernel import cloud_reply

    number, text = m.group("n") or m.group("m"), (m.group("text") or m.group("t") or "").strip()
    p = _proposal(factory, "reply_cloud_output", {"output": f"pr-{number}", "text": text[:4000]}, persona=persona,
                     project=project, summary=f"Reply to the agent on PR #{number}")
    refused = cloud_reply.refusal(factory)
    how = (f"It is drafted for you to paste as a comment: {refused}." if refused else
           "It is posted as a comment on the pull request under your GitHub sign-in.")
    return _out(f"Confirm to reply to the agent on PR #{number}. {how}", project=project, propose=[p])


def _write(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    for rx, fn in ((DECLARE, _declare), (NOT_AGENT, _ignore), (FOLLOW, _follow), (REPLY, _reply)):
        m = rx.search(question)
        if m:
            if project is None:
                return _out("Open the project first: who counts as an agent, following and replying are per project.",
                            nav={"route": "#/agents", "control": "cloud_across"})
            return fn(factory, project, persona, m)
    return None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Ask Rihma's answer about cloud and remote agents' outputs, or None when the question is not about them."""
    q = " ".join(str(question or "").split())
    if not GUARD.search(q) and not NOT_AGENT.search(q) and not DECLARE.search(q):
        return None
    got = _write(factory, q, project, persona)
    if got is not None:
        return got
    if WHY_NOT.search(q):
        return _why_not(factory, project, persona) if project is not None else _across(factory)
    if WAITING.search(q):
        return _did(factory, project, q, only_waiting=True)
    state = STATE.search(q)
    if state and project is not None:
        return _state(project, state)
    if DID.search(q):
        return _did(factory, project, q)
    return None


__all__ = ["CLI_ROUTES", "OPS", "PARITY", "READS", "answer"]
