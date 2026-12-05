"""What agents working away from this computer did on a project (FR-CLD1): the view, one output, across projects.

``view`` reads git refs already on this computer (kernel/cloud_git.py) and the person's own gh
(kernel/cloud_forge.py), attributes each output by the rules (kernel/cloud_rules.py) and keeps only the agents' work
(a person's own commits are never listed). A commit of a pull request, or on its branch, folds into it; a branch with
a pull request folds into it. Each output says its state in one word set and whose turn it is:

    draft, ci_running, ci_failed, waiting_review, changes_requested, approved, merged, closed, pushed, committed

A person's comment newer than the agent's last commit makes it the agent's turn. What could not be read is in
``cannot_see`` with its fix and the control that fixes it; a figure that needs GitHub is None (not measured) when
GitHub was not read, never 0. Reading records nothing: the snapshot the follow keeps (kernel/cloud_follow.py) only
adds which outputs are recorded, so the view can offer Seen. ``across`` reads the snapshots alone, never gh, so a
page that lists every project waits on nothing.
"""

from __future__ import annotations

import datetime as dt
import re
import time
from typing import Any

from kernel import cloud_forge, cloud_git, cloud_rules
from kernel.agent_sessions import plural

WINDOWS = {"24h": 1, "7d": 7, "30d": 30}
CACHE_S = 120
STATES = ("draft", "ci_running", "ci_failed", "waiting_review", "changes_requested", "approved", "merged",
          "closed", "pushed", "committed")
TURN = {"waiting_review": "person", "approved": "person", "ci_failed": "agent", "changes_requested": "agent",
        "draft": "agent", "ci_running": "nobody", "pushed": "agent", "merged": "nobody", "closed": "nobody",
        "committed": "nobody"}
STATE_WORDS = {"draft": "is a draft", "ci_running": "has checks running", "ci_failed": "failed CI",
               "waiting_review": "waits for your review", "changes_requested": "has changes requested",
               "approved": "is approved and waits to be merged", "merged": "was merged", "closed": "was closed",
               "pushed": "was pushed", "committed": "was committed"}
OUTPUT_ID = re.compile(r"(?:pr-\d{1,7}|commit-[0-9a-f]{7,40}|branch-[A-Za-z0-9._/-]{1,120}|run-\d{1,15})\Z")
_CACHE: dict[tuple[str, str, str], tuple[float, dict[str, Any]]] = {}
KEEP = ("id", "kind", "number", "title", "branch", "base", "url", "state", "turn", "ci", "review", "commits", "at",
        "sha12", "last_commit_at", "last_comment", "labels", "created_at", "updated_at", "merged_at", "closed_at",
        "agent", "label", "harness", "agent_kind", "where", "confidence", "matched_by", "operator", "by",
        "operator_login", "asked_at", "workflow", "opened_by_bot")


def clear_cache() -> None:
    _CACHE.clear()
    cloud_forge.clear_cache()


def snapshot(project: Any) -> dict[str, Any]:
    """What the follow kept: ``seen`` (each output's last known state) and ``last_follow``."""
    doc = project.read(cloud_rules.FILE, {}) or {}
    return {"seen": dict(doc.get("seen") or {}), "last_follow": dict(doc.get("last_follow") or {})}


def _iso(t: dt.datetime) -> str:
    from kernel import asks  # one way to write a UTC instant

    return asks._stamp(t)


def _now(project: Any, now: Any) -> dt.datetime:
    if isinstance(now, dt.datetime):
        return now
    if isinstance(now, str):
        return dt.datetime.fromisoformat(now.replace("Z", "+00:00"))
    return project.factory.clock.now()


# -- each output's state, turn and where ----------------------------------------------------------------------------

def pr_state(o: dict[str, Any]) -> str:
    if o["state"] in ("merged", "closed"):
        return o["state"]
    if o.get("draft"):
        return "draft"
    if o["ci"] in ("failed", "running"):
        return "ci_" + o["ci"]
    return o["review"] if o["review"] in ("changes_requested", "approved") else "waiting_review"


def _run_state(o: dict[str, Any]) -> str:
    from kernel.checks import ci as ci_check

    if o.get("status") not in ("", "completed"):
        return "ci_running"
    return "ci_failed" if o.get("conclusion") in ci_check.FAIL else "committed"


