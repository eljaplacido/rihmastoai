"""The feedback loop you can see (FR-FBL1): what you report is tracked until it is fixed and running, and said back.

Every piece of feedback a person gives Rihmasto, in the cockpit ("This is unclear", "This is wrong"), in Ask Rihma
("feedback: the map shows nothing") or to a coding agent working on Rihmasto, is one item in ``heal/feedback.json``
(the same list kernel/feedback.py keeps) with a **state**:

- ``received``: recorded, nobody has taken it yet;
- ``being fixed``: an agent or a person took it (who, when);
- ``fixed``: the fix is committed, named by its commit and what it changed;
- ``won't fix``: a person decided not to, and said why.

A fixed item is also **live here** when its commit is in the code this cockpit runs (``git merge-base
--is-ancestor``), and says so; until then it says it is fixed but not running here yet. A coding agent on
Rihmasto's own repository reads the open items over MCP (``rihma_feedback_open``) and closes them with the commit
(``rihma_feedback_fixed``); a person sees the list in the cockpit's Your feedback page and Ask Rihma answers "what
happened to my feedback?". Every report and every change of state is in the factory's ledger.
"""

from __future__ import annotations

import subprocess
from typing import Any

from kernel import incidents as inc
from kernel.feedback_commits import clean
from kernel.feedback import _path  # the same list kernel/feedback.py keeps
from kernel.people import PERSONAS, is_person
from kernel.store import REPO_ROOT, Factory, read_json, updating_json

STATES = ("received", "being fixed", "fixed", "won't fix")
SOURCES = ("cockpit", "chat", "session", "agent")


class LoopRefused(ValueError):
    """A report or a change of state the kernel will not take."""


def _next_id(items: list[dict[str, Any]]) -> str:
    seen = [int(str(i.get("id", ""))[3:]) for i in items if str(i.get("id", "")).startswith("FB-")
            and str(i.get("id", ""))[3:].isdigit()]
    return f"FB-{max(seen, default=0) + 1:04d}"


def report(factory: Factory, *, words: str, person: str, persona: str, source: str = "chat",
           where: dict[str, Any] | None = None, project: str | None = None) -> dict[str, Any]:
    """Record what a person reports, as received."""
    if not is_person(person) or persona not in PERSONAS:
        raise LoopRefused(f"{person!r} is not a person with a persona: feedback is signed")
    text = str(words or "").strip()
    if not text:
        raise LoopRefused("say what is wrong, missing or unclear")
    if source not in SOURCES:
        raise LoopRefused(f"source must be one of {', '.join(SOURCES)}")
    now = factory.clock.stamp()
    with updating_json(_path(factory), {"items": [], "proposals": []}) as doc:
        fid = _next_id(doc["items"])
        item = {"id": fid, "kind": "report", "key": f"report|{fid}", "source": source,     # never grouped as a flag
                "where": {k: inc.mask_text(str(v), 300) for k, v in (where or {}).items() if v},
                "words": clean(inc.mask_text(text, 2000)), "person": person.strip(), "persona": persona,
                "project": project, "at": now, "state": "received", "history": [{"state": "received", "at": now,
                                                                                  "by": person.strip()}]}
        doc["items"].append(item)
    inc.ledger_of(factory, None).log("feedback_reported", {"id": item["id"], "source": source,
                                                          "person": person.strip(), "persona": persona})
    return item


def update(factory: Factory, fid: str, *, state: str, by: str, persona: str | None = None, commit: str = "",
           summary: str = "", note: str = "") -> dict[str, Any]:
    """Move an item on: an agent or a person takes it or fixes it (a fix names its commit); only a person says
    won't fix, and why."""
    who = _checked(state, by, persona, commit, note)
    now = factory.clock.stamp()
    with updating_json(_path(factory), {"items": [], "proposals": []}) as doc:
        item = next((i for i in doc["items"] if i.get("id") == str(fid).upper()), None)
        if item is None:
            raise LoopRefused(f"no feedback {fid}")
        item["state"] = state
        if state == "fixed":
            item["fix"] = {"commit": str(commit).strip()[:64], "summary": clean(inc.mask_text(summary, 600)),
                           "by": who, "at": now}
        if note:
            item["note"] = clean(inc.mask_text(note, 600))
        item.setdefault("history", []).append({"state": state, "at": now, "by": who})
    inc.ledger_of(factory, None).log("feedback_state", {"id": item["id"], "state": state, "by": who,
                                                       "commit": (item.get("fix") or {}).get("commit")})
    return view(item)


