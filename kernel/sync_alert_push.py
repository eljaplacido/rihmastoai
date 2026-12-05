"""Sync alerts pushed, not only pulled (FR-SYN1): a new alert is recorded once, a cleared one once, and a critical one
is told where IT said to tell it.

``round(factory)`` reads every project's live alerts as the bell does (kernel/agent_drift.py ``investigate_sync``,
kept: no project is read twice a minute) and compares the critical and warning ones with the alerts it saw last
time (``ops/sync_alerts_seen.json`` in Rihmasto's own records of the project, never in its folders):

- a new one is logged ``sync_alert_raised``, a gone one ``sync_alert_cleared``, ids only (its kind, severity and
  environment): no title, no detail, so no free text crosses the edge. kernel/events.py types them
  ``sync.alert_raised`` and ``sync.alert_cleared``, so a relay webhook subscription receives them as any event;
- blocker-only push: a **critical** one also goes, as a notice with one link to its place in the cockpit, to the
  Teams, Slack and email subscriptions of the relay that serve one of its personas (and the project, when they
  name projects), and to the Telegram group when IT configured it. A warning is recorded, never pushed. Deploy
  rows never go to the agent channel from here: the destinations' own round posts there. Each push is logged
  ``sync_alert_pushed`` with its outcome. While an autopilot run binds the project to a sandbox, only the
  subscriptions IT marked as sandbox receivers are told (the relay's own rule): the others and Telegram are
  ``held``. The alerts seen are written before any push, so a send that breaks never raises one twice.

The cockpit's checks ticker calls ``maybe_round`` (cockpit/health_routes.py), at most every ``EVERY`` seconds; the
first round comes one interval after the cockpit starts, so starting it writes nothing, and a round over a calm
project writes nothing either (no record of no alerts).
"""

from __future__ import annotations

import hashlib
import http.client
import smtplib
import threading
import time
import traceback
from collections.abc import Callable, Mapping
from typing import Any

SEEN = "ops/sync_alerts_seen.json"
EVERY = 300.0
RECORDED = ("critical", "warning")
OPEN_LABEL = "Open in Rihmasto"
# How a send breaks: the network, a broken answer (http.client's own are not OSError), the mail hand-over.
SEND_ERRORS = (OSError, ValueError, KeyError, smtplib.SMTPException, http.client.HTTPException)
_last: dict[str, float] = {}
_lock = threading.Lock()


def key_of(alert: dict[str, Any]) -> str:
    """An alert's identity across reads: its kind, environment, severity and whether it blocks, not its words."""
    return ":".join([str(alert.get("category") or ""), str(alert.get("environment") or ""),
                     str(alert.get("severity") or ""), "b" if alert.get("blocking") else "n"])


def _ids(alert: dict[str, Any]) -> dict[str, Any]:
    out = {"id": key_of(alert), "category": alert.get("category"), "severity": alert.get("severity")}
    return out | ({"environment": alert["environment"]} if alert.get("environment") else {})


def _current(factory: Any, project: Any) -> dict[str, dict[str, Any]]:
    from kernel import agent_drift

    data = agent_drift.investigate_sync(factory, project, fresh=False, solo=False)
    return {key_of(a): a for a in data.get("alerts") or [] if a.get("severity") in RECORDED}


def _notice(factory: Any, alert: dict[str, Any]) -> dict[str, Any]:
    from kernel import notices, relay

    base = relay.config(factory)["cockpit"].rstrip("/")
    digest = hashlib.sha256(f"{alert['project']}\n{key_of(alert)}\n{factory.clock.stamp()}".encode()).hexdigest()
    return {"digest": True, "event_id": f"msg_{digest[:32]}", "project": alert["project"],
            "headline": notices.defang(f"Critical sync alert: {alert['title']}")[:200],
            "detail": notices.defang(f"{alert.get('detail') or ''} Project {alert['project']}.").strip()[:400],
            "link": base + "/" + str(alert.get("route") or f"#/p/{alert['project']}/overview"),
            "open_label": OPEN_LABEL}


def _serves(sub: dict[str, Any], alert: dict[str, Any]) -> bool:
    from kernel.relay import NOTICE_SINKS

    if sub.get("sink") not in NOTICE_SINKS:
        return False
    if sub.get("projects") and alert["project"] not in sub["projects"]:
        return False
    return bool(set(sub.get("personas") or []) & set(alert.get("personas") or []))


class Senders:
    """How notices leave: the relay's own HTTP post and mail hand-over, or stand-ins in tests."""

    def __init__(self, environ: Mapping[str, str] | None = None, post: Callable[..., int] | None = None,
                 send: Callable[..., None] | None = None, telegram_post: Callable[..., Any] | None = None) -> None:
        import os

        from kernel import relay

        self.env = os.environ if environ is None else environ
        self.post = post or relay.post_json
        self.send = send or relay.smtp_send
        self.telegram_post = telegram_post