def _local_branches(project: Any) -> dict[str, str]:
    """The branches this computer's coding agent sessions worked on, and where (another machine when the session
    row names one)."""
    try:
        from kernel import agent_sessions

        rows = agent_sessions.sessions(project)["sessions"]
    except (OSError, ValueError, KeyError):
        return {}
    return {str(s["branch"]): (f"another machine ({s['machine']})" if s.get("machine") else "this computer")
            for s in rows if isinstance(s, dict) and s.get("branch")}


def _attributed(o: dict[str, Any], att: dict[str, Any], local: dict[str, str]) -> dict[str, Any]:
    out = {k: v for k, v in o.items() if k != "evidence"}
    where = "cloud" if att.get("where") == "cloud" else local.get(o.get("branch") or "", "unknown")
    out |= {"agent": att["name"], "label": att["label"], "harness": att["harness"], "agent_kind": att["kind"],
            "where": where, "confidence": att["confidence"], "matched_by": att["matched_by"],
            "operator": att.get("operator"), "by": att["label"]}
    human = o.get("kind") == "pr" and o.get("opened_by") and not o.get("opened_by_bot")
    if human and not att.get("operator") and o["opened_by"] != att["name"]:
        out |= {"operator_login": o["opened_by"], "by": f"{att['label']} for {o['opened_by']}"}
    return out


def _turn(out: dict[str, Any]) -> dict[str, Any]:
    out["turn"] = TURN[out["state"]]
    c = out.get("last_comment") or {}
    if out["state"] not in ("merged", "closed", "committed") and c.get("at") and not c.get("is_bot") and \
            str(c["at"]) > str(out.get("last_commit_at") or ""):
        out |= {"turn": "agent", "asked_at": c["at"]}
    return out


# -- putting the readers together -----------------------------------------------------------------------------------

def _prs(forge: dict[str, Any], rules: dict[str, Any], local: dict[str, str], since: str) -> list[dict[str, Any]]:
    out = []
    for o in forge["outputs"]:
        att = cloud_rules.attribute(o["evidence"], rules)
        if att is None or (str(o.get("updated_at") or "") < since and pr_state(o) not in ("waiting_review",
                                                                                          "approved")):
            continue
        out.append(_turn(_attributed(o, att, local) | {"state": pr_state(o)}))
    return out


def _branch_ci(runs: list[dict[str, Any]], branch: str) -> str:
    latest = next((r for r in runs if r.get("branch") == branch), None)
    if latest is None:
        return "none"
    state = _run_state(latest)
    return {"ci_running": "running", "ci_failed": "failed"}.get(state, "passed")


