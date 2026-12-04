"""The cockpit's routes for the agent bridge and the agent channel (FR-BRG1, FR-CHN1, docs/guides/agentic-help.md).

Reads write nothing: a project's hand-off brief and how each agent takes it, the Agents strip, the channel, and the
factory-wide Agent activity monitor. Writes are signed by a person and persona as the other write routes are (with
access enforced, a persona granted on the project) and recorded by the kernel:

- recording a hand-off a person gave (copy, download, or "Run it with <runner>" when cell runners are in this
  Rihmasto, which files the brief as a change a person accepts before the factory's own builder cell runs it);
- a person's post in the channel (``@analyst`` or ``@verifier`` asks a Rihma agent, answered beside the request
  when a model is asked, so a slow model never holds the write lock);
- confirming or rejecting an agent's proposed answer: confirming answers the question through the Questions view's
  own route (``post_answer``), signed with the person's name, then records the verdict;
- pausing and resuming the channel.
"""

from __future__ import annotations

import threading
from typing import Any

from kernel import agent_bridge as bridge
from kernel import agent_channel as ch
from kernel import agent_writes as writes
from kernel import channel_buttons, channel_consult, channel_guard, channel_rihma
from kernel.copilot_catalog import optional

CATCHING_UP: set[str] = set()   # projects whose unanswered channel messages are being answered now

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"
MID = r"(?P<mid>M-\d{1,9})"
ROUTES = [
    ("GET", rf"/api/projects/{PID}/handoff", "get_handoff"),
    ("POST", rf"/api/projects/{PID}/handoff", "post_handoff"),
    ("GET", rf"/api/projects/{PID}/agents", "get_agents"),
    ("GET", rf"/api/projects/{PID}/channel", "get_channel"),
    ("POST", rf"/api/projects/{PID}/channel", "post_channel"),
    ("POST", rf"/api/projects/{PID}/channel/{MID}/settle", "post_channel_settle"),
    ("POST", rf"/api/projects/{PID}/channel/pause", "post_channel_pause"),
    ("POST", rf"/api/projects/{PID}/channel/resume", "post_channel_resume"),
    ("GET", r"/api/agents", "get_agent_activity"),
]
UNLOCKED: set[str] = set()
VIAS = ("copy", "download", "run", "console")
Reply = tuple[int, dict[str, Any]]


def _server() -> Any:
    from cockpit import server

    return server


def _error(status: int, message: str) -> Exception:
    return _server().ApiError(status, message)


def _text(body: dict[str, Any], key: str, *, required: bool = False, limit: int = 8000) -> str:
    return str(_server()._text(body, key, required=required, limit=limit))


def _runner(factory: Any, pid: str) -> str | None:
    """The builder runner chosen for the project when cell runners are in this Rihmasto, else None."""
    choice = optional("kernel.runners.choice")
    if choice is None:
        return None
    try:
        return str(choice.effective(factory, pid, "builder").get("runner") or "gnomon")
    except Exception:  # noqa: BLE001 - a choice that cannot be read offers no run
        return None


def _not_installed(runner: str | None) -> str | None:
    """Why the chosen builder runner cannot run on this machine (Gnomon is not installed), or None."""
    if runner != "gnomon":
        return None
    from cockpit.server import gnomon_found

    return None if gnomon_found() else ("Gnomon is not installed on this machine, so its builder cell cannot run the "
                                        "work: copy the brief to a coding agent instead, or install Gnomon (Settings "
                                        "> Models says how)")


AGAIN_MIN = 10   # the same brief to the same agent the same way within this many minutes is refused (FR-SWM1)


def _checked(project: Any, b: dict[str, Any], check: Any) -> tuple[dict[str, Any], str]:
    """The brief and its Markdown, with a failing Health check's own section when one is named (FR-HLT2)."""
    if not check:
        return b, bridge.render(b)
    from kernel import health_handoff

    try:
        return health_handoff.with_check(project, b, health_handoff.valid(check))
    except (KeyError, ValueError) as exc:
        raise _error(400, str(exc.args[0] if exc.args else exc)) from None


