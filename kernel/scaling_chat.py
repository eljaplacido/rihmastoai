"""Ask Rihma and scaling beyond one machine: "can Rihmasto run on several machines / for a team / scale?"

Answered by rule from the home's real state, never a description of a page: the access mode (solo, team, or IT's
access file, kernel/team.py), whether IT's sign-in proxy is set (kernel/access.py), the machines registered
(kernel/machines.py) and what is per machine today, with the next step for that state and the guide
(docs/guides/scaling.md). Reading only: nothing is written.
"""

from __future__ import annotations

import contextlib
import re
from typing import Any

GUIDE = "docs/guides/scaling.md"
LOOPBACK = "127.0.0.1"   # the one address cockpit/server.py binds (its LOOPBACK; a test holds them equal)
_MANY = r"(?:several|multiple|many|more than one|two|other|different)"
_HOSTS = r"(?:machines?|servers?|hosts?|computers?|nodes?|boxes)"
# Rihmasto itself must be what is scaled or run across machines: a product's scale, the font scale, a team's tool
# or a plan's readiness are other rules' questions.
_SUBJECT = re.compile(r"\b(?:rihmasto|the cockpit|this (?:cockpit|home|factory)|it)\b", re.I)
_SCALING = re.compile(
    rf"\b(?:scal(?:e|es|ing|ability|able)\b(?!\s+(?:of|from)\s+\d)|beyond one {_HOSTS}\b|"
    rf"(?:on|across|over|to) {_MANY} {_HOSTS}\b|high[- ]availability|failover|"
    rf"(?:run|use|work|host|serve)\w*\b.{{0,30}}\bfor (?:a |my |our |the )?(?:whole |entire )?"
    rf"(?:team|company|organi[sz]ation)\b)",
    re.I)
# Said of the platform only, so no subject is needed: "is there high availability?", "a shared database?".
_PLATFORM = re.compile(r"\b(?:high[- ]availability|failover|shared database|multi[- ]?(?:writer|node|host)|"
                       rf"beyond one {_HOSTS})\b", re.I)
# Questions another rule owns: a scale in Insights or an assessment score, a machine's own test, the font or theme,
# where cells run, a product's deployment, API, users or a tool to build.
_NOT = re.compile(r"\b(?:score|rating|scale of|on a scale|test (?:the )?machine|add (?:a|my) machine|font|text|"
                  r"theme|cells?|product|api|users?|build|deployments?)\b", re.I)
_MODE_SAID = {
    "solo": "solo: one person holds every persona",
    "team": "team mode: each person signs as themselves",
    "it": "IT's access file: access is enforced through IT's identity provider",
}


def asks(question: str) -> bool:
    q = str(question or "")
    if _NOT.search(q):
        return False
    return bool(_PLATFORM.search(q) or (_SCALING.search(q) and _SUBJECT.search(q)))


def facts(factory: Any) -> dict[str, Any]:
    """The home's real state that decides the answer. Unreadable parts are 'not known', never guessed."""
    from kernel import access, machines, team

    out: dict[str, Any] = {"mode": "not known", "proxy": None, "machines": []}
    with contextlib.suppress(OSError, ValueError):
        out["mode"] = team.mode(factory)
    try:
        acc = access.load(factory)
        out["proxy"] = acc.proxy.origin if acc.enforced and acc.proxy is not None else None
    except (OSError, ValueError, access.AccessRefused):
        pass
    with contextlib.suppress(OSError, ValueError, KeyError):
        out["machines"] = [m["name"] for m in machines.listed(factory)]
    return out


def answer(factory: Any, question: str, project: Any, persona: str) -> dict | None:
    if not asks(question):
        return None
    f = facts(factory)
    mode = f["mode"]
    lines = [f"Access here: {_MODE_SAID.get(mode, 'not known (the team file could not be read)')}."]
    lines.append(f"IT's sign-in proxy: {f['proxy']}." if f["proxy"] else
                 "IT's sign-in proxy: none set. A trusted HTTPS front (rihmasto-cockpit --public-origin) is a "
                 "start option of the cockpit, not kept in the home, so I cannot see it from here.")
    names = f["machines"]
    lines.append(f"Machines registered: {len(names)} ({', '.join(names[:8])})." if names else
                 "Machines registered: none yet.")
    lines.append(f"What stays on one machine: one home folder, one cockpit process bound to {LOOPBACK}, hash-"
                 "chained ledgers and local file locks, so two hosts must never write one home. People, coding "
                 "agents and deployments can be anywhere.")
    lines.append("No shared database, no high availability and no second writer yet; back the home up yourself.")
    lines.append("Next: " + _next(mode, f["proxy"], names) + f" The whole picture: {GUIDE}.")
    nav = ({"route": "#/settings", "control": "machines_page"} if mode != "solo" or names else
           {"route": "#/settings", "control": "people_mode"})
    return {"answer": "\n".join(lines), "navigate": nav, "propose": [], "dropped": [],
            "sources": [GUIDE, "the team file", "the access file", "the machines list"], "by": "map",
            "matches": ["about_help", nav["control"]]}


def _next(mode: str, proxy: str | None, machines: list[str]) -> str:
    """The step for the access state, then the step for the machines."""
    if mode == "solo":
        first = ("to bring people in, choose team mode in Settings > People and access, then put an HTTPS front "
                 "(--public-origin) or IT's identity-aware proxy in front of the cockpit.")
    elif mode == "team" and not proxy:
        first = ("people reach this cockpit through an HTTPS front or an SSH tunnel; for verified identities, IT "
                 "sets up the identity-aware proxy (docs/guides/access.md).")
    else:
        first = "anchor the ledger to a witness (rihmasto ledger anchor) so a restored home can be checked."
    then = ("add the computers where your coding agents work in Settings > Machines and press Test connection, so "
            "asks reach them." if not machines else "press Test connection on each machine in Settings > Machines.")
    return f"{first} Then {then}"


__all__ = ["GUIDE", "LOOPBACK", "answer", "asks", "facts"]
