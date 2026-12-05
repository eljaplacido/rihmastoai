"""More of Ask Rihma on the Square, by rule from the records (FR-SIG1-AC-11, AC-12, AC-14, AC-15, AC-16; FR-CNX1-AC-8).

kernel/signals_chat.py asks here first:

- **look again**: "look again where users of X talk", "rescan for feedback places", "check for new feedback places":
  a fresh look (kernel/signal_find_dismiss.py ``look_again``): what is new since the last look, each new find
  proposed to connect (``connect_signal_source``); nothing is written by the look;
- **not here**: "the reports in docs/old.jsonl are not where users talk: <why>", "<label> is not here": that find
  marked dismissed, signed (``dismiss_signal_find``), so it is never proposed again;
- **move**: "move SS-1:r2 to <project>", "SS-1:r2 is about <project>", "S-004 is the wrong project, it is <project>":
  the signal moved, signed (``mark_signal`` with verdict ``move``, or ``project`` for a held need), or refused with why
  from its state;
- a project's Telegram feedback chat, its website form's doorbell and the webhook sources
  (kernel/feedback_sources_chat.py), and which feedback sources are connected (kernel/connect_signals_chat.py).
"""

from __future__ import annotations

import re
from typing import Any

from kernel.data_chat import _here, _out
from kernel.feedback_sources_chat import OPS as _SOURCE_OPS

# in the order a sweep presses them: a webhook source added and bound, its find said Not here, then removed
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    **{k: v for k, v in _SOURCE_OPS.items() if k != "remove_hook_source"},
    "dismiss_signal_find": ("Say a find is not where its users talk", "POST",
                            "/api/projects/{pid}/signal-sources/dismiss", ("source", "reason"), ("source", "reason"),
                            "signal_not_here"),
    "remove_hook_source": _SOURCE_OPS["remove_hook_source"],
}
LOOK = re.compile(r"\b(look again|check again|rescan|re-scan|scan again|look for new|check for new)\b.{0,60}"
                  r"\b(where|users?|talk|feedback|signals?|places?|sources?)\b", re.I)
NOT_HERE = re.compile(r"\b(is|are) not (where|how) (my |our |its |the )?(users?|players?|testers?|customers?) "
                      r"(talk|say|report)|\bnot here\b|\bnot a (feedback|signal) source\b", re.I)
MOVE = re.compile(r"\b(?:move|send)\s+(?P<a>[\w:#./-]+)\s+to\b|\b(?P<b>(?:SS-\d+:[\w.#/-]+|S-\d+|held:S-\d+|"
                  r"tryit:C-\d+))\b.{0,40}\b(is about|belongs to|wrong project|is for)\b", re.I)
REF = re.compile(r"\b(SS-\d{1,5}:[\w.#/-]{1,120}|held:S-\d{1,6}|S-\d{1,6}|tryit:C-\d{1,6})")


def _origin(factory: Any, project: Any, ref: str) -> Any:
    """The project the signal is on: the open one when it holds it, else the first product that does."""
    from kernel import signal_themes as st
    from kernel import signal_view as sv

    if ref.startswith("S-"):
        return project if project is not None and not project.pid.startswith("_") else None
    rows = [project] if project is not None and not project.pid.startswith("_") else []
    for p in rows + [p for p in sv.products(factory) if p not in rows]:
        if any(r["ref"] == ref for r in st.records(p, with_noise=True)):
            return p
    return None


def _target(factory: Any, origin: Any, q: str) -> Any:
    from kernel.assistant_howto import named_project

    named = named_project(factory, q, origin.pid if origin is not None else None)
    if named is not None:
        return named
    low = q.lower()
    return next((p for p in factory.projects() if not p.pid.startswith("_") and p.pid in low
                 and (origin is None or p.pid != origin.pid)), None)


def move_answer(factory: Any, project: Any, q: str, persona: str) -> dict[str, Any] | None:
    from kernel import assistant_ops

    found = REF.search(q)
    if not found:
        return None
    ref = found.group(1)
    origin = _origin(factory, project, ref)
    target = _target(factory, origin, q)
    if target is None:
        return _out(f"Which project is {ref} about? Name it (\"move {ref} to <project>\").", "#/square",
                    "signal_move", [], origin.pid if origin is not None else None)
    title = target.meta.get("title") or target.pid
    if target.meta.get("archived"):
        return _out(f"{title} is archived: it is read-only, so nothing moves there until a person restores it.",
                    "#/square", "signal_move", [], target.pid)
    held = ref.startswith(("S-", "held:S-"))
    if held:
        return _held_move(factory, ref.split(":", 1)[-1], target, persona)
    if origin is None:
        return _out(f"I find no collected signal {ref}: open the project it is on, or ask \"trace {ref}\".", "#/square",
                    "signal_move", [], None)
    p = assistant_ops.proposal(factory, "mark_signal", {"signal": ref, "verdict": "move", "project": origin.pid,
                                                        "to": target.pid, "reason": f"it is about {title}"},
                               persona=persona, project=origin, summary=f"Move {ref} to {title}")
    return _out(f"{ref} is on {origin.meta.get('title') or origin.pid}. Confirm below to move it to {title}: it leaves "
                f"this project's counts and counts on {title}'s Square, said moved from here, signed.",
                f"#/square?project={origin.pid}&trace={ref}", "signal_move", [p] if p else [], origin.pid)


