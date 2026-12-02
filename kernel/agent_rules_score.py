"""Agent context on the scorecard and in Rihma's suggestions (FR-AGR1, on kernel/scorecard.py and kernel/fixes.py).

Columns, for every project but Rihmasto's own records (kernel/agent_rules_view.py measures them):

- **Recorded**: ok when Rihmasto's record of the agents' rules is the code's now; needs a look when files came or
  went since; missing when there is none (the owner counted 15 of 22 projects with one), and nothing to record yet
  while the code holds no file for coding agents;
- **Rules**: ok with how many rule files the agents get; suggested when the code gives them none, with the writing
  handed to the agent working there (or the next one that comes);
- **Agents**: ok when every coding agent seen working here reads a rule file; missing when one reads none (Cursor
  on a project with only CLAUDE.md, Claude Code on one with only AGENTS.md); suggested when none was seen;
- **Drift**: ok when the rules agree; needs a look with how many disagree (kernel/agent_rules_view.py ``drift``);
- **Parts**: on a project made of several folders, whether each part's rules could be read here.

The fixes, each across every project it fits and applied through ``apply_fixes``, signed once:

- ``context.record-missing`` (P2) and ``context.record`` (P3): Rihmasto records the rules from the code
  (``record_agent_rules``), writing only its own ``agent_context.json``;
- ``context.cover`` (P2), ``context.write`` (P3) and ``context.align`` (P2): Rihma hands the coding agent working
  there the exact change to make in the project's own rule files (``nudge_agent``), followed on the Swarm from sent
  to delivered to answered. Rihmasto never writes a project's files itself. A change already handed over and not
  answered yet is said on its cell (``handed``) and not offered again.
"""

from __future__ import annotations

import time
from typing import Any

from kernel import agent_rules_view as arv
from kernel import fixes
from kernel.insights.lines import count as plural
from kernel.scorecard import Cell, Column, Provider, href

AREA = "context"
PERSONAS = ("developer", "ai_architect", "it", "business_owner")
KEEP_S = 20
_seen: dict[str, tuple[float, dict[str, Any]]] = {}


def _view(project: Any) -> dict[str, Any]:
    """The project's view, kept a few seconds so a grid's columns, cells and fixes read the folders once."""
    hit = _seen.get(project.pid)
    if hit and time.time() - hit[0] < KEEP_S:
        return hit[1]
    out = arv.view(project)
    _seen[project.pid] = (time.time(), out)
    return out


def forget(pid: str | None = None) -> None:
    if pid is None:
        _seen.clear()
    else:
        _seen.pop(pid, None)


def columns(project: Any) -> list[Column]:
    if not arv.applies(project):
        return []
    cols = [Column("recorded", "Recorded", "whether Rihmasto's record of the agents' rules is the code's "
                                           "now", PERSONAS),
            Column("rules", "Rules", "how many rule files the coding agents get", PERSONAS),
            Column("agents", "Agents", "whether every coding agent working here reads a rule file", PERSONAS),
            Column("drift", "Drift", "whether the rules agents get agree with each other and the project", PERSONAS)]
    if len(_view(project)["sources"]) > 1:
        cols.append(Column("parts", "Parts", "whether each part's rules could be read here", ("developer", "it")))
    return cols


def _recorded(pid: str, rec: dict[str, Any]) -> Cell:
    ev = href(pid, "aitools", "record")
    if not rec["readable"]:
        return Cell("unavailable", why="nothing of the project's code can be read here", evidence_href=ev)
    if rec["state"] == "missing" and not rec["now"]:
        return Cell("na", label="nothing yet", why="the code holds no file for coding agents yet, so there is nothing "
                    "to record: once it does, the record is offered here", evidence_href=ev)
    if rec["state"] == "missing":
        return Cell("gap", label="not recorded", why=rec["why"], evidence_href=ev, fix="context.record-missing")
    if rec["state"] == "behind":
        return Cell("look", count=len(rec["added"]) + len(rec["gone"]), label="behind", why=rec["why"],
                    evidence_href=ev, fix="context.record")
    return Cell("ok", label=plural(rec["kept"], "file"), why=rec["why"], evidence_href=ev)


def _handed_cell(pid: str, n: dict[str, Any], what: str) -> Cell:
    """A change already handed to an agent and not answered yet: said with where it stands, never offered twice."""
    state = "delivered" if n["state"] == "delivered" else "not delivered yet"
    return Cell("look", label="handed to an agent", why=f"{what}: handed to {n['target']} {str(n['at'])[:10]} "
                f"({n['id']}, {state}); follow it on the Swarm", evidence_href=href(pid, "swarm"))


