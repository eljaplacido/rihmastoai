"""Ask Rihma about the Square and its signals, by rule from the records (FR-SIG1, FB-0015): guide, don't describe.

The owner (FB-0015): signals were added by hand; Rihma should ask where to collect them, end-user feedback first, and
do it. The area's natural questions, answered from the same reads the Square draws (kernel/signal_view.py):

- **where do my users talk**: "where do my users tell me things about Lakeside Village?", "set up signals",
  "collect feedback for X", "gather the players' feedback", "get feedback from users": what Rihma found in each place
  (its count, a sample), what needs IT (with the steps) and what is kept already, each find to connect proposed as its
  own signed operation (``connect_signal_source``), and across projects Rihma's fix that connects them all
  (``apply_fixes``), end-user feedback first;
- **what are people saying**: "what are people saying about X?", "top complaints", "what do testers report?": the
  themes with their open counts and whether a change covers them, a change from the top themes proposed
  (``theme_to_change``);
- **what happened to a report**: "what happened to FB-0012?", "trace S-003", "follow SS-1:r2b.x": the loop from
  report to running (kernel/signal_loop.py), with Take me there to its drill drawer;
- **set up, look again, move** (kernel/signals_chat_more.py): a Telegram feedback chat and doorbells, Look again and
  Not here, a signal moved to its project, which feedback sources are connected;
- **acting on them** (kernel/signal_acts_chat.py, FR-SGA1): a signal told, reopened or not noise after all, a tester's
  verdict on a fix, a theme renamed, merged, marked noise or every theme made a change, how much arrives per week.

``OPS`` are the area's signed operations; the Square's buttons call the same routes.
"""

from __future__ import annotations

import re
from typing import Any

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "connect_signal_source": ("Connect where its users talk, and collect it every morning", "POST",
                              "/api/projects/{pid}/signal-sources", ("source",), ("source",), "signal_collect"),
    "read_signal_source": ("Read a connected source of signals now", "POST",
                           "/api/projects/{pid}/signal-sources/{source}/read", ("source",), (), "signal_read"),
    "stop_signal_source": ("Stop reading a source of signals", "POST",
                           "/api/projects/{pid}/signal-sources/{source}/stop", ("source",), ("reason",), "signal_stop"),
    "theme_to_change": ("Make a change from what people say (a theme)", "POST",
                        "/api/projects/{pid}/signal-themes/change", ("theme",), ("theme",), "signal_theme_change"),
    "mark_signal": ("Mark a signal as noise, or name the project it is about", "POST", "/api/signals/mark",
                    ("signal", "verdict"), ("signal", "verdict", "project", "to", "reason"), "signal_mark"),
}
from kernel.signal_acts_chat import OPS as _ACT_OPS  # noqa: E402  (marks, theme edits, verdicts, FR-SGA1)

OPS.update(_ACT_OPS)
from kernel.signals_chat_more import OPS as _MORE_OPS  # noqa: E402  (feedback chat, doorbells, FR-SIG1-AC-11..16)

OPS.update(_MORE_OPS)
WHERE = re.compile(
    r"\b(where (do|does|can|could|should) (my|our|the|its|their)? ?(users?|players?|testers?|customers?|people|"
    r"clients?) (tell|talk|say|give|send|report|leave|write|complain)|set ?up (the )?signals|(collect|gather) (the |"
    r"end-?users?'? |users?'? |customers?'? |players?'? |testers?'? )*(feedback|signals|reports)|"
    r"get (the |more )?(end-?users?'? |users?'? |customers?'? |players?'? |testers?'? )(feedback|signals|reports)|"
    r"(collect|gather|get) (the |more |some )?(feedback|signals|reports) from (the |my |our |its )?(end-?users?|users|"
    r"players|testers|customers|people|clients)|"
    r"connect (the )?(feedback|signals|reports|issues|playtest)|(signal|feedback) sources?|"
    r"where (can|could|should) (i|we) (listen|collect|get feedback|hear)|"
    r"how (do|can) (i|we) (start )?hear(ing)? from (the )?(users|players|testers|customers)|who (is|are) listening|"
    r"(is )?any(one|body) listening|listening to (the )?(users|players|customers)|"
    r"(no|any|without) (feedback|signals|user feedback) (coming|arriving|from)|"
    r"(not|nobody|no one) (hear|hears|heard|listening)|(read|connect|set ?up|collect) (the |its |a )?"
    r"(telegram|discord|feedback form|store reviews?|website form)|mistä (käyttäjät|pelaajat|testaajat))", re.I)
