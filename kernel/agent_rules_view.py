"""A project's agent context in one answer, and its record written again (FR-AGR1, on kernel/agent_rules.py).

- ``recorded(project, srcs)``: Rihmasto's record (``agent_context.json``) against the code now: missing, behind
  (each file added or gone since, by source), or current, with when it was read and by which ledger record;
- ``drift(project, srcs)``: where the rules agents are given disagree, each finding with its files and lines, the
  words a person reads and the instruction Rihma would hand a coding agent to set it right:
  ``tests_disagree`` (two rule files at a root tell agents different test commands), ``runner_differs`` (the rules
  state a test command other than the one a person set for the project, kernel/runner_record.py ``chosen``) and
  ``section_old`` (Rihmasto's section in a rule file names an older contract, or another project);
- ``view(project)``: the page's whole answer: the sources, each agent's row, the record, the drift, the sessions
  per agent with their swarm lanes, the changes already handed to an agent and still open (``handed``), one sentence
  of where it stands and what to do;
- ``record(project, person=, persona=)``: writes ``agent_context.json`` (the main source in the shape kernel/ide.py
  ``record`` writes, plus each part's files and who recorded it) and logs ``agent_context_read``.

Only ``record`` writes, and only into Rihmasto's own record of the project, never into a project folder.
"""

from __future__ import annotations

from typing import Any

from kernel import agent_rules as ar
from kernel.insights.lines import count as plural

TEST_WORD = "test command"


def applies(project: Any) -> bool:
    """Whether agent context is a question for the project: one whose code lives elsewhere (adopted, attached, a
    folder brought in, or made of parts). Rihmasto's own records and a project it builds itself are not."""
    if project.pid.startswith("_"):
        return False
    if project.meta.get("source_kind") in ("adopted", "attached", "folder"):
        return True
    from kernel import project_parts

    return bool(project_parts.parts(project))


def _paths(doc: dict[str, Any]) -> set[str]:
    return {e["path"] for g, _ in ar.GROUPS for e in doc.get(g) or [] if isinstance(e, dict) and e.get("path")}


def _now_paths(srcs: list[dict[str, Any]]) -> set[str]:
    out = set()
    for s in srcs:
        prefix = "" if s["key"] == "main" else s["label"] + ": "
        out |= {prefix + p for p in _paths(s.get("ctx") or {})}
    return out


def _kept_paths(doc: dict[str, Any]) -> set[str]:
    out = _paths(doc)
    for part in doc.get("parts") or []:
        if isinstance(part, dict):
            out |= {f"{part.get('label')}: {p}" for p in part.get("files") or []}
    return out


def _last_read(project: Any) -> tuple[int | None, str | None]:
    seq, at = None, None
    for record in project.ledger().records():
        ev = (record.get("event") if isinstance(record, dict) else None) or {}
        if ev.get("kind") in ("agent_context_found", "agent_context_read"):
            seq, at = record.get("seq"), ev.get("at")
    return seq, at


def _behind(kept: int, added: list[str], gone: list[str]) -> str:
    if not added and not gone:
        return f"recorded {plural(kept, 'file')}, the same as the code holds now"
    return (f"recorded {plural(kept, 'file')}; since then {plural(len(added), 'file')} came"
            + (f" and {len(gone)} went" if gone else ""))


def recorded(project: Any, srcs: list[dict[str, Any]]) -> dict[str, Any]:
    """The record against the code now (see the module's docstring)."""
    readable = [s for s in srcs if s["read"]]
    doc = project.read(ar.FILE, None)
    now = _now_paths(readable)
    if not isinstance(doc, dict):
        return {"state": "missing", "file": ar.FILE, "now": len(now), "added": sorted(now)[:40], "gone": [],
                "why": "no record of the agents' rules is kept here yet" + (
                    f"; the code holds {plural(len(now), 'file')} for coding agents" if now else ""),
                "readable": bool(readable)}
    seq, at = _last_read(project)
    kept = _kept_paths(doc)
    unread = {s["label"] for s in srcs if not s["read"]}
    kept_here = {p for p in kept if not any(p.startswith(u + ": ") for u in unread)}
    added, gone = sorted(now - kept_here), sorted(kept_here - now)
    at = (doc.get("recorded") or {}).get("at") or at
    state = "behind" if added or gone else "ok"
    return {"state": state, "file": ar.FILE, "at": at, "seq": seq, "kept": len(kept), "now": len(now),
            "added": added[:40], "gone": gone[:40], "why": _behind(len(kept), added, gone),
            "readable": bool(readable),
            "by": (doc.get("recorded") or {}).get("by")}