def _rules(pid: str, v: dict[str, Any], given: dict[str, dict[str, Any]]) -> Cell:
    read = [s for s in v["sources"] if s["read"]]
    ev = href(pid, "aitools", "agents")
    if not read:
        return Cell("unavailable", why=v["sources"][0]["read_from"], evidence_href=ev)
    n = sum(s["counts"]["instructions"] for s in read)
    if n:
        return Cell("ok", count=n, label=plural(n, "rule file"), why=v["lede"]["tells"], evidence_href=ev)
    if "write" in given:
        return _handed_cell(pid, given["write"], "the project's rules for its agents")
    working = [r for r in v["agents"] if r["working"]]
    who = working[0]["word"] if working else "the next coding agent that works here"
    return Cell("suggested", label="none", why="the code gives coding agents no rule file (no AGENTS.md, CLAUDE.md or "
                f"rules folder): Rihma can have {who} write them", evidence_href=ev, fix="context.write")


def _agents(pid: str, v: dict[str, Any], given: dict[str, dict[str, Any]]) -> Cell:
    working = [r for r in v["agents"] if r["working"]]
    bare = [r for r in working if r["state"] == "gap"]
    ev = href(pid, "aitools", "agents")
    if bare and "cover" in given:
        return _handed_cell(pid, given["cover"], f"the change that gives {bare[0]['word']} the rules")
    if bare:
        return Cell("gap", count=len(bare), label=f"{bare[0]['word']}: none",
                    why="; ".join(r["why"] for r in bare), evidence_href=ev,
                    fix="context.cover" if any(r["counts"]["instructions"] for r in v["agents"]) else None)
    if not working:
        return Cell("suggested", label="none seen", why="no coding agent session ran in its folders on this "
                    "computer and none posted to its channel", evidence_href=href(pid, "swarm"))
    return Cell("ok", count=len(working), label=f"{len(working)} covered",
                why=", ".join(r["why"] for r in working), evidence_href=ev)


def _drift(pid: str, v: dict[str, Any], given: dict[str, dict[str, Any]]) -> Cell:
    found = v["drift"]
    ev = href(pid, "aitools", "drift")
    if found and "align" in given:
        return _handed_cell(pid, given["align"], "the change that sets the rules straight")
    if found:
        return Cell("look", count=len(found), label=f"{len(found)} differ", why=found[0]["said"], evidence_href=ev,
                    fix="context.align")
    if not any(s["read"] and s["counts"]["instructions"] for s in v["sources"]):
        return Cell("na", why="no rule file to compare")
    return Cell("ok", label="agree", why="the rule files agree on the test command, with the project's test runner "
                "and with Rihmasto's contract", evidence_href=ev)


def _parts(pid: str, v: dict[str, Any]) -> Cell:
    parts = v["sources"][1:]
    away = [s for s in parts if not s["read"]]
    ev = href(pid, "aitools", "sources")
    if away:
        return Cell("unavailable", count=len(away), label=f"{len(away)} not here",
                    why="; ".join(s["read_from"] for s in away), evidence_href=ev)
    return Cell("ok", label=f"{len(parts)} of {len(parts)} read", why="every part's rules were read here",
                evidence_href=ev)


def cells(project: Any) -> dict[str, Cell]:
    v = _view(project)
    pid = project.pid
    given = v["handed"] if "handed" in v else handed(project, v)
    out = {"recorded": _recorded(pid, v["record"]), "rules": _rules(pid, v, given), "agents": _agents(pid, v, given),
           "drift": _drift(pid, v, given)}
    if len(v["sources"]) > 1:
        out["parts"] = _parts(pid, v)
    return out


PROVIDER = Provider(area=AREA, title="Agent context", columns=columns, cells=cells,
                    href=lambda pid: href(pid, "aitools"), personas=PERSONAS)


# -- fixes ----------------------------------------------------------------------------------------------------------

def _target(v: dict[str, Any]) -> str:
    """The coding agent to hand a change to: the one that worked here most lately, else any that comes."""
    from kernel import nudge

    working = sorted((r for r in v["agents"] if r["working"]), key=lambda r: str(r["last_at"] or ""), reverse=True)
    return next((r["agent"] for r in working if r["agent"] in nudge.TARGETS), nudge.ANY)


def cover_text(v: dict[str, Any], row: dict[str, Any]) -> str:
    """The change Rihma hands an agent that reads none of the project's rules."""
    files = {f["path"].lower() for r in v["agents"] for g in r["files"].values() for f in g}
    if row["agent"] == "claude-code" and "agents.md" in files:
        return ("Add a CLAUDE.md at the repository's root holding the one line @AGENTS.md, so Claude Code reads the "
                "same rules as the other coding agents. Commit it on a branch and say so here.")
    if "claude.md" in files:
        return (f"Add an AGENTS.md at the repository's root that points to CLAUDE.md (or holds the same rules), so "
                f"{row['word']} reads the project's rules too. Commit it on a branch and say so here.")
    return write_text()


def align_text(v: dict[str, Any]) -> str:
    """The change Rihma hands an agent where the project's rules disagree."""
    text = "The project's rules disagree. " + " ".join(f"{d['said']}: {d['do']}." for d in v["drift"][:5]) + \
        " Commit the change on a branch and say so here."
    return text[:1900]