def _to_sink(factory: Any, sub: dict[str, Any], notice: dict[str, Any], s: Senders) -> tuple[str, int | None]:
    from kernel import events, notices, relay

    if any(n and not s.env.get(n) for n in (sub.get("url_env"), (sub.get("mail") or {}).get("password_env"))):
        return "not configured", None
    try:
        if sub["sink"] == "email":
            mail = sub["mail"]
            s.send(mail, notices.render_email(notice, sender=mail["from"], to=mail["to"], now=factory.clock.now()),
                   s.env)
            return "delivered", 250
        url = s.env.get(sub.get("url_env") or "", "")
        render = notices.render_teams if sub["sink"] == "teams" else notices.render_slack
        status = s.post(relay.check_url(url), events.encode(render(notice)), {"Content-Type": "application/json"})
    except SEND_ERRORS as exc:
        return f"failed: {type(exc).__name__}", None
    return ("delivered" if status is not None and 200 <= status < 300 else "failed"), status


def _to_telegram(factory: Any, notice: dict[str, Any], s: Senders) -> dict[str, Any]:
    from kernel import telegram_bot

    row: dict[str, Any] = {"subscription": "telegram", "sink": "telegram"}
    try:
        sent = telegram_bot.send_message(factory, f"{notice['headline']}\n{notice['detail']}\n{notice['link']}",
                                         environ=s.env, post=s.telegram_post)
    except SEND_ERRORS as exc:
        return row | {"outcome": f"failed: {type(exc).__name__}", "status": None}
    return row | {"outcome": sent["outcome"], "status": sent.get("status")}


def push(factory: Any, project: Any, alert: dict[str, Any], s: Senders) -> list[dict[str, Any]]:
    """A critical alert told to the notice sinks that serve it and to Telegram; each outcome logged. While an
    autopilot run binds the project to a sandbox (kernel/autopilot.py ``outbound_hold``, as the relay holds its
    events), only a subscription IT marked as a sandbox receiver is told; the others and Telegram are ``held``."""
    from kernel import relay, telegram_bot
    from kernel.autopilot import outbound_hold

    notice = _notice(factory, alert)
    out = []
    for sub in relay.subscriptions(factory):
        if _serves(sub, alert):
            outcome, status = ("held", None) if outbound_hold(project, sub) else _to_sink(factory, sub, notice, s)
            out.append({"subscription": sub["id"], "sink": sub["sink"], "outcome": outcome, "status": status})
    if telegram_bot.config(factory, s.env)["configured"]:
        held = outbound_hold(project, {"id": "telegram"}) is not None
        out.append({"subscription": "telegram", "sink": "telegram", "outcome": "held", "status": None} if held
                   else _to_telegram(factory, notice, s))
    for row in out:
        project.log("sync_alert_pushed", {**_ids(alert), **row})
    return out


def _raise(factory: Any, project: Any, alert: dict[str, Any], s: Senders) -> int:
    """A new alert recorded; a critical one pushed. How many sinks it was delivered to."""
    project.log("sync_alert_raised", _ids(alert))
    if alert.get("severity") != "critical":
        return 0
    return sum(1 for r in push(factory, project, alert, s) if r["outcome"] == "delivered")


def _gone(key: str, seen: dict[str, Any]) -> dict[str, Any]:
    return {"id": key, **{f: seen[f] for f in ("category", "severity", "environment") if seen.get(f)}}


def project_round(factory: Any, project: Any, s: Senders) -> dict[str, int]:
    """One project's alerts against those seen last: raised, cleared and pushed, each recorded once."""
    seen = project.read(SEEN, None) or {}
    before = dict(seen.get("alerts") or {})
    now = _current(factory, project)
    raised = [k for k in now if k not in before]
    cleared = [k for k in before if k not in now]
    # Only a change is written (a calm project's round writes nothing: no record of no alerts), and first, so a push
    # that breaks never has the same alert raised again.
    if raised or cleared:
        project.write(SEEN, {"at": factory.clock.stamp(), "alerts": {k: _ids(a) for k, a in now.items()}})
    pushed = sum(_raise(factory, project, now[k], s) for k in raised)
    for k in cleared:
        project.log("sync_alert_cleared", _gone(k, before[k]))
    return {"raised": len(raised), "cleared": len(cleared), "pushed": pushed}


def round(factory: Any, *, environ: Mapping[str, str] | None = None, post: Callable[..., int] | None = None,
          send: Callable[..., None] | None = None, telegram_post: Callable[..., Any] | None = None) -> dict[str, Any]:
    """Every live project's alerts compared with those seen last: the counts raised, cleared and pushed."""
    from kernel.learn import FACTORY_PID

    s = Senders(environ, post, send, telegram_post)
    total = {"projects": 0, "raised": 0, "cleared": 0, "pushed": 0}
    for p in factory.projects():
        if p.pid == FACTORY_PID or p.pid.startswith("_") or p.meta.get("archived"):
            continue
        try:
            got = project_round(factory, p, s)
        except Exception:   # noqa: BLE001 - one project's broken round never stops the other projects'
            traceback.print_exc()
            continue
        total["projects"] += 1
        for k, v in got.items():
            total[k] += v
    return total


def maybe_round(factory: Any, *, every: float = EVERY) -> dict[str, Any] | None:
    """A round when the last one on this home is ``every`` seconds old or more; None when it is not due. The first
    call on a home only starts the clock: starting the cockpit writes nothing, its first round comes ``every``
    seconds later."""
    home = str(factory.home)
    with _lock:
        now = time.monotonic()
        if now - _last.setdefault(home, now) < every:
            return None
        _last[home] = now
    return round(factory)


__all__ = ["EVERY", "SEEN", "key_of", "maybe_round", "project_round", "push", "round"]