# "stop collecting the GitHub issues of X", "read the playtest notes of X again": a connected source, by its words.
STOP = re.compile(r"\b(stop|pause) (collecting|reading|listening to)\b", re.I)
AGAIN = re.compile(r"\b(read|collect)\b.{0,80}\b(issues|notes|reports|feedback|signals|playtests?|tracker|incidents|"
                   r"sources?)\b.{0,40}\b(again|now)\b", re.I)
SAYING = re.compile(
    r"\b(what (are|do|did) (the )?(people|users|players|testers|customers|clients) (say|saying|said|report|reporting|"
    r"complain|want|ask)|top (themes|complaints|requests)|themes? (of|in) (the )?(feedback|signals|reports)|what is "
    r"(the )?(feedback|signal) about|what do (they|users|players) (want|complain about)|mitä (käyttäjät|pelaajat) "
    r"sanovat)", re.I)
TRACE = re.compile(r"\b(what happened to|trace|follow|where is|status of|loop of)\b", re.I)
REF = re.compile(r"\b(FB-\d{1,6}|S-\d{1,6}|SS-\d{1,5}:[\w.#/-]{1,120}|tryit:C-\d{1,6})\b")
SHOWN = 4


from kernel.data_chat import _here, _out  # noqa: E402  (the same answer shape and project naming as Data's)


def _count(f: dict[str, Any]) -> str:
    return f" ({f['said']})" if f.get("said") else ""


def _connects(factory: Any, finds: list[dict[str, Any]], persona: str, project: Any) -> list[dict[str, Any]]:
    from kernel import assistant_ops

    out = []
    for f in finds[:SHOWN]:
        p = assistant_ops.proposal(factory, "connect_signal_source", {"source": f["key"], "project": f["project"]},
                                   persona=persona, project=factory.project(f["project"]),
                                   summary=f"Connect {f['label']} of {f['title']}")
        if p:
            out.append(p)
    return out


