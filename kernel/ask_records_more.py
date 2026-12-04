"""The project answers of kernel/ask_records.py that read the cards, the parts, the posture, the kind and the spec
(FR-ASK1). Each takes (factory, project, persona, question) and returns Ask Rihma's answer, or None to let the next
topic try. Nothing is written.
"""

from __future__ import annotations

import contextvars
import re
from typing import Any

from kernel.ask_state_more import _out
from kernel.govern_reads import title as _title
from kernel.say_join import persona as say_persona
from kernel.say_join import short

# Whether a question is being put again in an answerer's own words (``reask``): the router then stays out of it
AGAIN: contextvars.ContextVar[bool] = contextvars.ContextVar("ask_records_again", default=False)
CARD_ID = re.compile(r"\bC-\d{3,6}\b", re.I)


def reask(factory: Any, project: Any, persona: str, words: str) -> dict[str, Any] | None:
    """The answer an answerer gives to ``words`` (kernel/ask_state.py reask), for a phrasing it does not read: a
    question to read is offered no write, only Take me there."""
    from kernel.ask_state import reask as again

    token = AGAIN.set(True)       # the words it is put in are answered by their own answerer, never routed here again
    try:
        got = again(factory, project, persona, words)
    finally:
        AGAIN.reset(token)
    if not got:
        return got
    kept = [p for p in got.get("propose") or [] if p.get("action") == "open"]
    return got | {"propose": kept} if len(kept) != len(got.get("propose") or []) else got


def _canon_of(factory: Any, project: Any) -> Any:
    from kernel.canon import Canon
    from kernel.learn import FACTORY_PID

    return Canon(project if project is not None else factory.project(FACTORY_PID))


