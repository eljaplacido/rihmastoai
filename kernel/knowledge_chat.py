"""Ask Rihma what its agents know, how fresh and how deep, across projects (FR-CTX2; guide, don't describe).

By rule from the same reads the Context view and the Data and context page draw (no model):

- **reach** (kernel/context_reach.py): "what does each agent know about Home and Horizon?", "which agents know the
  requirements?", "what is the builder missing?": the gaps (a kind held, where, and the agents that need it and
  are not given it), with Take me there to the reach row;
- **give** (the reach matrix's held cell, "Ask Rihma how to give it"): "how do I give own plans and requirements to
  the Builder envelope?": that cell's state and why, where the kind is held and the step that works now (open the
  pack; a coding agent asks the MCP tools for it), with Take me there to the row. Giving a kind to a pack is a change
  to how the pack is built: a signed proposal for it is not offered yet;
- **drift** (kernel/context_lanes.py): "has the code moved since Rihma read it?", "is its context behind the
  code?", "how many commits behind is the folder map?": commits since each read and the local folder's note;
  Rihma's re-read fixes (``apply_fixes``) and the signed sync (``sync_upstream``) proposed when they apply;
- **depth** (kernel/context_depth.py): "how much of it did Rihma read?", "what was not read?", "was AGENTS.md
  cut?": the numbers, the cut files and the next step;
- **coverage** (kernel/context_coverage.py): "which projects do Rihma's agents know least?", "what are the context
  gaps across projects?": the three with the most gaps, each named, and the first step.

"Which projects does Rihma understand least" stays kernel/data_chat.py's (freshness); "why didn't Rihma know X"
stays kernel/context_chat.py's. Anything else returns None.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.data_chat import _here, _out  # the same project pick and answer shape as Data and context

REACH = re.compile(
    r"\b(what (does|do) (each|every|the|rihma'?s?) agents? know|what do (the |rihma'?s? )?agents know|"
    r"which agents? (know|knows|are given|is given|get|gets|see|sees)\b|who knows the|"
    r"what (is|does) (the )?(builder|verifier|spec writer|intake panel|hand-?off brief|goal help|ask rihma|"
    r"assistant|agent channel)( envelope)? (miss|missing|lack|not given|not know)|"
    r"(knowledge|context) reach|reach matrix|held but not given)", re.I)
LANES = re.compile(
    r"\b(has (the |its )?code (moved|changed) since (rihma |it was |you )?(read|last read)|"
    r"(context|knowledge) (is )?behind (the |its )?code|is .{1,80}'?s? (context|knowledge) behind|"
    r"how many commits behind|commits since (rihma |it was |the last )?read|freshness lanes?|"
    r"(folder|local folder) ahead|is (the |its )?(local )?folder ahead)", re.I)
DEPTH = re.compile(
    r"\b(how much of .{1,80} (did|has) rihma read|how much (did|has) rihma read|what (was|wasn'?t|was not|"
    r"has not been) (not )?read\b|reading depth|how deep(ly)? (did|was) .{0,60}read|was [\w./-]+\.\w{1,5} cut|"
    r"which files (were )?(cut|not read|never read)|never looked at)", re.I)
COVERAGE = re.compile(
    r"\b(which projects? do (rihma'?s? |the |our )?agents know (the )?least|context gaps across|knowledge gaps "
    r"across|(compare|comparing) (the )?knowledge coverage|knowledge coverage|coverage of (agents'? )?knowledge|"
    r"where do (the |rihma'?s? )?agents know least)", re.I)
PACK_WORDS = (("builder", "builder"), ("verifier", "verifier"), ("spec", "spec"), ("intake", "intake"),
              ("hand-?off", "handoff"), ("goal help", "goal"), ("ask rihma|assistant", "assistant"),
              ("channel", "channel"), ("mcp", "mcp"), ("holdout", "holdout_author"))
KIND_WORDS = (("requirement|laws?|regulation|own plans?", ("own_plans", "spec")), ("decision", ("decisions",)),
              ("question|assumption", ("questions",)), ("task", ("tasks",)), ("convention|rules for ai|agents\\.md",
                                                                               ("conventions",)),
              ("finding|assessment", ("findings",)), ("checks?|tests? results?", ("checks",)),
              ("integration", ("integrations",)), ("incident", ("incidents",)), ("structure", ("structure",)),
              ("goal|request", ("goal",)), ("\\bcode\\b", ("code",)))
GIVE = re.compile(r"\bhow (?:do|can|should|would) (?:i|we|you|rihma) give (?P<what>.+) to (?:the )?(?P<pack>[^?.!]+)",
                  re.I)
FILE = re.compile(r"\b([\w./-]+\.\w{1,5})\b")


def _ask_where(question: str) -> str:
    return "Open a project, or name it in the question (\"what does each agent know about <project>?\")."


# -- what each agent knows --------------------------------------------------------------------------------------

def _who_knows(r: dict[str, Any], k: str, pid: str) -> dict[str, Any]:
    """Which agents are given one kind of knowledge, and which need it and are not."""
    from kernel.context_reach_kinds import LABEL

    row = r["cells"][k]
    given = [p["label"] for p in r["packs"] if row[p["id"]]["state"] in ("given", "cut")]
    lacking = [p["label"] for p in r["packs"] if row[p["id"]]["state"] == "held"]
    have = next(x["held"] for x in r["kinds"] if x["kind"] == k)
    reaches = ", ".join(given) or "no agent"
    held = f" Held but not given to: {', '.join(lacking)}." if lacking else " No agent that needs it lacks it."
    text = (f"{r['title']}: {LABEL[k].lower()} ({have['count']:,} held in {have['path']}) reaches {reaches}.{held}"
            " Take me there opens its row.")
    return _out(text, f"#/p/{pid}/context?reach={k}", "context_reach", [], pid)


def _pack_misses(r: dict[str, Any], pack: str, pid: str) -> dict[str, Any]:
    """What one agent is not given that the records hold."""
    title = r["title"]
    col = next((p for p in r["packs"] if p["id"] == pack), {"label": pack})
    gaps = [g for g in r["gaps"] if pack in g["packs"]]
    if col.get("unavailable"):
        return _out(f"{title}: the {col['label']} is not built yet ({col['unavailable']}), so it knows nothing yet.",
                    f"#/p/{pid}/context", "context_reach", [], pid)
    if not gaps:
        return _out(f"{title}: the {col['label']} is given every kind of knowledge it needs that the records hold.",
                    f"#/p/{pid}/context?reach=goal", "context_reach", [], pid)
    said = "; ".join(f"{g['label'].lower()} ({g['held']['count']:,} held in {g['held']['path']})" for g in gaps)
    return _out(f"{title}: the {col['label']} is not given {said}. Take me there opens the first row; giving it is "
                "a change to its pack.", f"#/p/{pid}/context?reach={gaps[0]['kind']}", "context_reach", [], pid)


def _give_kind(what: str) -> str | None:
    """The kind a "give <what>" names: its own label first (the button's words), else the kind words."""
    from kernel.context_reach_kinds import KINDS

    w = what.lower().strip()
    exact = next((k for k, label in KINDS if label.lower() in w), None)
    return exact or next((ks[0] for word, ks in KIND_WORDS if re.search(word, w)), None)


def _give_pack(words: str) -> str | None:
    return next((p for word, p in PACK_WORDS if re.search(rf"\b({word})\b", words.lower())), None)


def _give_said(r: dict[str, Any], kind: str, pack: str) -> str:
    """One cell in words: its state, why, and the step that works now."""
    from kernel.context_reach_kinds import LABEL

    col = next(p for p in r["packs"] if p["id"] == pack)
    cell, label, mcp = r["cells"][kind][pack], LABEL[kind].lower(), r["cells"][kind].get("mcp") or {}
    state = r["states"].get(cell["state"], cell["state"])
    head = f"{r['title']}: {label} to the {col['label']}: {state} ({cell['why']})."
    if cell["state"] in ("given", "cut"):
        see = "what its budget kept" if cell["state"] == "cut" else "its part"
        return f"{head} It is given already. Next step: open the {col['label']} pack to see {see}."
    if cell["state"] != "held":
        return f"{head} Nothing to give now. Next step: Take me there opens its row."
    now = " A coding agent connected through the MCP tools can ask for it now." if mcp.get("state") == "tool" else ""
    return (f"{head} Next step: open the {col['label']} pack on the Context view to see what it carries, and point "
            f"the agent at {cell.get('held_in') or 'where it is held'} yourself until then.{now} Giving it to the "
            "pack is a change to how the pack is built: a signed proposal for that is not offered yet. Take me there "
            "opens its row.")


def give_answer(factory: Any, here: Any, question: str, persona: str) -> dict[str, Any] | None:
    """The held cell's "how do I give <kind> to the <pack>?", from the reach matrix; None when it names no pack or
    no kind of knowledge."""
    from kernel import context_reach

    m = GIVE.search(question)
    pack = _give_pack(m.group("pack")) if m else None
    if m is None or pack is None:
        return None
    kind = _give_kind(m.group("what"))
    if kind is None:
        return None
    r = context_reach.reach(factory, here, persona=None)
    if not any(p["id"] == pack for p in r["packs"]):
        return None
    return _out(_give_said(r, kind, pack), f"#/p/{here.pid}/context?reach={kind}", "context_reach", [], here.pid)


def _give(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """"How do I give <kind> to the <pack>?" first, before the map answers it about another view."""
    m = GIVE.search(question)
    if m is None or _give_pack(m.group("pack")) is None:
        return None
    here = _here(factory, project, question)
    if here is None:
        return _out(f"Which project? {_ask_where(question)}", "#/projects", "context_reach", [], None)
    return give_answer(factory, here, question, persona)


def reach_answer(factory: Any, here: Any, question: str, persona: str) -> dict[str, Any]:
    from kernel import context_reach

    r = context_reach.reach(factory, here, persona=None)
    q = question.lower()
    pid = here.pid
    kinds = next((ks for word, ks in KIND_WORDS if re.search(word, q)), None)
    if kinds and re.search(r"which agents?|who knows", q):
        return _who_knows(r, kinds[0], pid)
    pack = next((p for word, p in PACK_WORDS if re.search(rf"\b(the )?({word})\b", q)), None)
    if pack is not None:
        return _pack_misses(r, pack, pid)
    gaps = r["gaps"]
    lines = [f"- {g['label']}: {g['held']['count']:,} held in {g['held']['path']}; not given to "
             f"{', '.join(g['labels'])}" for g in gaps[:6]]
    text = "\n".join([r["line"], *lines, "Take me there opens the matrix of what each agent knows."])
    first = gaps[0]["kind"] if gaps else "goal"
    return _out(text, f"#/p/{pid}/context?reach={first}", "context_reach", [], pid)


# -- how far the code moved ------------------------------------------------------------------------------------------

def _lanes_said(d: dict[str, Any], title: str) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    """The lanes in one line: the sources behind (else the first few), and the local folder's note."""
    rows = [r for r in d["rows"] if r["key"] != "repository"]
    behind = [r for r in rows if r.get("commits_since")]
    said = "; ".join(f"{r['label'].lower()}: {r['chip']}" for r in (behind or rows)[:5])
    folder = (d.get("repository") or {}).get("folder") or {}
    text = f"{title}: {said or 'no source is read at a revision yet'}."
    if folder.get("said"):
        text += f" Repository: {folder['said']}."
    return text, behind, folder


def lanes_answer(factory: Any, here: Any, question: str, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops, context_lanes
    from kernel.data_chat import _data_fixes, _fix_proposals

    pid, title = here.pid, here.meta.get("title") or here.pid
    text, behind, folder = _lanes_said(context_lanes.lanes(here), title)
    propose: list[Any] = []
    fixes = _data_fixes(factory, here) if behind else []
    if fixes:
        propose += _fix_proposals(factory, fixes, persona, here)
        text += " Next step: confirm Rihma's suggestion below to read them again, signed once."
    if folder.get("ahead"):
        op = assistant_ops.proposal(factory, "sync_upstream", {"project": pid}, persona=persona, project=here,
                                    summary=f"Sync {title}'s code from where it lives")
        propose += [op] if op else []
        text += " Next step: confirm Sync below to bring its folder's new commits into Rihmasto's copy (read-only)."
    if not propose:
        text += " Nothing to do now; Take me there opens the lanes."
    return _out(text, f"#/p/{pid}/context?lanes=1", "context_lanes", propose, pid)


# -- how deep it was read ----------------------------------------------------------------------------------------------

def _not_cut(context_depth: Any, here: Any, title: str, named: str) -> str:
    """A named file the budget did not cut: read in full, summarised whole for its kind, or not read."""
    for action in ("read", "summarised"):
        f = next((f for f in context_depth.files(here, action, limit=200)["files"]
                  if str(f["path"]).lower().endswith(named.lower())), None)
        if f and action == "read":
            return f"{title}: {named} was read in full."
        if f:
            why = f.get("why") or "a summary"
            return f"{title}: {named} was not cut: it was summarised whole for its kind ({why})."
    return (f"{title}: {named} was not cut; it is not among the files read either, so it was listed, skipped or "
            "never looked at.")


def depth_answer(factory: Any, here: Any, question: str, persona: str) -> dict[str, Any]:
    from kernel import context_depth

    d = context_depth.depth(here)
    pid, title = here.pid, here.meta.get("title") or here.pid
    route = f"#/p/{pid}/context?depth=1"
    if d["state"] != "read":
        return _out(f"{title}: {d['said']}", route, "context_depth", [], pid)
    named = next((m.group(1) for m in FILE.finditer(question) if "." in m.group(1)), None)
    text = f"{title}: {d['said']}."
    if named:
        cut = next((c for c in d["cut"] if str(c["path"]).lower().endswith(named.lower())), None)
        if cut:
            text = f"{title}: yes, {cut['path']} was cut: {cut['given_pct']}% of it was given ({cut['why']})."
        else:
            text = _not_cut(context_depth, here, title, named)
    elif d["cut"]:
        text += " Cut to fit: " + ", ".join(f"{c['path']} ({c['given_pct']}%)" for c in d["cut"][:4]) + "."
    step = d["how"][1] if len(d["how"]) > 1 else d["how"][0]
    text += f" Next step: {step['label']} ({step['why']}). Take me there opens the reading depth."
    return _out(text, route, "context_depth", [], pid)


# -- across projects ---------------------------------------------------------------------------------------------------

def coverage_answer(factory: Any, persona: str) -> dict[str, Any]:
    from kernel import context_coverage

    c = context_coverage.coverage(factory, persona, wait=True)
    worst = [r for r in c["rows"] if r["gaps"]][:3]
    if not worst:
        return _out(f"Knowledge coverage: {c['line']} Take me there opens the grid.", "#/data", "data_coverage", [],
                    None)
    lines = [f"- {r['title']}: " + "; ".join(f"{g['label'].lower()} held but not given to "
                                              + (", ".join(g["packs"][:3]) if g["packs"] else
                                                 f"{g['count']} agent(s)") for g in r["gaps"][:3]) for r in worst]
    first = worst[0]
    text = "\n".join([f"Knowledge coverage: {c['line']}", *lines,
                      f"First step: open {first['title']}'s Context and its first gap's row."])
    route = f"#/p/{first['project']}/context?reach={first['gaps'][0]['kind']}"
    return _out(text, "#/data", "data_coverage", [{"action": "open", "args": {"route": "#/data"},
                                                   "why": "Take me there", "project": None},
                                                  {"action": "open", "args": {"route": route},
                                                   "why": f"Open {first['title']}'s first gap", "project":
                                                   first["project"]}], None)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The area's answer, or None when the question is not one of its own."""
    q = str(question or "")
    given = _give(factory, q, project, persona)
    if given:
        return given
    if COVERAGE.search(q):
        return coverage_answer(factory, persona)
    kind = "reach" if REACH.search(q) else "lanes" if LANES.search(q) else "depth" if DEPTH.search(q) else None
    if kind is None:
        return None
    here = _here(factory, project, q)
    if here is None:
        control = {"reach": "context_reach", "lanes": "context_lanes", "depth": "context_depth"}[kind]
        return _out(f"Which project? {_ask_where(q)}", "#/projects", control, [], None)
    return {"reach": reach_answer, "lanes": lanes_answer, "depth": depth_answer}[kind](factory, here, q, persona)


__all__ = ["answer", "coverage_answer", "depth_answer", "give_answer", "lanes_answer", "reach_answer"]