def _all(factory: Any, persona: str, project: Any, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rihma's fixes that connect every find of a kind, on every project it fits, signed once (``apply_fixes``)."""
    from kernel import assistant_ops
    from kernel import signal_scorecard as sc

    if len({f["project"] for f in found}) < 2:
        return []
    fixes = [f for f in sc.provide(factory) if f.id.startswith("signals.collect.")]
    p = assistant_ops.proposal(factory, "apply_fixes", {"fixes": [f.id for f in fixes]}, persona=persona,
                               project=project,
                               summary=f"Connect all {len(found)} places Rihma found, on every project")
    return [p] if p and fixes else []


def _listed(rows: list[dict[str, Any]], said: Any, n: int = SHOWN) -> str:
    return "; ".join(said(f) for f in rows[:n]) + ("; ..." if len(rows) > n else ".")


def _found_in(sq: dict[str, Any], states: tuple[str, ...], hows: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
    return [dict(f, title=d["title"]) for d in sq["projects"] for f in d["finds"]
            if f["state"] in states and (hows is None or f["how"] in hows)]


def _held_said(f: dict[str, Any]) -> str:
    steps = " Steps: " + "; ".join(f["steps"]) if f.get("steps") else ""
    return f"{f['label']} of {f['title']}: {f['why']}{steps}"


def _not_heard(sq: dict[str, Any]) -> str:
    """The projects that should hear from their users and do not, named."""
    from kernel.signal_view import VOICES

    quiet = [d["title"] for d in sq["projects"] if not d["hears"] and any(d["applies"][f] for f in VOICES)]
    return f"Not hearing from their users yet: {_listed(quiet, str, 6)}" if quiet else ""


def _where_parts(sq: dict[str, Any], who: str) -> list[str]:
    """The answer's sentences: how many projects hear their users and which do not, what Rihma can read, what is
    heard, what needs someone else (with IT's steps), what is missing."""
    found, heard = sq["proposals"], _found_in(sq, ("connected", "built_in"))
    held = _found_in(sq, ("found",), ("needs_it", "no_connector"))
    parts = [f"I looked where the users of {who} already talk: {sq['line']}.", _not_heard(sq)]
    parts = [p for p in parts if p]
    if found:
        parts.append(f"I can read {len(found)} for you, people's own words first: "
                     + _listed(found, lambda f: f"{f['label']} of {f['title']}{_count(f)}"))
    if heard:
        parts.append("Already heard: " + _listed(heard, lambda f: f"{f['label']} of {f['title']}")
                     + f" {sq['flow']['steps'][0]['count']} signals collected so far, {sq['flow']['open']} open.")
    if held:
        parts.append("Needs someone else first: " + _listed(held, _held_said, 2))
    if sq["gaps"]:
        parts.append(("Missing: " if len(parts) > 1 else "Nothing found yet for ")
                     + " ".join(f"{g['label']} of {g['title']}: {g['how']}." for g in sq["gaps"][:2]))
    if found:
        parts.append("Confirm below and I connect it, read it now and every morning; nothing is written to the "
                     "project itself.")
    return parts


def where_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any]:
    """Where the users of the named project (or every project) talk, and what Rihma proposes to connect."""
    from kernel import signal_view as sv

    here = _here(factory, project, question)
    pid = here.pid if here is not None else None
    sq = sv.square(factory, pid)
    parts = _where_parts(sq, here.meta.get("title") if here is not None else "your projects")
    found = sq["proposals"]
    propose = _all(factory, persona, project, found) + _connects(factory, found, persona, project)
    return _out(" ".join(parts), f"#/square?project={pid}" if pid else "#/square", "signal_collect", propose, pid)


def saying_answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any]:
    """The themes of what people said, the most left to act on first (open, or with no status as a play-test note
    keeps), a change proposed for the top ones without one."""
    from kernel import assistant_ops
    from kernel import signal_view as sv

    here = _here(factory, project, question)
    sq = sv.square(factory, here.pid if here is not None else None)
    themes = sq["themes"]
    pid = here.pid if here is not None else None
    route = f"#/square?project={pid}" if pid else "#/square"
    if not themes:
        why = (f"{len(sq['proposals'])} places are found and not connected: ask \"where do my users tell me "
               "things?\"" if sq["proposals"] else "no source is connected")
        return _out(f"Nothing collected to group yet: {why}.", route, "signal_collect", [], pid)
    said = "; ".join(f"{t['label']} ({t['project_title']}): {t['left']} of {t['total']}"
                     + (f", change {t['change']['card']} ({t['change']['state']})" if t["change"]
                        else ", no change yet")
                     for t in themes[:SHOWN])
    propose = []
    for t in [t for t in themes if not t["change"] and t["undecided"]][:2]:
        p = assistant_ops.proposal(factory, "theme_to_change", {"theme": t["key"], "project": t["project"]},
                                   persona=persona, project=factory.project(t["project"]),
                                   summary=f"A change from {t['label']} ({t['left']})")
        if p:
            propose.append(p)
    text = (f"What people say, the most left to act on first: {said}. {sq['flow']['open']} open in all"
            + (f", and {sq['flow']['no_status']} with no status (their source keeps none)" if sq["flow"]["no_status"]
               else "") + "." + (" Confirm below to make a change from a theme; it names every report it covers."
                                 if propose else ""))
    return _out(text, route, "signal_theme_change", propose, pid)