def card(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """A card named by its id: what it asks, who may decide it and its choices, with Take me there to decide it."""
    from kernel import card_words
    from kernel.canon import deciders_of

    cid = CARD_ID.search(q)
    if cid is None:
        return None
    every = _canon_of(factory, project).cards(state=None)
    c = next((x for x in every if x["id"].upper() == cid.group(0).upper()), None)
    pid = project.pid if project is not None else "_factory"
    name = _title(project) if project is not None else "Rihmasto itself"
    if c is None:
        return _out(f"{name} has no card {cid.group(0).upper()}. Its open cards are in the Inbox.",
                    f"#/p/{pid}/inbox", "decide", ["inbox"])
    who = " or ".join(say_persona(p) for p in deciders_of(c)) or "a person"
    if c["state"] != "open":
        d = c.get("decision") or {}
        return _out(f"{c['id']} ({c['kind']}) {c['title']}: decided {d.get('verdict')} by {d.get('person')} as "
                    f"{str(d.get('persona') or '').replace('_', ' ')}. Who acted shows the signed record.",
                    f"#/p/{pid}/who", None, ["who"])
    as_ = say_persona(persona)
    yours = "you may decide it" if persona in deciders_of(c) else f"{who} decides it, not you as {as_}"
    return _out(f"{c['id']} ({c['kind']}) asks: {card_words.plain(c, project)}. Who may decide: {who}; {yours}. "
                f"Choices: {card_words.choices(list(c.get('verdicts') or []))}. Next: open it in the Inbox and decide.",
                f"#/p/{pid}/inbox", "decide", ["inbox"])


def cannot_see(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """What Rihmasto cannot see on this project (the Swarm's list), and how to fix it."""
    from kernel import agent_sessions

    gaps = list(agent_sessions.project_view(project).get("cannot_see") or [])
    if not gaps:
        return _out(f"Rihmasto sees {_title(project)}'s folders and its coding agents' sessions: nothing is listed as "
                    "out of its sight.", f"#/p/{project.pid}/swarm", None, ["swarm"])
    return _out(f"What Rihmasto cannot see on {_title(project)}: {'; '.join(str(g) for g in gaps[:4])}. Next: the "
                "Agent swarm view says how to fix each.", f"#/p/{project.pid}/swarm", None, ["swarm"])


def archived(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """Whether and why it is archived; a project that is not is said so, with its state."""
    from kernel import archived_state

    st = archived_state.state(project)
    if st is not None:
        return _out(st["line"], "#/projects", "restore_project", ["archived_projects"])
    from kernel.status import now

    return _out(f"{_title(project)} is not archived: it is live ({now(project)['line']}). To archive it, use its "
                "Archive in Project settings, or ask \"archive the duplicates\" for copies.",
                f"#/p/{project.pid}/overview", None, ["overview"])


def _part_said(p: dict[str, Any]) -> str:
    last = p.get("last_commit") or {}
    if last:
        return (f"{p['label']} ({p.get('kind')}, last commit {last.get('id')} {str(last.get('at'))[:10]}: "
                f"{short(last.get('subject'), 70)})")
    moved = p.get("changed_recent")
    return f"{p['label']} ({p.get('kind')}" + (f", {moved} file(s) changed lately" if moved else "") + ")"


def _named_parts(rows: list[dict[str, Any]], q: str) -> list[dict[str, Any]]:
    """The parts the question names by their label (the words before a bracket), longest label first."""
    said = {w.rstrip("s") for w in re.findall(r"[\w-]+", q.lower())}     # "the build runs" names "build run 2"
    out = []
    for p in sorted(rows, key=lambda r: -len(str(r.get("label")))):
        words = re.findall(r"[\w-]+", str(p.get("label") or "").split("(", 1)[0].lower())
        core = {w.rstrip("s") for w in words if not w.isdigit()} - {"main"}
        if core and core <= said:
            out.append(p)
    return out


def part_named(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """A question that names one of the project's parts by its label: that part, else None."""
    from kernel import project_parts

    rows = project_parts.status(project) if project_parts.parts(project) else []
    return parts(factory, project, persona, q) if _named_parts(rows, q) else None


def _one_part(one: dict[str, Any]) -> str:
    newest = ", ".join(str(x) for x in (one.get("newest") or [])[:4])
    return (f"{_part_said(one)} is the folder {one['path']}" + (f"; it changed lately in {newest}" if newest else "")
            + (f"; last activity {str(one.get('last_activity'))[:10]}" if one.get("last_activity") else ""))


def duplicate(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import ask_state_more

    return ask_state_more.duplicate(factory, project, persona, q)


def parts(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """What it is made of: each part's folder, kind and last commit; one part the question names, in full."""
    from kernel import project_parts

    rows = project_parts.status(project)
    if not rows:
        return _out(f"{_title(project)} lists no part: its records are Rihmasto's own. Next: add the folder it lives "
                    "in as a part on its Overview.", f"#/p/{project.pid}/overview", "parts", ["parts"])
    named = _named_parts(rows, q)
    if named:   # with its cards per column, and the Board narrowed to it (FR-OBD1-AC-5)
        from urllib.parse import quote

        from kernel import organic_board_part

        said = "; ".join(_one_part(one) for one in named[:3])
        label = str(named[0].get("label") or "")
        return _out(f"{_title(project)}'s part {said}. {organic_board_part.said(project, label)} Next: its cards are "
                    f"on the Board, narrowed to {label}.", f"#/p/{project.pid}/board?part={quote(label)}",
                    "board_part", ["board"])
    said = "; ".join(_part_said(p) for p in rows[:6])
    return _out(f"{_title(project)} is made of {len(rows)} part(s): {said}. Next: the Overview lists each with where "
                "work happened this week.", f"#/p/{project.pid}/overview", "parts", ["parts"])


def posture(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """The project's posture (prototype, balanced, production or regulated), or that none is chosen."""
    if re.search(r"\bgnomon\b", q, re.I):
        return None                       # the Gnomon safety posture is kernel/gnomon_posture's
    got = project.meta.get("posture")
    if not isinstance(got, dict) or not got.get("name"):
        return _out(f"No posture is chosen for {_title(project)}: choose how it runs (prototype, balanced, production "
                    "or regulated) with the Posture chip in its header; it shows what each does before you choose.",
                    f"#/p/{project.pid}/overview", "posture", ["posture"])
    w = ", ".join(f"{k} {v}" for k, v in (got.get("weights") or {}).items())
    return _out(f"{_title(project)} runs {got['name']}" + (f" (weights: {w})" if w else "")
                + f", chosen by {got.get('chosen_by') or 'a person'} on {str(got.get('at'))[:10]}. The Posture chip "
                "shows what it does and changes it.", f"#/p/{project.pid}/overview", "posture", ["posture"])


def kind(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """What kind of project it is: where it came from and its kind of work, chosen or not."""
    from kernel.profiles import PROFILES

    source = {"adopted": "an existing project Rihmasto adopted", "attached": "an existing repository attached to "
              "Rihmasto"}.get(str(project.meta.get("source_kind")), "a project Rihmasto builds from its documents")
    prof = project.meta.get("profile")
    if prof:
        label = (PROFILES.get(prof) or {}).get("label", prof)
        return _out(f"{_title(project)} is {source}; its kind of work is {label}. Project settings changes it.",
                    f"#/p/{project.pid}/overview", None, ["overview"])
    return _out(f"{_title(project)} is {source}; its kind of work is not chosen yet. Next: confirm it (\"Which kind of "
                "work is this?\" on its Overview, or Project settings), so its checks fit it.",
                f"#/p/{project.pid}/overview", "kind_not_chosen", ["overview"])


def spec(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """The spec: a built project's from kernel/ask_state_more.py; an adopted one's contract and its alignment."""
    from kernel import ask_state_more

    return ask_state_more.spec(factory, project, persona, q)


def incidents(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import ask_state_more

    return ask_state_more.incidents(factory, project, persona, q)


def origin(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import ask_state_more

    return ask_state_more.origin(factory, project, persona, q)


def graph(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """What its knowledge graph holds: each of the graph's cells with its basis."""
    from kernel import graph_score

    try:
        cells = graph_score.cells(project)
    except (OSError, ValueError, KeyError):
        cells = {}
    said = "; ".join(f"{k}: {c.why}" for k, c in list(cells.items())[:4])
    return _out(f"{_title(project)}'s knowledge graph: {said or 'no record is in it yet'}. Next: its graph's issues "
                "show the requirements no test checks.", f"#/p/{project.pid}/graph", None, ["graph"])


def summary(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """A short summary to pass on: its status from the records, with its next step."""
    from kernel.assistant_status import status_answer

    return status_answer(project) | {"by": "rule"}