def _not_again(project: Any, to: str, via: str, sha: str) -> None:
    """Refuse a hand-off that repeats one given minutes ago, naming it: repeated clicks made three identical hand-offs
    that read as three pieces of work."""
    import datetime as dt

    now = dt.datetime.fromisoformat(project.factory.clock.stamp().replace("Z", "+00:00"))
    for rec in reversed(project.ledger().of_kind("agent_handoff")):
        ev = rec.get("event") or {}
        pl = ev.get("payload") or {}
        try:
            at = dt.datetime.fromisoformat(str(ev.get("at")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if (now - at).total_seconds() > AGAIN_MIN * 60:
            return
        if (pl.get("to"), pl.get("via"), pl.get("sha256")) == (to, via, sha):
            raise _error(409, f"Already handed: {pl.get('message')} at {str(ev.get('at'))[11:16]}, the same brief to "
                              "the same agent. The Swarm shows whether it was picked up; send it live from there.")


class BridgeRoutes:
    """Mixed into the cockpit's Api: it has ``server``, ``factory``, ``_who``, ``_project`` and ``post_answer``."""

    server: Any
    factory: Any

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _signer(self, body: dict[str, Any], pid: str) -> tuple[str, str]:
        person, persona = self._who(body, pid)
        _server()._require_person(person, persona)
        return person, persona

    # reads

    def get_handoff(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        to = query.get("to") or "generic"
        if to not in bridge.AGENTS:
            raise _error(400, f"to is one of {', '.join(bridge.AGENTS)}")
        try:
            b = bridge.brief(project, change=query.get("change") or None)
        except (KeyError, ValueError) as exc:
            raise _error(400, str(exc.args[0] if exc.args else exc)) from None
        b, markdown = _checked(project, b, query.get("check"))
        runner = _runner(self.factory, pid)
        label = (optional("kernel.runners").label_of(runner) if runner else None)
        missing = _not_installed(runner)
        return 200, {"brief": b, "markdown": markdown, "agents": bridge.AGENTS,
                     "use": bridge.for_agent(self.factory, project, b, to=to, operator=query.get("person") or
                                             "<your name>", persona=query.get("persona") or "developer"),
                     "run": {"available": runner is not None and missing is None, "runner": runner, "label": label,
                             "why_not": missing if runner else "cell runners are not in this Rihmasto yet"}}

    def get_agents(self, pid: str, **_: object) -> Reply:
        return 200, writes.activity(self._project(pid))

    def get_channel(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        try:
            rows = ch.messages(project, since=query.get("since") or None, thread=query.get("thread") or None)
        except ch.ChannelRefused as exc:
            raise _error(400, str(exc)) from None
        self._catch_up(project, pid)   # a message left unanswered (a restart, a crash) is answered now
        doc = ch.read(project)
        threads = sorted({m["thread"] for m in doc["messages"]})
        rows = channel_buttons.live(project, rows)   # buttons on the latest answer, none stale (FR-CHN3)
        return 200, {"project": pid, "messages": rows, "paused": doc.get("paused"), "threads": threads or [ch.MAIN],
                     "kinds": list(ch.KINDS), "model": getattr(self.server, "assistant_model", None) is not None,
                     "head": channel_consult.head(project)}   # what it is for, who is connected (FR-CHN2)

    def _catch_up(self, project: Any, pid: str) -> None:
        """Answer what still waits for Rihma: by rule at once without a model, in the background with one."""
        if not channel_rihma.unanswered(project) or pid in CATCHING_UP:
            return
        model = getattr(self.server, "assistant_model", None)
        if model is None:
            channel_rihma.catch_up(project)
            return
        CATCHING_UP.add(pid)

        def run() -> None:
            try:
                channel_rihma.catch_up(project, model=model)
            finally:
                CATCHING_UP.discard(pid)
        threading.Thread(target=run, name=f"channel-catch-up-{pid}", daemon=True).start()

    def get_agent_activity(self, **_: object) -> Reply:
        return 200, ch.monitor(self.factory)

    # writes

    def post_handoff(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        person, persona = self._signer(body, pid)
        to, via = _text(body, "to", limit=16) or "generic", _text(body, "via", limit=16) or "copy"
        if to not in bridge.AGENTS or via not in VIAS:
            raise _error(400, f"to is one of {', '.join(bridge.AGENTS)}; via one of {', '.join(VIAS)}")
        review = _text(body, "change", limit=16).upper().startswith("RW-")    # an agent review (FR-ARV1)
        if review and via == "run":
            raise _error(409, "A review is not built: hand it to a coding agent (copy, download or run it live in "
                              "Console)")
        try:
            b = bridge.brief(project, change=_text(body, "change", limit=16) or None)
        except (KeyError, ValueError) as exc:
            raise _error(400, str(exc.args[0] if exc.args else exc)) from None
        b, markdown = _checked(project, b, _text(body, "check", limit=60))   # a failing check's own (FR-HLT2)
        _not_again(project, to, via, bridge.digest(markdown))   # one hand-off, not three (FR-SWM1)
        card, runner = None, None
        if via == "run":
            runner = _runner(self.factory, pid)
            if runner is None:
                raise _error(409, "Run it with a runner needs cell runners, which are not in this Rihmasto yet")
            missing = _not_installed(runner)
            if missing:                     # said before anything is filed, never a card that cannot run
                raise _error(409, missing[0].upper() + missing[1:] + ".")
            from kernel.change import submit, triage

            text = (f"Deliver with the factory's builder cell ({runner}): {b['goal'][:300]}\n\n" + markdown)
            card = submit(project, persona=persona, person=person, text=text[:20000])
            triage(project, card["id"], model=None)
        if b.get("check"):                # the ledger's agent_handoff names the check (FR-HLT2)
            msg = __import__("kernel.health_handoff", fromlist=["record"]).record(
                project, b, markdown, to=to, person=person, persona=persona, via=via,
                filed=card["id"] if card else None, runner=runner)
        else:
            msg = bridge.record(project, b, to=to, person_name=person, persona=persona, via=via,
                                filed=card["id"] if card else None, runner=runner)
        if review:                       # the review's ask reads delivered by copy (FR-ARV1-AC-3)
            __import__("kernel.agent_review", fromlist=["handed"]).handed(project, b["change"]["id"], via)
        return 201, {"message": msg, "card": card["id"] if card else None}

    def post_channel(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        person, persona = self._signer(body, pid)
        text = _text(body, "text", required=True)
        kind = _text(body, "kind", limit=16) or ("question" if ch.MENTION.search(text) else "note")
        refs = body.get("refs") if isinstance(body.get("refs"), dict) else None
        try:
            msg = ch.post(project, author=ch.person(person, persona), kind=kind, text=text,
                          thread=_text(body, "thread", limit=41) or None, refs=refs)
        except ch.ChannelRefused as exc:
            raise _error(400, str(exc)) from None
        model = getattr(self.server, "assistant_model", None)
        answer = None
        if channel_rihma.addressed(msg) and model is not None:
            threading.Thread(target=channel_rihma.reply, args=(project, msg), kwargs={"model": model},
                             name=f"channel-{pid}-{msg['id']}", daemon=True).start()
        elif channel_rihma.addressed(msg):    # answered once: a poll may have answered it first (FR-CHN3)
            answer = channel_rihma.reply(project, msg) or channel_guard.answer_of(project, msg["id"])
        return 201, {"message": msg, "answer": answer, "pending": answer is None and model is not None
                     and channel_rihma.addressed(msg) is not None,
                     "said": channel_guard.said(project, msg, answer)}   # what happened, for Ask Rihma (FR-CHN3)

    def post_channel_settle(self, pid: str, mid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        person, persona = self._signer(body, pid)
        verdict = _text(body, "verdict", required=True, limit=16)
        try:
            msg = ch.get(project, mid)
        except ch.ChannelRefused as exc:
            raise _error(404, str(exc)) from None
        if msg["kind"] != "proposal" or msg.get("state") != "open":
            raise _error(409, f"{mid} is not an open proposal")
        answered = None
        if verdict == "confirm":
            qid = ((msg.get("refs") or {}).get("questions") or [None])[0]
            if not qid:
                raise _error(409, f"{mid} names no question")
            text = _text(body, "text", limit=4000) or writes.proposal_text(msg)
            _, answered = self.post_answer(pid, qid, {"text": text, "person": person,   # type: ignore[attr-defined]
                                                      "persona": persona})
        try:
            settled = ch.settle(project, mid, verdict=verdict, person_name=person, persona=persona,
                                note=_text(body, "note", limit=500))
        except ch.ChannelRefused as exc:
            raise _error(400, str(exc)) from None
        return 200, {"message": settled, "answered": answered}

    def post_channel_pause(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        person, persona = self._signer(body, pid)
        try:
            return 200, {"paused": ch.pause(project, person_name=person, persona=persona,
                                            reason=_text(body, "reason", limit=500))}
        except ch.ChannelRefused as exc:
            raise _error(409, str(exc)) from None

    def post_channel_resume(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        project = self._project(pid)
        person, persona = self._signer(body, pid)
        try:
            released = ch.resume(project, person_name=person, persona=persona)
        except ch.ChannelRefused as exc:
            raise _error(409, str(exc)) from None
        model = getattr(self.server, "assistant_model", None)
        asked = [m for m in released if channel_rihma.addressed(m)]
        if asked:                                   # what waited is answered now, in order, beside the request
            threading.Thread(target=lambda: [channel_rihma.reply(project, m, model=model) for m in asked],
                             name=f"channel-{pid}-resume", daemon=True).start()
        return 200, {"released": [m["id"] for m in released]}