def _held_move(factory: Any, sid: str, target: Any, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops
    from kernel import signals as ksignals

    s = next((x for x in ksignals.signals(factory) if x["id"] == sid), None)
    title = target.meta.get("title") or target.pid
    if s is None:
        return _out(f"There is no need {sid} on the Square.", "#/square", "signal_move", [], None)
    to = s.get("routed_to") or {}
    if s["state"] not in ("new", "concept"):
        why = (f"it is change {to['card']} on {to.get('project')} already: decide it there, or mark it noise"
               if to.get("card") and s["state"] == "routed" else f"it is {s['state']} already")
        return _out(f"{sid} cannot move: {why}.", "#/square", "signal_move", [], to.get("project"))
    if s.get("project") == target.pid:
        return _out(f"{sid} is on {title} already: name another project.", "#/square", "signal_move", [], target.pid)
    p = assistant_ops.proposal(factory, "mark_signal", {"signal": sid, "verdict": "project", "to": target.pid,
                                                        "reason": f"it is about {title}"},
                               persona=persona, project=None, summary=f"{sid} is about {title}")
    return _out(f"Confirm below: {sid} is about {title}, so it counts there now and its triage routes there.",
                "#/square", "signal_move", [p] if p else [], target.pid)


def _named(f: dict[str, Any]) -> str:
    return f"{f['label']} ({f['said']})" if f.get("said") else str(f["label"])


def _looked(here: Any, got: dict[str, Any], new: list[dict[str, Any]]) -> str:
    """What the look found, said: how many are new (named), how many are gone, how many wait in all."""
    title = here.meta.get("title") or here.pid
    named = (": " + "; ".join(_named(f) for f in new[:4])) if new else ""
    gone = f", {len(got['since']['gone'])} no longer there" if got["since"]["gone"] else ""
    waiting = sum(1 for f in got["finds"] if f["state"] == "found")
    return (f"I looked again where the users of {title} talk: {len(new)} new since the last look{named}{gone}. "
            f"{waiting} found and not collected in all.")


def look_answer(factory: Any, project: Any, q: str, persona: str) -> dict[str, Any] | None:
    from kernel import assistant_ops
    from kernel import signal_find_dismiss as sfd

    here = _here(factory, project, q)
    if here is None:
        return None
    got = sfd.look_again(factory, here)
    new = [f for f in got["finds"] if f["key"] in set(got["since"]["new"])]
    connectable = [f for f in new if f["state"] == "found" and f["how"] == "connectable"]
    propose = [p for p in (assistant_ops.proposal(factory, "connect_signal_source", {"source": f["key"],
                                                                                    "project": here.pid},
                                                  persona=persona, project=here, summary=f"Collect {f['label']}")
                           for f in connectable[:3]) if p]
    said = _looked(here, got, new)
    if propose:
        said += " Confirm below to collect the new ones, read now and every morning."
    return _out(said, f"#/square?project={here.pid}", "signal_look_again", propose, here.pid)


def _matching(finds: list[dict[str, Any]], q: str) -> dict[str, Any] | None:
    low = q.lower()
    hit = next((f for f in finds if str(f.get("where") or "").lower() in low and f.get("where")), None)
    if hit:
        return hit
    words = set(re.findall(r"[a-z]{4,}", low)) - {"where", "users", "talk", "here", "this", "that", "they", "their"}
    scored = [(len(words & set(re.findall(r"[a-z]{4,}", str(f.get("label")).lower()))), f) for f in finds]
    best = max(scored, key=lambda x: x[0], default=(0, None))
    return best[1] if best[0] else None


def not_here_answer(factory: Any, project: Any, q: str, persona: str) -> dict[str, Any] | None:
    from kernel import assistant_ops
    from kernel import signal_found as sf

    here = _here(factory, project, q)
    if here is None:
        return None
    finds = [f for f in sf.detect(factory, here)["finds"] if f["state"] == "found"]
    f = _matching(finds, q)
    if f is None:
        return None
    why = q.split(":", 1)[1].strip() if ":" in q else "not where its users talk, said in Ask Rihma"
    p = assistant_ops.proposal(factory, "dismiss_signal_find", {"source": f["key"], "reason": why[:300],
                                                                "project": here.pid},
                               persona=persona, project=here, summary=f"{f['label']} is not where users talk")
    return _out(f"Confirm below: {f['label']} is not where the users of {here.meta.get('title') or here.pid} talk. "
                "Rihma no longer proposes it, and Start here stops asking; connecting it later undoes this.",
                f"#/square?project={here.pid}", "signal_not_here", [p] if p else [], here.pid)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The answer, or None when the question is none of these."""
    from kernel import connect_signals_chat, feedback_sources_chat

    q = str(question or "")
    for rule in (connect_signals_chat.answer, feedback_sources_chat.answer):
        out = rule(factory, q, project, persona)
        if out:
            return out
    if MOVE.search(q):
        out = move_answer(factory, project, q, persona)
        if out:
            return out
    if LOOK.search(q):
        out = look_answer(factory, project, q, persona)
        if out:
            return out
    if NOT_HERE.search(q):
        return not_here_answer(factory, project, q, persona)
    return None


__all__ = ["OPS", "answer", "look_answer", "move_answer", "not_here_answer"]