def _branches(git: dict[str, Any], runs: list[dict[str, Any]], rules: dict[str, Any], local: dict[str, str],
              taken: set[str], since: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Agents' branches without a pull request, and the branches in the window no rule matched."""
    out, unmatched = [], []
    by_branch: dict[str, list[dict[str, Any]]] = {}
    for c in git["commits"]:
        by_branch.setdefault(c["branch"], []).append(c)
    for name, head in git["heads"].items():
        commits = by_branch.get(name, [])
        if name in taken or (not commits and str(head.get("at") or "") < since):
            continue
        ev = (commits[0]["evidence"] if commits else cloud_rules.evidence()) | {"branch": name}
        att = next((a for c in commits if (a := cloud_rules.attribute(c["evidence"], rules))), None) or \
            cloud_rules.attribute(ev, rules)
        if att is None:
            unmatched.append(name)
            continue
        o = {"id": f"branch-{name}", "kind": "branch", "number": None, "title": commits[0]["title"] if commits
             else f"Branch {name}", "branch": name, "url": None, "ci": _branch_ci(runs, name), "review": "none",
             "commits": [c["sha12"] for c in commits], "at": head.get("at"), "sha12": head["sha"][:12],
             "last_commit_at": head.get("at"), "state": "pushed"}
        out.append(_turn(_attributed(o, att, local)))
    return out, unmatched


def _commits(git: dict[str, Any], rules: dict[str, Any], local: dict[str, str], folded: set[str]) -> list[dict]:
    out = []
    for c in git["commits"]:
        if c["branch"] != git.get("default_branch") or c["sha12"] in folded:
            continue
        att = cloud_rules.attribute(c["evidence"], rules)
        if att is not None:
            o = c | {"state": "committed", "url": None, "ci": "none", "review": "none", "commits": [c["sha12"]],
                     "number": None, "last_commit_at": c["at"]}
            out.append(_turn(_attributed(o, att, local)))
    return out


def _runs(forge: dict[str, Any], rules: dict[str, Any], local: dict[str, str]) -> list[dict[str, Any]]:
    """Workflow runs a declared identity names (a scheduled agent's own runs)."""
    out = []
    for r in forge["runs"]:
        att = cloud_rules.attribute(r["evidence"], rules)
        if att is not None and "workflow" in att["matched_by"]:
            o = r | {"state": _run_state(r), "ci": "none", "review": "none", "commits": []}
            out.append(_turn(_attributed(o, att, local)))
    return out


def _outputs(project: Any, git: dict[str, Any], forge: dict[str, Any], since: str) -> tuple[list[dict], list[str]]:
    rules = cloud_rules.rules(project.factory, project)
    local = _local_branches(project)
    prs = _prs(forge, rules, local, since)
    folded = {s for p in prs for s in p["commits"]}
    taken = {p["branch"] for p in prs} | {o["branch"] for o in forge["outputs"]}
    branches, unmatched = _branches(git, forge["runs"], rules, local, taken, since)
    folded |= {s for b in branches for s in b["commits"]}
    every = prs + branches + _commits(git, rules, local, folded) + _runs(forge, rules, local)
    every.sort(key=lambda o: str(o.get("at") or ""), reverse=True)
    return [{k: o.get(k) for k in KEEP if k in o} for o in every], unmatched


# -- the view -------------------------------------------------------------------------------------------------------

def _agents(outputs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by: dict[str, dict[str, Any]] = {}
    for o in outputs:
        a = by.setdefault(o["agent"], {"name": o["agent"], "label": o["label"], "harness": o["harness"],
                                       "kind": o["agent_kind"], "where": o["where"], "confidence": o["confidence"],
                                       "matched_by": o["matched_by"], "operator": o.get("operator"), "outputs": []})
        a["outputs"].append(o["id"])
        if o["confidence"] == "certain":
            a["confidence"] = "certain"
        if o["where"] == "cloud":
            a["where"] = "cloud"
    return list(by.values())


def _cannot(git: dict[str, Any], forge: dict[str, Any], own: bool) -> list[dict[str, Any]]:
    """What could not be read, with its fix; ``own`` is whether this computer's gh sign-in is the reader's own."""
    out = []
    if not forge["measured"]:
        out.append({"said": f"Pull requests not measured: {forge['why']}", "fix": forge.get("fix") or [],
                    "control": "reach_test" if forge.get("verdict") else None})
    out += [{"said": x, "fix": [], "control": None} for x in forge.get("cannot_see") or []]
    fix = ["Sync its code now (an adopted project), or fetch in your working copy"]
    out += [{"said": x, "fix": fix, "control": "data_sync"} for x in git["cannot_see"]]
    if forge["measured"] and not own:
        out.append({"said": "Read with the GitHub sign-in of the computer this cockpit runs on", "fix": [],
                    "control": None})
    return out


def _kpis(outputs: list[dict[str, Any]], git: dict[str, Any], forge: dict[str, Any]) -> dict[str, int | None]:
    on = forge["measured"]
    count = (lambda pred: sum(1 for o in outputs if pred(o)) if on else None)   # noqa: E731
    return {"outputs": len(outputs) if (git["measured"] or on) else None,
            "waiting_on_you": count(lambda o: o["turn"] == "person"),
            "waiting_on_agent": count(lambda o: o["turn"] == "agent"),
            "ci_failing": count(lambda o: o["state"] == "ci_failed"),
            "merged": count(lambda o: o["state"] == "merged")}


def _lead(outputs: list[dict[str, Any]]) -> str:
    """The next step, from the output that most needs someone: waiting on you, then failed CI, then the newest."""
    first = next((o for o in outputs if o["turn"] == "person"), None) or \
        next((o for o in outputs if o["state"] == "ci_failed"), None) or outputs[0]
    lead = f"{_name(first)} {STATE_WORDS[first['state']]}"
    return lead + {"person": ": open it", "agent": ": tell the agent"}.get(first["turn"], "")


def _said(title: str, window: str, outputs: list[dict[str, Any]], git: dict[str, Any], forge: dict[str, Any]) -> str:
    days = WINDOWS[window]
    span = "24 hours" if days == 1 else f"{days} days"
    if not git["measured"] and not forge["measured"]:
        return f"Not measured: {forge.get('why') or (git['cannot_see'] or ['nothing could be read'])[0]}."
    if not outputs:
        from_where = "GitHub and git" if forge["measured"] else "git only (pull requests not measured)"
        return f"No agent output on {title} in the last {span} (read from {from_where})."
    more = "; ".join(f"{a['label']} ({a['where']}): {plural(len(a['outputs']), 'output')}"
                     for a in _agents(outputs)[:4])
    tail = "" if forge["measured"] else " Pull requests not measured."
    return f"On {title}, in the last {span}: {_lead(outputs)}. {more}.{tail}"


def _name(o: dict[str, Any]) -> str:
    if o["kind"] == "pr":
        return f"PR #{o['number']} by {o['by']}"
    return f"{o['by']}'s {o['kind']} {o.get('branch') or o.get('sha12') or ''}".rstrip()


def view(project: Any, window: str = "24h", *, now: Any = None, fresh: bool = False) -> dict[str, Any]:
    """The project's cloud and remote agents' outputs in the window (24h, 7d, 30d), kept CACHE_S seconds."""
    if window not in WINDOWS:
        raise ValueError(f"the window is one of {', '.join(WINDOWS)}")
    key = (str(project.factory.home), project.pid, window)
    kept = _CACHE.get(key)
    if kept and not fresh and now is None and time.monotonic() - kept[0] < CACHE_S:
        return dict(kept[1]) | {"recorded": _recorded(project)}
    at = _now(project, now)
    since = _iso(at - dt.timedelta(days=WINDOWS[window]))
    git = cloud_git.read(project, since)
    forge = cloud_forge.read(project, since)
    outputs, unmatched = _outputs(project, git, forge, since)
    from kernel import cloud_reply

    title = project.meta.get("title") or project.pid
    out = {"project": project.pid, "title": title, "window": window, "windows": list(WINDOWS), "since": since,
           "now": _iso(at), "measured": {"git": git["measured"], "forge": forge["measured"]},
           "agents": _agents(outputs), "outputs": outputs,
           "waiting": {t: [o["id"] for o in outputs if o["turn"] == t] for t in ("person", "agent")},
           "kpis": _kpis(outputs, git, forge), "fresh": git["fresh"], "slug": forge.get("slug"),
           "cannot_see": _cannot(git, forge, cloud_reply.posts_as_person(project.factory)), "unmatched": unmatched[:5],
           "forge_verdict": forge.get("verdict"), "said": _said(title, window, outputs, git, forge),
           "archived": bool(project.meta.get("archived"))}
    _CACHE[key] = (time.monotonic(), out)
    return dict(out) | {"recorded": _recorded(project)}


def _recorded(project: Any) -> dict[str, int]:
    return {k: int(v["seq"]) for k, v in snapshot(project)["seen"].items() if isinstance(v.get("seq"), int)}


# -- one output, and across projects --------------------------------------------------------------------------------

def _trail(project: Any, output_id: str) -> dict[str, list[dict[str, Any]]]:
    from kernel import agent_channel, asks

    records = [{"seq": r["seq"], "kind": r["event"]["kind"], "at": r["event"].get("at"),
                "state": r["event"]["payload"].get("state")}
               for r in project.ledger().records() if isinstance(r, dict) and r.get("event", {}).get("kind", "")
               .startswith("cloud_") and r["event"].get("payload", {}).get("output") == output_id]
    posts = [{"id": m["id"], "at": m["at"], "text": m["text"]} for m in agent_channel.read(project)["messages"]
             if (m.get("trace") or {}).get("cloud_output") == output_id]
    asked = [{"id": a["id"], "state": a["state"], "at": a.get("at"), "text": a.get("text")}
             for a in asks.listed(project) if (a.get("source") or {}).get("cloud_output") == output_id]
    return {"records": records, "posts": posts, "asks": asked}


def detail(project: Any, output_id: str) -> dict[str, Any]:
    """One output with its trail: its ledger records, the channel posts and the asks about it."""
    if not OUTPUT_ID.match(str(output_id or "")):
        raise ValueError("an output is pr-<n>, commit-<sha>, branch-<name> or run-<id>")
    v = view(project, "30d")
    found = next((o for o in v["outputs"] if o["id"] == output_id), None)
    kept = snapshot(project)["seen"].get(output_id)
    if found is None and kept is None:
        raise KeyError(f"{project.pid} has no agent output {output_id} in the last 30 days")
    return {"output": found or (dict(kept) | {"id": output_id, "as_of": kept.get("updated_at")}),
            "trail": _trail(project, output_id), "measured": v["measured"], "recorded": v["recorded"].get(output_id)}


def _project_row(p: Any, snap: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """A project's counts and what waits on a person; when its last follow could not read GitHub the counts are None
    (not measured, never 0) with the reason, and nothing of it is listed as waiting."""
    title = p.meta.get("title") or p.pid
    last = snap["last_follow"]
    row = {"project": p.pid, "title": title, "measured": last.get("measured"), "followed_at": last.get("at")}
    if not (last.get("measured") or {}).get("forge"):
        why = next((w for w in last.get("why") or [] if str(w).startswith("Pull requests not measured")), None)
        return row | {"waiting_on_you": None, "waiting_on_agent": None,
                      "why": str(why or "GitHub was not read on its last follow")}, []
    mine = [dict(s) | {"id": k, "project": p.pid, "project_title": title}
            for k, s in snap["seen"].items() if s.get("turn") == "person"]
    return row | {"waiting_on_you": len(mine), "why": None,
                  "waiting_on_agent": sum(1 for s in snap["seen"].values() if s.get("turn") == "agent")}, mine


def _across_said(rows: list[dict[str, Any]], waiting: list[dict[str, Any]]) -> str:
    blind = [r for r in rows if r["waiting_on_you"] is None]
    tail = " ".join(f"Not measured on {r['title']}: {r['why'].removeprefix('Pull requests not measured: ')}"
                    .rstrip(".") + "." for r in blind[:4])
    if waiting:
        where = plural(sum(1 for r in rows if r["waiting_on_you"]), "project")
        return f"{plural(len(waiting), 'agent output')} waiting on you across {where}." + (" " + tail if tail else "")
    if rows and len(blind) == len(rows):
        return tail
    if blind:
        return f"Nothing from cloud agents waits on you on the {plural(len(rows) - len(blind), 'project')} read. {tail}"
    if rows:
        return "No cloud agent's output waits on you."
    return "No project's cloud agents have been followed yet: open a project's Cloud agents and press Read now."


def across(factory: Any, *, window: str = "24h") -> dict[str, Any]:
    """Every project's outputs waiting on a person, newest first, and each project's counts: from the snapshots the
    follow keeps, never from git or gh. An archived project is left out."""
    if window not in WINDOWS:
        raise ValueError(f"the window is one of {', '.join(WINDOWS)}")
    rows, waiting = [], []
    for p in factory.projects():
        snap = snapshot(p) if not p.pid.startswith("_") and not p.meta.get("archived") else None
        if not snap or (not snap["last_follow"] and not snap["seen"]):
            continue
        row, mine = _project_row(p, snap)
        rows.append(row)
        waiting += mine
    waiting.sort(key=lambda w: str(w.get("updated_at") or w.get("first_seen") or ""), reverse=True)
    rows.sort(key=lambda r: (-(r["waiting_on_you"] or 0), r["waiting_on_you"] is not None, r["title"]))
    return {"window": window, "projects": rows, "waiting": waiting, "said": _across_said(rows, waiting)}


__all__ = ["CACHE_S", "OUTPUT_ID", "STATES", "TURN", "WINDOWS", "across", "clear_cache", "detail", "pr_state",
           "snapshot", "view"]