# -- drift -----------------------------------------------------------------------------------------------------------

def _norm(cmd: str) -> str:
    """A command as compared: its words, without a trailing shell comment or the backticks around it."""
    return " ".join(str(cmd).split(" #", 1)[0].split()).strip("`")


def _same(a: str, b: str) -> bool:
    a, b = _norm(a), _norm(b)
    return a == b or a.startswith(b + " ") or b.startswith(a + " ")


def _readers(path: str) -> str:
    names = [w for a, w in ar.AGENTS.items() if ar.reads(a, path)]
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names) or "no agent"


def _tests_disagree(s: dict[str, Any]) -> list[dict[str, Any]]:
    tests = s["ctx"].get("root_tests") or {}
    files = sorted(tests)
    out = []
    for i, a in enumerate(files):
        for b in files[i + 1:]:
            if any(_same(x, y) for x in tests[a] for y in tests[b]):
                continue
            where = "" if s["key"] == "main" else f" in {s['label']}"
            out.append({"kind": "tests_disagree", "files": [a, b], "source": s["label"],
                        "said": f"{a}{where} tells {_readers(a)} to test with `{tests[a][0]}`; {b} tells "
                                f"{_readers(b)} `{tests[b][0]}`",
                        "do": f"Make {a} and {b} state the same {TEST_WORD} (or make one point to the other)"})
    return out


def declared(project: Any) -> dict[str, Any] | None:
    """The test command the project declares: the newest a person set (kernel/runner_record.py), else the one its
    own pipeline runs; never one Rihmasto found by rule or read from the rules themselves."""
    from kernel import runner_record

    said = runner_record.chosen(project)
    if said and said.get("chosen") and said.get("roots"):
        return said
    return next((p for p in runner_record.places(project) if p["kind"] == "ci" and p.get("roots")), None)


def _runner_differs(project: Any, main: dict[str, Any]) -> list[dict[str, Any]]:
    tests = main["ctx"].get("root_tests") or {}
    chosen = declared(project) if tests else None
    if not chosen:
        return []
    declared_cmds = [r["command"] for r in chosen["roots"]]
    wrong = {f: cmds for f, cmds in tests.items() if not any(_same(c, d) for c in cmds for d in declared_cmds)}
    if not wrong:
        return []
    command = next((d for d in declared_cmds if "test" in d.lower()), declared_cmds[0])
    first = sorted(wrong)[0]
    return [{"kind": "runner_differs", "files": sorted(wrong), "source": "main",
             "said": f"{first} tells agents to test with `{_norm(wrong[first][0])}`, but the project's tests run with "
                     f"`{command}` ({chosen['said']})",
             "do": f"Make the {TEST_WORD} in {', '.join(sorted(wrong))} match `{command}` ({chosen['said']}), or "
                   "say in them why it differs"}]


def _section_old(project: Any, s: dict[str, Any]) -> list[dict[str, Any]]:
    revision = str((project.read("contract.json", None) or {}).get("revision") or "")[:19]
    out = []
    for sec in s["ctx"].get("sections") or []:
        if sec["pid"] != project.pid:
            out.append({"kind": "section_old", "files": [sec["file"]], "source": s["label"],
                        "said": f"Rihmasto's section in {sec['file']} is for another project ({sec['pid']})",
                        "do": f"Replace Rihmasto's section in {sec['file']} with this project's "
                              f"(`rihmasto ide {project.pid} --section`)"})
        elif revision and sec["revision"] and sec["revision"] != revision:
            out.append({"kind": "section_old", "files": [sec["file"]], "source": s["label"],
                        "said": f"Rihmasto's section in {sec['file']} names contract revision {sec['revision']}; "
                                f"the contract is now at {revision}",
                        "do": f"Paste the newer section into {sec['file']} (`rihmasto ide {project.pid} --section`)"})
    return out