def _ref_project(factory: Any, project: Any, ref: str) -> Any:
    from kernel import signal_found as sf
    from kernel import signal_view as sv

    if ref.startswith("FB-"):
        return next((p for p in sv.products(factory) if sf.detect(factory, p)["own"]), None)
    return _here(factory, project, "")


HELD_STATE = {"new": "waiting for its triage", "routed": "routed to a project as a change",
              "concept": "a new idea waiting for a validate, park or reject decision", "rejected": "rejected"}


def held_answer(factory: Any, ref: str, persona: str) -> dict[str, Any]:
    """A need logged on the Square (``S-<n>``): its words, where it came from, its state and where it went; one routed
    to a project that is no longer here is said so, with marking it noise proposed."""
    from kernel import assistant_ops
    from kernel import signals as ksignals

    s = next((x for x in ksignals.signals(factory) if x["id"] == ref), None)
    if s is None:
        return _out(f"There is no need {ref} on the Square.", "#/square", "signal_trace", [], None)
    to = s.get("routed_to") or {}
    went = f" It became {to['card']}" + (f" on {to['project']}" if to.get("project") else "") + "." if to.get(
        "card") else ""
    noise = s.get("noise") or {}
    said = (f"{ref} (from {s.get('source') or s.get('channel')}, by {s.get('person') or 'someone'}): "
            f"\"{s['text'][:160]}\". "
            f"It is {HELD_STATE.get(s['state'], s['state'])}"
            + (f" as noise by {noise['by']}: {noise['why']}" if noise else "") + "." + went)
    propose = []
    if ksignals.gone(factory, s) and s["state"] != "rejected":
        said += " Its project was archived or removed since, so nothing follows it there: mark it noise if it is done."
        p = assistant_ops.proposal(factory, "mark_signal", {"signal": ref, "verdict": "noise",
                                                            "reason": "its project was archived"},
                                   persona=persona, project=None, summary=f"Mark {ref} as noise")
        propose = [p] if p else []
    return _out(said, "#/square", "signal_trace", propose, None)


def _steps_said(steps: list[dict[str, Any]], persona: str) -> str:
    if persona in ("business_owner", "end_user"):
        return "; ".join(f"{s.get('plain_label') or s['label']}: {s.get('plain') or s['said']}" for s in steps)
    return "; ".join(f"{s['label']}: {s['said']}" for s in steps)


def trace_answer(factory: Any, project: Any, ref: str, persona: str = "developer") -> dict[str, Any]:
    from kernel import signal_loop as sl
    from kernel import signal_view as sv

    if ref.startswith("S-"):
        return held_answer(factory, ref, persona)
    here = _ref_project(factory, project, ref)
    full = ref if not ref.startswith("FB-") else None
    if here is not None and full is None:
        from kernel import signal_themes as st

        full = next((r["ref"] for r in st.records(here, with_noise=True) if r["id"] == ref), None)
    if here is None or full is None:
        return _out(f"I find no collected signal {ref}: connect the source it is in first (\"where do my users tell "
                    "me things?\").", "#/square", "signal_trace", [], None)
    t = sv.trace(factory, here, full)
    return _out(f"{ref} on {t['title']}: \"{t['record']['text'][:120]}\". {_steps_said(t['loop'], persona)}. "
                f"It has {sl.summary(t['loop'])}.", f"#/square?project={here.pid}&trace={full}", "signal_trace", [],
                here.pid)


_WORD = re.compile(r"[a-z]{4,}")
VERBS = {"stop", "pause", "collecting", "reading", "read", "again", "collect", "listening", "about", "from", "that",
         "please", "now", "them", "these", "those", "their", "with"}


