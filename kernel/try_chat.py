"""Ask Rihma and a tester's own Try it reports (FR-SGA1): "what happened to my report?" and the verdict on a fix.

- "what happened to my report?", "my reports": a person with reports filed on Try it (on the open project, else on
  any product) hears each one with its loop from report to running (kernel/signal_loop.py), and for each one fixed
  in a build, the verdict to give there proposed (``try_confirm``) with how to say it is still broken. "My feedback"
  and a question naming Rihmasto stay Rihmasto's own feedback loop (kernel/feedback_loop_chat.py);
- "tryit:C-0004 works now", "SS-1:r1 is fixed for me": ``try_confirm`` in the build it was fixed in;
- "tryit:C-0004 is still broken in main: the boat still sinks": ``try_reopen`` with the tester's words.

An item not fixed in any build is said so, never confirmed.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.data_chat import _out

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "try_confirm": ("It works now: confirm the fix in this build", "POST", "/api/projects/{pid}/try/verdict",
                    ("signal", "build", "verdict"), ("signal", "build", "verdict"), "try_confirm"),
    "try_reopen": ("Still broken in this build: file it again in your words", "POST",
                   "/api/projects/{pid}/try/verdict", ("signal", "build", "verdict", "words"),
                   ("signal", "build", "verdict", "words"), "try_reopen"),
}
MINE = re.compile(r"\bmy (?:own )?(?:try ?it )?(reports?|bugs?|issues?)\b", re.I)
RIHMA = re.compile(r"\b(rihma\w*|this cockpit|feedback)\b", re.I)
REF = re.compile(r"\b(SS-\d{1,5}:[\w.#/-]{1,120}?|tryit:C-\d{1,6})(?=[\s:;,!?)]|\.?$|\.\s)")
WORKS = re.compile(r"\b(works now|it works|works for me|fixed for me|is fixed now|confirm\w* (the |its )?fix)\b", re.I)
BROKEN = re.compile(r"\bstill (broken|happens|wrong|fails)(?: in (?:build |the build )?(?P<build>main|release-\d+))?"
                    r"(?:\s*[:–—-]\s*(?P<words>.{3,}))?", re.I | re.S)
SHOWN = 6


def _try_route(pid: str) -> str:
    return f"#/p/{pid}/try"


def _build_of(factory: Any, project: Any, ref: str) -> dict[str, Any] | None:
    """The newest build the report was fixed in, as Try it lists it."""
    from kernel import signal_try

    for b in signal_try.builds(project):
        v = signal_try.view(factory, project, b["id"])
        if any(i["ref"] == ref for g in v["test_this"] for i in g["items"]):
            return b
    return None


def _find(factory: Any, project: Any, ref: str) -> tuple[Any, dict[str, Any] | None]:
    from kernel import signal_themes as st
    from kernel import signal_view as sv

    first = [project] if project is not None and not project.pid.startswith("_") else []
    for p in first + [p for p in sv.products(factory) if not first or p.pid != first[0].pid]:
        rec = next((r for r in st.records(p) if r["ref"] == ref), None)
        if rec is not None:
            return p, rec
    return None, None


def _proposal(factory: Any, p: Any, op: str, args: dict[str, Any], persona: str, summary: str) -> list[Any]:
    from kernel import assistant_ops

    got = assistant_ops.proposal(factory, op, args | {"project": p.pid}, persona=persona, project=p, summary=summary)
    return [got] if got else []


def _verdict(factory: Any, q: str, project: Any, persona: str, ref: str) -> dict[str, Any] | None:
    """A verdict on one fix in the tester's words, proposed in the build it was fixed in."""
    from kernel import signal_try

    broken = BROKEN.search(q)
    if not (broken or WORKS.search(q)):
        return None
    p, rec = _find(factory, project, ref)
    if p is None or rec is None:
        return None
    b = _build_of(factory, p, ref)
    if broken and broken.group("build"):
        b = next((x for x in signal_try.builds(p) if x["id"] == broken.group("build")), b)
    if b is None:
        return _out(f"{ref} (\"{rec['text'][:80]}\") was not fixed in any build here yet: nothing to confirm or "
                    "reopen. Try it lists what was fixed in each build.", _try_route(p.pid), "try_build", [], p.pid)
    if broken:
        words = " ".join((broken.group("words") or "").split())
        if not words:
            return _out(f"Say what still happens: \"{ref} is still broken in {b['id']}: <what you see>\"; it is filed "
                        "again in your words.", _try_route(p.pid), "try_reopen", [], p.pid)
        args = {"signal": ref, "build": b["id"], "verdict": "reopen", "words": words}
        return _out(f"I file {ref} again as still broken in {b['label']}, in your words: \"{words}\". Confirm below.",
                    _try_route(p.pid), "try_reopen",
                    _proposal(factory, p, "try_reopen", args, persona, f"{ref}: still broken in {b['id']}"), p.pid)
    args = {"signal": ref, "build": b["id"], "verdict": "confirm"}
    return _out(f"{ref} was fixed in {b['label']}; I record that it works now, in your name. Confirm below.",
                _try_route(p.pid), "try_confirm",
                _proposal(factory, p, "try_confirm", args, persona, f"{ref}: works in {b['id']}"), p.pid)