def drift(project: Any, srcs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Where the rules agents are given disagree with each other or with what the project declares."""
    out: list[dict[str, Any]] = []
    for s in srcs:
        if not s["read"]:
            continue
        out += _tests_disagree(s) + _section_old(project, s)
        if s["key"] == "main":
            out += _runner_differs(project, s)
    for n, d in enumerate(out, 1):
        d["id"] = f"drift-{n}"
    return out


# -- the whole answer ------------------------------------------------------------------------------------------------

def _said(rows: list[dict[str, Any]], rec: dict[str, Any], found: list[dict[str, Any]], srcs: list[dict[str, Any]],
          given: dict[str, dict[str, Any]]) -> dict[str, str]:
    files = sum(sum(s["counts"].values()) for s in srcs if s["read"])
    working = [r for r in rows if r["working"]]
    bare = [r["word"] for r in working if r["state"] == "gap"]
    tells = (f"Coding agents get their rules here from {plural(files, 'file')}; "
             + (f"{', '.join(r['word'] for r in working)} worked here" if working else "no coding agent was seen working "
                "here on this computer") + ".")
    return {"tells": tells, "do": _todo(rec, found, bare, not files and any(s["read"] for s in srcs), given)}


def _todo(rec: dict[str, Any], found: list[dict[str, Any]], bare: list[str], no_rules: bool,
          given: dict[str, dict[str, Any]]) -> str:
    """The one next step, the most needed first; a change already with an agent is followed, not asked for again."""
    if rec["state"] == "missing" and rec["readable"] and rec["now"]:
        return "Record the rules: none of them is recorded yet"
    if found and "align" not in given:
        return f"Set the drift right: {found[0]['said']}"
    if bare and "cover" not in given:
        return f"Give {', '.join(bare)} rules it reads"
    if rec["state"] == "behind":
        return "Record the rules again: the code changed since"
    if no_rules and "write" not in given:
        return "Write the project's rules for its agents (AGENTS.md or CLAUDE.md)"
    waiting = next(iter(given.values()), None)
    return (f"Follow the change handed to {waiting['target']} ({waiting['id']}, {str(waiting['at'])[:10]}) on the Swarm"
            if waiting else "")


def view(project: Any, *, home: Any = None) -> dict[str, Any]:
    """The project's agent context now against what it should be (see the module's docstring)."""
    if not applies(project):
        return {"applies": False, "project": project.pid}
    srcs = ar.sources(project)
    seen = ar.used(project, home=home)
    rows = ar.agent_rows(srcs, seen)
    rec = recorded(project, srcs)
    found = drift(project, srcs)
    public = [{k: v for k, v in s.items() if k != "ctx"} | {"stated": (s.get("ctx") or {}).get("stated") or [],
                                                            "sections": (s.get("ctx") or {}).get("sections") or [],
                                                            "samples": (s.get("ctx") or {}).get("samples") or []}
              for s in srcs]
    out = {"applies": True, "project": project.pid, "title": project.meta.get("title") or project.pid,
           "sources": public, "agents": rows, "record": rec, "drift": found, "cannot_see": seen["cannot_see"],
           "groups": [{"key": g, "label": w} for g, w in ar.GROUPS]}
    from kernel import agent_rules_score    # the changes already handed to an agent (its mailbox), never asked twice

    out["handed"] = agent_rules_score.handed(project, out)
    return out | {"lede": _said(rows, rec, found, srcs, out["handed"])}


def record(project: Any, *, person: str, persona: str) -> dict[str, Any]:
    """Write Rihmasto's record of the project's agent rules from the code now, signed; refused when nothing reads."""
    if not applies(project):
        raise ValueError("Rihmasto's own records have no agent rules to record")
    ar.clear_cache()
    srcs = ar.sources(project)
    if not any(s["read"] for s in srcs):
        raise ValueError(f"nothing could be read: {srcs[0]['read_from']}")
    main = srcs[0].get("ctx") or {}
    doc = {k: v for k, v in main.items() if k not in ("sections", "root_tests")}
    doc |= {"read_from": srcs[0]["read_from"],
            "parts": [{"label": s["label"], "path": s.get("path"), "read_from": s["read_from"], "read": s["read"],
                       "counts": s.get("counts") or {}, "files": sorted(_paths(s.get("ctx") or {}))}
                      for s in srcs[1:]],
            "recorded": {"at": project.factory.clock.stamp(), "by": person, "persona": persona}}
    project.write(ar.FILE, doc)
    total = sum(sum((s.get("counts") or {}).values()) for s in srcs)
    project.log("agent_context_read", {"person": person, "persona": persona, "files": total,
                                       "parts": len(srcs) - 1, **(srcs[0].get("counts") or {})})
    return {"said": f"Recorded {plural(total, 'file')} the coding agents read here"
                    + (f", across the main source and {plural(len(srcs) - 1, 'part')}" if len(srcs) > 1 else ""),
            "record": recorded(project, srcs)}


__all__ = ["applies", "drift", "record", "recorded", "view"]