def _checked(state: str, by: str, persona: str | None, commit: str, note: str) -> str:
    """Who moves the item, or the refusal: a known state, someone named, a fix with its commit, won't fix by a person
    with a reason."""
    if state not in STATES[1:]:
        raise LoopRefused(f"state must be one of {', '.join(STATES[1:])}")
    who = str(by or "").strip()
    if not who:
        raise LoopRefused("say who moves it")
    if state == "fixed" and not str(commit or "").strip():
        raise LoopRefused("a fix names its commit")
    if state == "won't fix" and (not is_person(who) or persona not in PERSONAS or not str(note).strip()):
        raise LoopRefused("only a person decides won't fix, and says why")
    return who


_LIVE: dict[tuple[str, str], bool | None] = {}


def live_here(commit: str) -> bool | None:
    """Whether the commit is in the code this cockpit runs; None when that cannot be told (not a git checkout).
    Kept while the code here stays at the same commit (FR-PRF1: every context pack asked git again)."""
    from kernel.kept_answers import head

    here = head(REPO_ROOT)
    if here is not None and (commit, here) in _LIVE:
        return _LIVE[(commit, here)]
    found = _is_ancestor(commit)
    if here is not None:
        _LIVE[(commit, here)] = found
    return found


def _is_ancestor(commit: str) -> bool | None:
    try:
        out = subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=REPO_ROOT,
                             capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return True if out.returncode == 0 else (False if out.returncode == 1 else None)


def view(item: dict[str, Any], commits: dict[str, Any] | None = None) -> dict[str, Any]:
    """The item as it stands: its own state, or fixed in the commit that names it (kernel/feedback_commits.py)."""
    from kernel import feedback_commits

    item = feedback_commits.derived(item, feedback_commits.named(REPO_ROOT) if commits is None else commits)
    state = item.get("state") or "received"
    out = dict(item, state=state)
    commit = (item.get("fix") or {}).get("commit")
    if state == "fixed" and commit:
        out["live"] = live_here(commit)
    return out


def items(factory: Factory, *, open_only: bool = False) -> list[dict[str, Any]]:
    """Every item, newest first, each with its state (and, when fixed, whether it runs here)."""
    from kernel import feedback_commits

    named = feedback_commits.named(REPO_ROOT)
    rows = [view(i, named) for i in (read_json(_path(factory), None) or {}).get("items") or []]
    if open_only:
        rows = [r for r in rows if r["state"] in ("received", "being fixed")]
    return sorted(rows, key=lambda r: str(r.get("at")), reverse=True)


def said(row: dict[str, Any]) -> str:
    """One line for a person: what they said, and where it stands."""
    what = str(row.get("words") or "")[:140]
    state = row["state"]
    if state == "fixed":
        fix = row.get("fix") or {}
        where = {True: "live here", False: "fixed, not running here yet", None: "fixed"}[row.get("live")]
        told = ", from its commit message, not confirmed yet" if fix.get("confirmed") is False else ""
        state = f"{where} ({fix.get('commit', '')[:7]}: {fix.get('summary') or 'fixed'}{told})"
    elif state == "being fixed":
        state = f"being fixed by {(row.get('history') or [{}])[-1].get('by', '?')}"
    elif state == "won't fix":
        state = f"won't fix: {row.get('note', '')}"
    return f"{row['id']} \"{what}\": {state}"


def counts(factory: Factory) -> dict[str, int]:
    out = dict.fromkeys(STATES, 0)
    rows = items(factory)
    for r in rows:
        out[r["state"]] = out.get(r["state"], 0) + 1
    out["live"] = sum(1 for r in rows if r.get("live"))
    return out


__all__ = ["STATES", "LoopRefused", "counts", "items", "live_here", "report", "said", "update", "view"]