def _reports(factory: Any, project: Any, person: str) -> list[tuple[Any, dict[str, Any]]]:
    """The person's own Try it reports: on the open project, else on every product."""
    from kernel import signal_themes as st
    from kernel import signal_view as sv

    who = person.strip().lower()
    here = [project] if project is not None and not project.pid.startswith("_") else []
    out: list[tuple[Any, dict[str, Any]]] = []
    for p in here or sv.products(factory):
        out += [(p, r) for r in st.records(p) if r["source"] == "tryit" and str(r.get("who") or "").strip().lower()
                == who]
    return out


def _line(factory: Any, p: Any, r: dict[str, Any], persona: str, propose: list[Any]) -> str:
    from kernel import signal_loop as sl

    loop = sl.summary(sl.stages(p, r))
    verdict = r.get("verdict") or {}
    said = f"- {r['ref']} on {p.meta.get('title') or p.pid}: \"{r['text'][:70]}\": {r.get('status') or 'no status'}"
    if verdict:
        return said + f"; you {verdict['verdict']} it in {verdict.get('build')}" + (
            f" ({verdict['card']})" if verdict.get("card") else "") + "."
    b = _build_of(factory, p, r["ref"]) if r.get("status") in ("fixed", "closed") else None
    if b is not None:
        propose += _proposal(factory, p, "try_confirm", {"signal": r["ref"], "build": b["id"], "verdict": "confirm"},
                             persona, f"{r['ref']} works in {b['id']}")
        return said + f"; fixed in {b['label']}: try it. If it works, confirm below; if not, say \"{r['ref']} is " \
                      f"still broken in {b['id']}: <what you see>\"."
    return said + f"; {loop}."


def answer(factory: Any, question: str, project: Any, persona: str, person: str | None) -> dict[str, Any] | None:
    """The tester's own Try it reports, or a verdict on one of them; None when the question is not one."""
    q = str(question or "")
    ref = REF.search(q)
    if ref:
        return _verdict(factory, q, project, persona, ref.group(1).rstrip("."))
    if not person or not MINE.search(q) or RIHMA.search(q):
        return None
    mine = _reports(factory, project, person)
    if not any(r.get("status") in ("fixed", "closed") or r.get("verdict") for _, r in mine):
        return None       # none fixed yet: nothing to try, and the Square's trace of each says where it stands
    propose: list[Any] = []
    lines = [_line(factory, p, r, persona, propose) for p, r in mine[:SHOWN]]
    more = f"\n({len(mine) - SHOWN} more on Try it.)" if len(mine) > SHOWN else ""
    pid = mine[0][0].pid
    return _out(f"Your {len(mine)} report{'s' if len(mine) != 1 else ''} filed on Try it:\n" + "\n".join(lines) + more
                + "\nYour feedback about Rihmasto itself: say \"my Rihmasto feedback\".",
                _try_route(pid), "try_confirm" if propose else "try_build", propose, pid)


__all__ = ["OPS", "answer"]