def handed(project: Any, v: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """The area's changes already handed to a coding agent and still open (sent or delivered, not answered or
    withdrawn), by fix kind ("write", "cover", "align"): the same text as Rihma would send now, read from the
    mailbox (kernel/nudge.py), so a change is never handed twice and the page says where it stands."""
    from kernel import nudge

    row = next((r for r in v["agents"] if r["working"] and r["state"] == "gap"), None)
    texts = {"write": write_text(), **({"cover": cover_text(v, row)} if row else {}),
             **({"align": align_text(v)} if v["drift"] else {})}
    try:
        waiting = [n for n in nudge.listed(project) if n["state"] in ("sent", "delivered")]
    except (OSError, ValueError, KeyError):
        return {}
    out = {}
    for kind, text in texts.items():
        body = " ".join(text.split())
        hit = next((n for n in waiting if n.get("text") == body), None)
        if hit:
            out[kind] = {k: hit.get(k) for k in ("id", "at", "state", "target", "to")}
    return out


def write_text() -> str:
    return ("Write the project's rules for coding agents: an AGENTS.md at the repository's root (how to build, test "
            "and lint it, its conventions, what not to touch) and a CLAUDE.md holding @AGENTS.md. Commit them on a "
            "branch and say so here.")


def _add(groups: dict[str, dict[str, Any]], fid: str, project: Any, args: dict[str, Any] | None = None,
         said: str = "") -> None:
    g = groups.setdefault(fid, {"args": {}, "said": []})
    g["args"][project.pid] = args or {}
    g["said"].append(f"{project.meta.get('title') or project.pid}" + (f" ({said})" if said else ""))


def _project_fixes(groups: dict[str, dict[str, Any]], p: Any) -> None:
    v = _view(p)
    c = cells(p)
    to = _target(v)
    if c["recorded"].fix:
        _add(groups, c["recorded"].fix, p, said=c["recorded"].why)
    if c["rules"].fix:
        _add(groups, "context.write", p, {"to": to, "kind": "instruct", "text": write_text()}, "no rule file")
    if c["agents"].fix:
        row = next(r for r in v["agents"] if r["working"] and r["state"] == "gap")
        _add(groups, "context.cover", p, {"to": row["agent"] if row["agent"] in _targets() else to, "kind": "instruct",
                                          "text": cover_text(v, row)}, row["why"])
    if c["drift"].fix:
        _add(groups, "context.align", p, {"to": to, "kind": "instruct", "text": align_text(v)}, v["drift"][0]["said"])


def _targets() -> dict[str, str]:
    from kernel import nudge

    return nudge.TARGETS


FIXES = {   # id: (kind, title, op, priority, what it writes)
    "context.record-missing": ("record_agent_rules", "Record the rules your coding agents read", "record_agent_rules",
                               "P2", ["agent_context.json (Rihmasto's own record; nothing in the project's folders)"]),
    "context.record": ("record_agent_rules", "Record the agents' rules again: the code changed", "record_agent_rules",
                       "P3", ["agent_context.json (Rihmasto's own record; nothing in the project's folders)"]),
    "context.cover": ("agent_rules_cover", "Give every working agent the project's rules", "nudge_agent", "P2",
                      ["a nudge in the agent channel and mailbox; the agent changes the files, on a branch"]),
    "context.write": ("agent_rules_write", "Have the agent write the project's rules", "nudge_agent", "P3",
                      ["a nudge in the agent channel and mailbox; the agent changes the files, on a branch"]),
    "context.align": ("agent_rules_align", "Set the agents' rules straight where they disagree", "nudge_agent", "P2",
                      ["a nudge in the agent channel and mailbox; the agent changes the files, on a branch"]),
}


def provide(factory: Any, project: Any = None) -> list[fixes.Fix]:
    """The agent-context fixes, one per kind across the projects it fits."""
    projects = [project] if project is not None else factory.projects()
    groups: dict[str, dict[str, Any]] = {}
    for p in projects:
        if not arv.applies(p) or p.meta.get("archived"):
            continue
        try:
            _project_fixes(groups, p)
        except (OSError, ValueError, KeyError):
            continue
    out = []
    for fid, g in sorted(groups.items()):
        kind, title, op, priority, writes = FIXES[fid]
        pids = list(g["args"])
        out.append(fixes.Fix(
            id=fid, area=AREA, kind=kind, title=title, op=op, projects=pids, args=g["args"], priority=priority,
            cause=f"agent_rules_{fid.split('.')[1]}",
            evidence={"said": f"{plural(len(pids), 'project')}: " + "; ".join(g["said"][:4])
                      + (f" and {len(pids) - 4} more" if len(pids) > 4 else ""), "count": len(pids),
                      "href": "#/agentops"},
            writes={pid: [f"projects/{pid}/{w}" if w.startswith("agent_context") else w for w in writes]
                    for pid in pids}))
    return out


fixes.register(AREA, provide)

__all__ = ["AREA", "FIXES", "PROVIDER", "align_text", "cells", "columns", "cover_text", "forget", "handed", "provide",
           "write_text"]
