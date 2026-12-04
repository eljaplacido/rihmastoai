"""Ask Rihma tests a typed connection the way the cockpit's Test connection does, by rule (FR-RCH3).

It sits in the chain after ``upstream_q`` and before ``do_q`` (kernel/assistant_chain.py), and answers only when the
question holds an address-shaped token with a test word right next to it ("test git@github.com:org/app.git", "can
you reach me@build-box", "is db.internal:5432 reachable", "testaa yhteys https://shop.example.com"). A source line
(app.py:40), a part of a path and an e-mail address (unless ssh or reach is said) are not taken, and a token that is
no address gives None (another area answers), so only an address the person asked to test leaves this computer. It
also answers a question about the upstream ("test the upstream"), where the project runs ("is where it runs up") or
where connections can be tested.
A registered machine's name, ``github`` and a project id stay the reachability doctor's (asks_q); a question naming
a registered machine stays the official copy's (MCH); "is where it runs up" is RUN's when the project follows a
deployment. Every answer runs kernel/conn_test.py's same test (a read: no confirmation), says Works, Needs a fix or
Not measured, the steps to fix it, and takes the person to the place that saves it. After a working ssh address
that is not registered it proposes adding the machine; after a failing registered machine, the drafted ask.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import conn_places, conn_test, machines
from kernel.conn_policy import CREDENTIAL, PER_PERSON, ConnRefused

TOKEN = re.compile(r"(?P<t>\w+://[^\s?!,'\"]+|[A-Za-z]:\\[^\s?!,'\"]*|(?<![\w:/])/[\w./~-]+"
                   r"|[\w.+\\-]+@[A-Za-z0-9][\w.-]*(?::[\w./~-]+)?|[A-Za-z0-9][\w.-]*:\d{1,5}\b"
                   r"|[A-Za-z0-9][\w.-]*:[\w.~-]*/[\w./~-]*)")
LEAD = re.compile(r"(?:\b(?:test|check|reach|ping|probe)|\bconnect(?:ion)?\s+to|\btestaa|\btoimiiko"
                  r"|\byhteys)(?:\s+(?:the|a|an|my|this|its|connection|to|into|folder|address|url|repo|repository"
                  r"|host|server|machine|ssh|git|endpoint|database|port|site|yhteys))*\s+\Z", re.I)
ASKS_IS = re.compile(r"\b(?:is|does|whether|if)\s+\Z", re.I)
TRAIL = re.compile(r"\s*(?:reachable|up|online|answer(?:s|ing)?|respond(?:s|ing)?|work(?:s|ing)?)\b", re.I)
CODE_REF = re.compile(r"\.(?:py|pyi|js|mjs|cjs|ts|tsx|jsx|java|kt|go|rs|rb|php|cs|cpp|cc|c|h|hpp|swift|scala|md"
                      r"|json|ya?ml|toml|ini|cfg|html?|css|scss|vue|svelte|sql|txt|sh|ps1|bat|lock)(?::\d+)+\Z", re.I)
EMAILISH = re.compile(r"[^@\s:/]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\Z")
SSH_WORD = re.compile(r"\b(?:ssh|reach|connect|log\s*in|login|testaa|yhteys)\b", re.I)
SAYS = (CREDENTIAL, f"{PER_PERSON} tests in a minute")      # refusals that answer an ask to test
UPSTREAM = re.compile(r"\b(?:test|check)\s+(?:the\s+|its\s+)?upstream\b|\bcan it follow new commits\b"
                      r"|\bis the upstream (?:reachable|up)\b|\btestaa upstream\b", re.I)
RUNS = re.compile(r"\bis where it runs up\b|\btest (?:the|its) (?:site|deployment)\b", re.I)
PLACES_Q = re.compile(r"\bwhere can i test (?:a |the )?connections?\b|\bwhich connections can i test\b"
                      r"|\bmissä (?:voin )?testata yhtey", re.I)


def _out(text: str, nav: dict[str, Any] | None, propose: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": nav, "propose": propose or [], "dropped": [], "sources": [], "by": "rule",
            "matches": ["conn_test"]}


def _nav(place: str, project: Any) -> dict[str, Any]:
    route, control = conn_places.PLACES[place]["where"]
    if "{pid}" in route:
        route = route.replace("{pid}", project.pid) if project is not None else "#/projects"
    return {"route": route, "control": control}


def said(r: dict[str, Any]) -> str:
    """The result in one paragraph: the state, what was found, the steps and the notes."""
    text = f"{r['state_word']}: {r['said']}"
    if r.get("fix"):
        text += " To fix it: " + " ".join(f"({i}) {s}" for i, s in enumerate(r["fix"], 1))
    if r.get("notes"):
        text += " Note: " + "; ".join(r["notes"]) + "."
    return text


def _proposals(factory: Any, r: dict[str, Any], value: str, project: Any, persona: str) -> list[dict[str, Any]]:
    from kernel.asks_chat import _ask_prop

    if r["kind"] == "ssh" and r["state"] == "works":
        host = value.rsplit("@", 1)[-1].lower()
        if machines.resolve(factory, host) is None and machines.NAME.match(host):
            return [{"action": "machine_add", "why": f"Add {host} as a machine, so asks reach it.",
                     "persona": persona, "project": None, "args": {"name": host, "reach": "ssh", "address": value}}]
    if r.get("draft") and project is not None:
        return [_ask_prop(project, r["draft"], persona)]
    return []


def _test(factory: Any, value: str, project: Any, persona: str, kind: str = "auto", place: str | None = None
          ) -> dict[str, Any] | None:
    try:
        r = conn_test.test(factory, value, kind=kind, place=place, project=project, persona=persona, key="chat")
    except ConnRefused as exc:
        if kind == "auto" and not str(exc).startswith(SAYS):
            return None              # a token found in the question that is not an address: another area's
        return _out(f"Not tested: {exc}.", None)
    props = _proposals(factory, r, value, project, persona)
    text = said(r)
    if props and props[0]["action"] == "machine_add":
        text += " Add it as a machine so asks reach it? Confirm it, signed with your name."
    elif props:
        text += (f" I drafted an ask to {r['draft']['to']} on {r['draft']['machine']} with these steps: "
                 "confirm it to send.")
    if r["verdict"] == "not_allowed" and r["kind"] == "folder":
        return _out(text + " IT allows a folder there.", {"route": "#/settings", "control": "allow_folder"})
    return _out(text, _nav(r["place"], project), props)


def _places(factory: Any) -> dict[str, Any]:
    d = conn_places.describe(factory)
    lines = [f"{r['label']} ({'all projects' if r['scope'] == 'platform' else 'this project only'})"
             for r in d["places"]]
    return _out("Test connection is beside every field where a connection is typed: " + "; ".join(lines) + ". "
                "It runs one read-only test and says Works, Needs a fix or Not measured, before you save.",
                {"route": "#/settings", "control": "conn_test"})


def _follows(project: Any) -> bool:
    """Whether the project follows a deployment (FR-DPL1's ``deployments.json``): then RUN answers "is it up"."""
    try:
        return bool((project.read("deployments.json", {}) or {}).get("followed"))
    except (OSError, ValueError, AttributeError):
        return False


def _runs(factory: Any, project: Any, persona: str) -> dict[str, Any] | None:
    if _follows(project):
        return None
    rows = [r for r in conn_places.project_connections(project) if r["place"] == "adopt.base_url"]
    nav = {"route": f"#/p/{project.pid}/destinations", "control": "destinations_where"}
    if not rows:
        return _out("No address is saved for where it runs: add it when you adopt the project (Where it runs today) "
                    "or on Destinations.", nav)
    results = [conn_places.test_saved(factory, project, r, persona=persona) for r in rows[:conn_places.MAX_LIST]]
    return _out(" ".join(said(r) for r in results) + " Destinations' Check now keeps the result.", nav)


def typed(factory: Any, project: Any, persona: str) -> str:
    """Ask Rihma's "test this project's connections" (kernel/ask_do_verbs.py ``test_all``): one line per typed
    connection the inventory does not test, each tested read-only now (4 at a time, 30 s), the first fix first."""
    try:
        got = conn_places.test_all(factory, project, persona=persona)["rows"]
    except (OSError, ValueError, KeyError):
        return ""
    if not got:
        return ""
    got.sort(key=lambda r: {"fix": 0, "not_measured": 1, "works": 2}.get(r["state"], 3))
    return " Also typed for it, tested read-only now: " + " ".join(
        f"{r['label']}: {r['state_word']}, {r['said']}" + (f" Fix: {r['fix'][0]}" if r.get("fix") else "")
        for r in got) + " (Connections, Test this project's connections.)"


def _asked(question: str, m: re.Match[str], token: str) -> bool:
    """Whether the question asks to test this very token: a test word right before it ("test", "can you reach",
    "testaa yhteys") or "is <token> reachable/up". A source line (app.py:40), a part of a path, and an e-mail
    address unless ssh or reach is said, are not addresses to test."""
    before = question[:m.start()]
    if before[-1:] in ("/", "\\") or CODE_REF.search(token):
        return False
    if EMAILISH.match(token) and not SSH_WORD.search(question):
        return False
    return bool(LEAD.search(before) or (ASKS_IS.search(before) and TRAIL.match(question, m.end())))


def _token(question: str, factory: Any) -> str | None:
    """The address-shaped token to test, or None when it is the doctor's or another area's."""
    m = next((x for x in TOKEN.finditer(question) if _asked(question, x, x.group("t").rstrip(".:;)"))), None)
    if m is None:
        return None
    token = m.group("t").rstrip(".:;)")
    rest = question[:m.start()] + " " + question[m.end():]
    if any(machines.get(factory, w) is not None for w in re.findall(r"[\w.-]+", rest.lower())):
        return None              # it names a registered machine besides: the doctor's, or the official copy's (MCH)
    if token.lower() == "github" or token in {p.pid for p in factory.projects()}:
        return None
    return token


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = " ".join(str(question or "").rsplit("\n\nNow: ", 1)[-1].split())
    if not q or q.startswith("[UI focus"):
        return None
    if PLACES_Q.search(q):
        return _places(factory)
    from kernel.asks_chat import _project_of

    here = _project_of(project)
    if UPSTREAM.search(q) or RUNS.search(q):
        if here is None:
            return _out("Open the project first: its upstream and where it runs are the project's.",
                        {"route": "#/projects", "control": None})
        if RUNS.search(q):
            return _runs(factory, here, persona)
        adopted = bool(here.read("adopted.json", None))     # the Watching card, else the project's own sources
        return _test(factory, "upstream", here, persona, "origin", "watch.upstream" if adopted else "sources.upstream")
    token = _token(q, factory)
    return _test(factory, token, here, persona) if token else None


__all__ = ["answer", "said", "typed"]