def _named(factory: Any, project: Any, question: str) -> tuple[Any, list[dict[str, Any]]]:
    """The named (or open) project and its sources the question names best by their words (every one when it names
    none), connected or stopped."""
    from kernel import signal_sources as ss

    here = _here(factory, project, question)
    if here is None:
        return None, []
    title = set(_WORD.findall(str(here.meta.get("title") or "").lower()))
    words = set(_WORD.findall(question.lower())) - VERBS - title
    rows = ss.sources(here)
    score = {s["id"]: len(words & set(_WORD.findall(f"{s.get('label')} {s.get('family')}".lower()))) for s in rows}
    best = max(score.values(), default=0)
    return here, [s for s in rows if score[s["id"]] == best] if best else rows


def _stopped_already(here: Any, rows: list[dict[str, Any]], op: str, persona: str, factory: Any) -> dict[str, Any]:
    """The sources asked for are stopped: said, and collecting them again proposed for a read."""
    from kernel import assistant_ops

    said = _listed(rows, lambda s: f"{s['label']} ({s['id']})")
    propose = [] if op == "stop_signal_source" else [p for p in (assistant_ops.proposal(
        factory, "connect_signal_source", {"source": s["key"], "project": here.pid}, persona=persona, project=here,
        summary=f"Collect {s['label']} again") for s in rows[:SHOWN]) if p]
    return _out(f"Stopped already on {here.meta.get('title') or here.pid}: {said}"
                + (" Confirm below to collect it again, every morning." if propose else ""),
                f"#/square?project={here.pid}", "signal_collect", propose, here.pid)


def source_answer(factory: Any, project: Any, question: str, persona: str, op: str) -> dict[str, Any] | None:
    """Stop, or read again now, the sources the question names; None when the project has none."""
    from kernel import assistant_ops

    here, named = _named(factory, project, question)
    if here is None or not named:
        return None
    rows = [s for s in named if s.get("state") == "connected"]
    if not rows:
        return _stopped_already(here, named, op, persona, factory)
    verb = "Stop reading" if op == "stop_signal_source" else "Read now"
    propose = []
    for s in rows[:SHOWN]:
        args = {"source": s["id"], "project": here.pid} | ({"reason": "stopped in Ask Rihma"} if op ==
                                                           "stop_signal_source" else {})
        p = assistant_ops.proposal(factory, op, args, persona=persona, project=here, summary=f"{verb} {s['label']}")
        if p:
            propose.append(p)
    said = _listed(rows, lambda s: f"{s['label']} ({s['id']}, {(s.get('last') or {}).get('count', 0)} kept)")
    what = ("Stopped, a source is no longer read; what it collected stays, said as old." if op == "stop_signal_source"
            else "Read now, its records replace the last ones; a source that cannot be read says why.")
    return _out(f"Collected on {here.meta.get('title') or here.pid}: {said} {what} Confirm below.",
                f"#/square?project={here.pid}", "signal_stop" if op == "stop_signal_source" else "signal_read",
                propose, here.pid)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The area's answer, or None when the question is not one of its own."""
    q = str(question or "")
    from kernel import signal_acts_chat   # told, reopen, not noise, verdicts, theme edits, weekly volume (FR-SGA1)

    acted = signal_acts_chat.answer(factory, q, project, persona)
    if acted:
        return acted
    more = __import__("kernel.signals_chat_more", fromlist=["answer"]).answer(factory, q, project, persona)
    if more:   # feedback chat, doorbells, look again, Not here, move, what is connected (FR-SIG1-AC-11..16)
        return more
    ref = REF.search(q)
    if ref and TRACE.search(q):
        return trace_answer(factory, project, ref.group(1), persona)
    for pat, op in ((STOP, "stop_signal_source"), (AGAIN, "read_signal_source")):
        if pat.search(q):
            out = source_answer(factory, project, q, persona, op)
            if out is not None:
                return out
    if WHERE.search(q):
        return where_answer(factory, project, q, persona)
    if SAYING.search(q):
        return saying_answer(factory, project, q, persona)
    return None


__all__ = ["OPS", "answer", "saying_answer", "trace_answer", "where_answer"]
