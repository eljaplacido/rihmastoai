"""A request to act asked with no project open (FR-ASK1, SW-ask-5): "run the secret scan again", "turn on the tests
check", "run all checks", "fix the CI check", "read the automatic checks from GitHub", "create a task to ...".

Never only the way pointed, never "open a project first": the project the words name gets the answer it gets inside
that project; with one live project, that one does. With several, the request is answered for each live project it
applies to (to turn a check on, the ones where it is off; else the ones with it on or failing; else every one), each
with its own proposal, signed for that project, to confirm the one meant. Reading only: every write is a proposal for
the person to confirm.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.govern_reads import title as _title

SHOWN = 4


def _acts(q: str) -> bool:
    """Whether the words ask to act on checks or to make a task, as a project's request would."""
    from kernel import ask_do, ask_do_more, ask_do_verbs

    if ask_do.RUN_ALL.search(q) or ask_do_more.TASK.search(q) or ask_do_verbs.CI_READ.search(q):
        return True
    verbs = (ask_do.ENABLE, ask_do.FIX, re.compile(ask_do.RUN, re.I), ask_do_verbs.DISABLE)
    return bool(ask_do.named_checks(q)) and any(rx.search(q) for rx in verbs)


def _in(factory: Any, q: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The answer the request gets inside ``project`` (kernel/ask_do.py, then kernel/ask_do_verbs.py)."""
    from kernel import ask_do, ask_do_verbs

    return ask_do.answer(factory, q, project, persona) or ask_do_verbs.answer(factory, q, project, persona)


def _applies(project: Any, keys: list[str]) -> bool:
    """A project a request about ``keys`` applies to: one of them is on there, or failing."""
    from kernel.checks.health import project_health

    try:
        rows = project_health(project)["checks"]
    except (OSError, ValueError, KeyError):
        return False
    return any(r["check"] in keys for r in rows)


def _off(project: Any, keys: list[str]) -> bool:
    """A project a request to turn ``keys`` on applies to: none of them is on there yet."""
    from kernel.checks import store

    try:
        return not set(keys) & set(store.enabled(project))
    except (OSError, ValueError, KeyError):
        return False


def _fits(q: str, project: Any, keys: list[str]) -> bool:
    """Turn on: the projects where the check is off; run, fix or turn off: where it is on or failing."""
    from kernel import ask_do, ask_do_verbs

    if ask_do.ENABLE.search(q) and not ask_do_verbs.DISABLE.search(q):
        return _off(project, keys)
    return _applies(project, keys)


def _made(got: dict[str, Any]) -> list[dict[str, Any]]:
    return [x for x in got.get("propose") or [] if x.get("action") != "open"]


def _line(project: Any, got: dict[str, Any]) -> str:
    """One project's part of the answer: what is proposed for it, else the first sentence of its answer."""
    made = _made(got)
    names = [str((x.get("args") or {}).get("summary") or x.get("summary") or x.get("action")) for x in made]
    return f"{_title(project)}: " + ("; ".join(names) if names else str(got["answer"]).split(". ")[0].rstrip("."))


def _each(factory: Any, q: str, persona: str, fit: list[Any]) -> dict[str, Any] | None:
    """The request answered for each project it applies to, each with its own proposals."""
    from kernel.ask_do import out

    answered = [(p, got) for p in fit[:SHOWN] if (got := _in(factory, q, p, persona)) is not None]
    if not answered:
        return None
    propose = [x for _, got in answered for x in _made(got)]
    more = f" {len(fit) - SHOWN} more are on Projects." if len(fit) > SHOWN else ""
    text = (f"No project is open, so here it is for each of the {len(fit)} projects it applies to: "
            + "; ".join(_line(p, got) for p, got in answered) + "." + more
            + (" Confirm below the ones you mean; each is signed for its own project." if propose else ""))
    return out(text, "#/projects", None, propose, matches=["projects"])


def _one(factory: Any, q: str, project: Any, persona: str, why: str) -> dict[str, Any] | None:
    got = _in(factory, q, project, persona)
    if got is None:
        return None
    return {**got, "answer": f"No project is open, so for {_title(project)} ({why}): {got['answer']}"}


def answer(factory: Any, q: str, persona: str) -> dict[str, Any] | None:
    """A request to act with no project open, answered for the project it is about; None when it is not one."""
    from kernel import ask_do, setup_chat

    if not _acts(q):
        return None
    named = setup_chat._named(factory, q.lower())
    if named is not None:
        return _one(factory, q, named, persona, "the project the words name")
    live = [p for p in factory.projects() if not p.pid.startswith("_")]
    if len(live) <= 1:
        return _one(factory, q, live[0], persona, "your one project") if live else None
    keys = ask_do.named_checks(q)
    fit = [p for p in live if keys and _fits(q, p, keys)] or live
    if len(fit) == 1:
        return _one(factory, q, fit[0], persona, "the one project where it applies")
    return _each(factory, q, persona, fit)


__all__ = ["answer"]
