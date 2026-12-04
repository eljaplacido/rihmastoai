"""Ask Rihma about notification channels (FR-NOT1), by rule and without a model.

- "why wasn't I alerted when the check failed?", "why was nobody told?": answered from kernel/notify_setup.py state:
  no channel, so N alerts became square signals, with Set up a notification channel as the next step; with a
  channel, which one reaches the project and its last test;
- "send failure alerts to Slack", "add a Teams channel for this project", "set up a notification channel": an
  ``add_channel`` proposal IT confirms, naming the environment variable to set (never an address) and the scope
  (every project, or this project only);
- "test the channel" (or "test SUB-002"): a ``test_channel`` proposal;
- "switch the automations to the channel": a ``switch_to_channel`` proposal for those that log a square signal.

Another persona is told that IT adds channels, with the ask to IT left to them. Confirm sends the cockpit's own signed
request (``OPS``, kernel/assistant_ops.py).
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "add_channel": ("Add a notification channel", "POST", "/api/notify/channels", ("sink",),
                    ("sink", "url_env", "url", "secret_env", "projects", "personas"), "notify_setup"),
    "test_channel": ("Send a test notice through a channel", "POST", "/api/notify/channels/{subscription}/test",
                     ("subscription",), (), "notify_test"),
    "switch_to_channel": ("Switch the automations from square signals to the channel", "POST", "/api/notify/switch",
                          (), ("automations",), "notify_switch"),
}
WHY_NOT = re.compile(r"\bwhy\b[^?.!]{0,40}(?:\bnot\b|n'?t\b|\bnobody\b|\bno\s+one\b)[^?.!]{0,30}\b(?:alert|told|notif|"
                     r"warn|messag)\w*|\bwho\s+(?:is|gets?)\s+(?:told|alerted|notified)\b|\bwhere\s+do\s+(?:the\s+)?"
                     r"(?:alerts|notifications)\s+go\b", re.I)
SINK = re.compile(r"\b(teams|slack|webhook|e-?mail)\b", re.I)
ADD = re.compile(r"\b(?:send|route|deliver)\b[^?.!]{0,40}\b(?:alerts?|notifications?|notices?)\b[^?.!]{0,20}\bto\b|"
                 r"\b(?:add|set\s*up|create|connect)\b[^?.!]{0,30}\b(?:notification\s+)?channel\b|"
                 r"\b(?:add|set\s*up)\b[^?.!]{0,10}\b(?:a\s+)?(?:teams|slack|webhook)\b", re.I)
TEST = re.compile(r"\btest\b[^?.!]{0,20}\b(?:the\s+)?(?:notification\s+)?(?:channel|SUB-\d{3,6})\b", re.I)
SWITCH = re.compile(r"\b(?:switch|move|upgrade)\b[^?.!]{0,40}\b(?:automations?|signals?)\b[^?.!]{0,30}\b"
                    r"(?:channel|notify|notifications?)\b", re.I)
AGENT = re.compile(r"\bagent\s+channel\b|\bchannel\s+(?:post|pause)\b", re.I)
SUB_ID = re.compile(r"\b(SUB-\d{3,6})\b", re.I)
THIS = re.compile(r"\bthis\s+project\b|\bfor\s+(?:the\s+)?project\b|\bonly\s+here\b", re.I)


def _route(project: Any) -> str:
    return f"#/p/{project.pid}/automations" if project is not None and not project.pid.startswith("_") \
        else "#/automations"


def _out(text: str, project: Any, control: str, propose: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    route = _route(project)
    pid = project.pid if project is not None else None
    open_it = {"action": "open", "args": {"route": route}, "why": "Open Automations, where channels are set up",
               "project": pid}
    return {"answer": text, "navigate": {"route": route, "control": control}, "propose": [*(propose or []), open_it],
            "dropped": [], "sources": [], "by": "rule", "matches": [control]}


def _act(factory: Any, op: str, args: dict[str, Any], persona: str, project: Any, summary: str) -> list:
    from kernel import assistant_ops

    if persona != "it":
        return [{"action": "say", "why": f"{summary}: IT adds and tests notification channels; switch to IT, or ask "
                                         "IT in Ask Rihma's asks"}]
    found = assistant_ops.proposal(factory, op, args, persona=persona, project=None, summary=summary)
    return [found | {"why": summary}] if found else []


def _why_not(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import notify_setup

    st = notify_setup.state(factory, project if project is not None and not project.pid.startswith("_") else None,
                            persona=persona)
    if st["has_channel"]:
        rows = "; ".join(f"{c['id']} ({c['words']}, {c['scope']}"
                         + (f", {c['variable']} not set here" if c["variable_set"] is False else "")
                         + (f", last test {c['last_test']['outcome']}" if c.get("last_test") else ", never tested")
                         + ")" for c in st["channels"])
        extra = (f" {len(st['switchable'])} automation(s) still log square signals instead: switch them."
                 if st["switchable"] else "")
        prop = _act(factory, "test_channel", {"subscription": st["channels"][0]["id"]}, persona, project,
                    f"Test {st['channels'][0]['id']}")
        return _out(f"Alerts go to: {rows}.{extra}", project, "notify_test", prop)
    n = len(st["waiting"])
    lines = "; ".join(w["what"] for w in st["waiting"][:3])
    text = (f"Nobody was told because no notification channel exists: {n} alert(s) go to the Square as signals"
            + (f" ({lines})" if lines else "") + ". Next: set up a notification channel (Teams, Slack, a webhook "
            "or email)." if n else "No notification channel exists yet, and no automation waits for one: an alert "
            "you set up now would only log a square signal. Next: set up a notification channel.")
    return _out(text, project, "notify_setup",
                _act(factory, "add_channel", {"sink": "teams", "url_env": "TEAMS_URL"}, persona, project,
                     "Add a Teams channel named by TEAMS_URL, for every project"))


def _add(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any]:
    found = SINK.search(question)
    sink = found.group(1).lower().replace("-", "") if found else "teams"
    own = project is not None and not project.pid.startswith("_") and bool(THIS.search(question))
    args: dict[str, Any] = {"sink": sink}
    if sink in ("teams", "slack"):
        args["url_env"] = f"{sink.upper()}_URL"
    elif sink == "webhook":
        args.update(url_env="WEBHOOK_URL", secret_env="WEBHOOK_SECRET")
    else:
        return _out("An email channel names IT's mail relay, a sender and recipients: open Set up a notification "
                    "channel and fill them in (a password only by its variable's name).", project, "notify_setup")
    if own:
        args["projects"] = [project.pid]
    scope = f"this project only ({project.pid})" if own else "every project"
    names = " and ".join(v for v in (args.get("url_env"), args.get("secret_env")) if v)
    text = (f"I can add a {sink} channel for {scope}. Rihmasto never stores the address: set {names} on this machine "
            "(the address goes in the variable), then Test it.")
    return _out(text, project, "notify_setup",
                _act(factory, "add_channel", args, persona, project, f"Add a {sink} channel ({scope}), by {names}"))


def _test(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any]:
    from kernel import notify_setup

    chans = notify_setup.channels(factory)
    named = SUB_ID.search(question)
    sub = named.group(1).upper() if named else (chans[0]["id"] if chans else None)
    if sub is None:
        return _why_not(factory, project, persona)
    if not any(c["id"] == sub for c in chans):
        return _out(f"There is no active channel {sub}.", project, "notify_test")
    return _out(f"A test sends one notice through {sub} and says delivered or failed (no address is shown).",
                project, "notify_test", _act(factory, "test_channel", {"subscription": sub}, persona, project,
                                             f"Send a test notice through {sub}"))


def _switch(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import notify_setup

    rows = notify_setup.fallbacks(factory)
    if not rows:
        return _out("No automation logs a square signal for want of a channel: nothing to switch.", project,
                    "notify_switch")
    if not notify_setup.channels(factory):
        return _why_not(factory, project, persona)
    ids = [r["id"] for r in rows]
    return _out(f"{len(ids)} automation(s) log square signals: {', '.join(ids)}. Switched, each notifies the channel "
                "that reaches its project, signed by you.", project, "notify_switch",
                _act(factory, "switch_to_channel", {"automations": ids}, persona, project,
                     f"Switch {len(ids)} automation(s) to the channel"))


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = question or ""
    if AGENT.search(q):            # the agent channel is the bridge's (kernel/bridge_chat.py), not a notice sink
        return None
    if TEST.search(q):
        return _test(factory, q, project, persona)
    if SWITCH.search(q):
        return _switch(factory, project, persona)
    if ADD.search(q):
        return _add(factory, q, project, persona)
    if WHY_NOT.search(q):
        return _why_not(factory, project, persona)
    return None


__all__ = ["OPS", "answer"]
