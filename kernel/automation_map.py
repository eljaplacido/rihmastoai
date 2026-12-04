"""What runs by itself, and where (FR-AUM1, FB-0014): every automation, scheduled check, CI workflow and git hook of a
project in one shape, placed on the machine or service that runs it, with what it reads and why it exists.

The owner (FB-0014): Automations showed a flat list of Rihmasto's own automations, while the daily checks, the CI
workflows in the projects' repositories and their git hooks ran without showing up, and nothing said which machine
ran what, why it exists or what a run changed. ``items`` reads them all, by rule and reading only:

- **automation**: kernel/automations.py, run by the automations scheduler on this computer (the cockpit's thread, or
  `rihmasto automations tick`); it reads the project's origin (GitHub, a machine over ssh, a local folder);
- **check**: a Health check with a schedule, run by the checks ticker on this computer; its state is Health's own
  (kernel/health_causes.py ``check_row``): Health owns the checks, their causes and their fixes;
- **ci**: a GitHub Actions workflow in the project's folders (or Rihmasto's mirror of it), read line by line
  (kernel/origin_files.py ``workflow``): its triggers and where its jobs run: GitHub's cloud runners, or a
  self-hosted runner resolved to a machine by its label (kernel/machines.py labels and aliases). Its state is
  what Health's CI check last read; a workflow whose runner is an expression says "not read", never a guess;
- **hook**: a git hook in a folder of the project on this computer (``.git/hooks``, not the samples); nothing
  records its runs, so it is said as present, never as passing.

Each item has ``place`` (the band it runs in), ``trigger`` (one of ``TRIGGERS``: new commits, a schedule, an event,
a push or pull request, by hand), its last result as ``health`` (ok, failing, not_measured, look, paused, waiting,
unknown) and, for an automation, ``origin``: who set it up, from which suggestion or watch, and its versions.
``bands`` groups the items by place, with the places sources are only read from (a machine over ssh where nothing
runs) and what cannot be seen, each with its fix. Nothing here writes or calls the network.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any

from kernel import automations as au
from kernel.automation_origin import origin, origin_said, orphan_said, versions

TRIGGERS = {"commits": "New changes", "schedule": "On a schedule", "event": "When something happens",
            "push_pr": "Pushed or proposed", "by_hand": "By hand"}
KINDS = {"automation": "automation", "check": "scheduled check", "ci": "CI workflow", "hook": "git hook"}
HOOKS = ("pre-commit", "commit-msg", "post-commit", "pre-push", "post-checkout", "post-merge", "pre-rebase",
         "prepare-commit-msg", "post-rewrite", "pre-merge-commit")
# GitHub's event names in plain words (the events stay on the item for a developer)
EVENT_WORDS = {"push": "a push", "pull_request": "a pull request", "pull_request_target": "a pull request",
               "schedule": "a schedule", "workflow_dispatch": "by hand", "workflow_call": "called by another workflow",
               "release": "a release", "branch_protection_rule": "a change to branch protection",
               "merge_group": "the merge queue", "workflow_run": "another workflow's run"}
CACHE_S = 20
_cache: dict[tuple[str, ...], tuple[float, Any]] = {}


def clear_cache() -> None:
    _cache.clear()


def _kept(key: tuple[str, ...], make: Any) -> Any:
    now = time.monotonic()
    hit = _cache.get(key)
    if hit is None or now - hit[0] > CACHE_S:
        hit = (now, make())
        _cache[key] = hit
    return hit[1]


def _stamp_of(path: Path) -> str:
    try:
        return str(path.stat().st_mtime_ns)
    except OSError:
        return "-"


def _machines_stamp(factory: Any) -> str:
    """When the machines list last changed: a runner label confirmed on a machine moves its band at once."""
    from kernel import machines
    from kernel.learn import factory_project

    own = factory_project(factory, create=False)
    return _stamp_of(own.path(machines.FILE)) if own is not None else "-"


# -- health of one thing -------------------------------------------------------------------------------------------

def automation_health(a: dict[str, Any], last: dict[str, Any] | None) -> str:
    """ok, failing, not_measured, paused or waiting, from the automation's state and its last run's outcome and
    verdict: a run that said done while its tests never ran is not measured, never ok."""
    from kernel.run_events import outcome_of

    if a.get("state") == "paused":
        return "paused"
    if not last:
        return "waiting"
    out = outcome_of("automation_ran", last)
    return {"failed": "failing", "refused": "failing", "not_measured": "not_measured"}.get(str(out), "ok")


def _check_health(state: str) -> str:
    return {"ok": "ok", "failing": "failing", "look": "look", "gap": "not_measured"}.get(state, "not_measured")


# -- the four kinds ---------------------------------------------------------------------------------------------

_SOURCE = re.compile(r" ?\(kernel/[\w/]+\.py\)")


def clean(text: Any) -> str:
    """A kernel-written line as people read it: without the source file it names for developers."""
    return _SOURCE.sub("", str(text or ""))


def _trigger_of(t: dict[str, Any]) -> dict[str, Any]:
    from kernel import automations_text as words

    kind = {"repo": "commits", "schedule": "schedule"}.get(t["kind"], "event")
    return {"kind": kind, "words": words.when(t)}


def _automation_row(factory: Any, a: dict[str, Any], reach: list[str], shown: list[str],
                    reads: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """One automation as an item. One whose scope reaches no live project needs a look, never "waiting"."""
    from kernel import automations_cli as cli
    from kernel import automations_text as words

    v = cli.view(a, factory)
    last = v.get("last")
    lost = None if reach else orphan_said(factory, a)
    health = "look" if lost and a.get("state") != "paused" else automation_health(a, last)
    o = origin(factory, a)
    return {"id": a["id"], "kind": "automation", "name": a["name"], "projects": shown,
            "trigger": _trigger_of(a["trigger"]), "action": clean(words.action(a["action"])),
            "summary": clean(v["summary"]), "place": "this", "runner": "the automations scheduler",
            "reads": [r for pid in shown for r in reads.get(pid, [])][:6],
            "state": a["state"], "paused_why": a.get("paused_why"), "last": last, "health": health,
            "orphan": lost, "next_at": None if lost else v.get("next_at"), "owner": a.get("owner"),
            "origin": o, "origin_said": origin_said(factory, o), "dry_run": a["limits"].get("dry_run"),
            "href": "#/automations?item=" + a["id"]}


def _automation_rows(factory: Any, projects: list[Any], reads: dict[str, list[dict[str, Any]]], *,
                     one: bool = False) -> list[dict]:
    out = []
    pids = {p.pid for p in projects}
    for a in au.automations(factory):
        reach = [p.pid for p in au.projects_in(factory, a["scope"])]
        mine = [p for p in reach if p in pids]
        if not mine and one:      # a project's own map: only what reaches it (a home of one project shows all)
            continue
        out.append(_automation_row(factory, a, reach, mine or reach, reads))
    return out


def _check_rows(project: Any) -> list[dict[str, Any]]:
    from kernel import health_causes as hc
    from kernel.checks import catalogue
    from kernel.checks import store as cstore

    out = []
    for key, entry in sorted(cstore.enabled(project).items()):
        row = hc.check_row(project, key, entry)
        known = catalogue().get(row["kind"])
        last = row.get("last") or None
        every, paused = entry.get("every"), entry.get("paused") or None    # paused: kept, its schedule stopped
        out.append({"id": f"{project.pid}:{key}", "kind": "check", "name": known.label if known else key,
                    "check": key, "projects": [project.pid],
                    "trigger": {"kind": "schedule" if every else "by_hand",
                                "words": f"every {every}" if every else "when a person runs it"},
                    "action": f"run the {key} check", "place": "this", "runner": "the checks ticker",
                    "reads": [], "state": "paused" if paused else "active", "paused": paused,
                    "paused_why": _paused_why(paused), "last": {"at": last.get("at"), "verdict": last.get("verdict"),
                                                                "summary": str(last.get("summary") or "")[:300]}
                    if last else None, "health": "paused" if paused else _check_health(row["state"]),
                    "cause": row.get("cause"), "next_at": None if paused else _next_check(last, every),
                    "owner": entry.get("by"), "href": f"#/p/{project.pid}/checks"})
    return out


def _paused_why(paused: dict[str, Any] | None) -> str | None:
    """Who paused a check, when and why, in words."""
    if not paused:
        return None
    why = f": {paused['why']}" if paused.get("why") else ""
    return f"paused by {paused.get('person')} ({paused.get('persona')}) on {str(paused.get('at') or '')[:10]}{why}"


def _next_check(last: dict[str, Any] | None, every: str | None) -> str | None:
    import datetime as dt

    from kernel.checks import store as cstore

    minutes = cstore.minutes(every) if every else None
    if not minutes:
        return None
    if not last or not last.get("at"):
        return "due now"
    at = dt.datetime.fromisoformat(str(last["at"]).replace("Z", "+00:00")) + dt.timedelta(minutes=minutes)
    return at.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _ci_trigger(triggers: list[str]) -> dict[str, Any]:
    t = set(triggers)
    kind = ("push_pr" if t & {"push", "pull_request", "pull_request_target"} else "schedule" if "schedule" in t
            else "by_hand" if t and t <= {"workflow_dispatch", "workflow_call"} else "event" if t else "unknown")
    said = [EVENT_WORDS.get(x, x.replace("_", " ")) for x in triggers]
    return {"kind": kind, "words": ", ".join(said) if said else "what starts it was not read", "events": triggers}


def _workflows(project: Any, found: list[dict[str, Any]], mir: dict[str, Any] | None) -> list[tuple[str, dict]]:
    """Each GitHub workflow in the project's folders here, or in its mirror when the main folder is not here."""
    from kernel import machines, origin_files
    from kernel.material_git import git

    rows = machines.listed(project.factory)
    texts: list[tuple[str, str, str]] = []
    for f in found:
        texts += _folder_workflows(f)
    if not any(f["here"] and f["role"] in ("main", "working_copy") for f in found) and mir and mir.get("rev"):
        listing = git(Path(mir["path"]), "ls-tree", "--name-only", f"{mir['rev']}:.github/workflows", timeout=5) or ""
        for name in [n for n in listing.splitlines() if n.endswith((".yml", ".yaml"))][:30]:
            body = git(Path(mir["path"]), "show", f"{mir['rev']}:.github/workflows/{name}", timeout=5) or ""
            texts.append(("main (mirror)", name, body))
    return [(label, origin_files.workflow(body, f".github/workflows/{name}", project.factory, rows))
            for label, name, body in texts]


def _folder_workflows(f: dict[str, Any]) -> list[tuple[str, str, str]]:
    """A folder's workflow files here: (its label, the file's name, its text)."""
    from kernel import origin_files

    wf = Path(f["path"]) / ".github" / "workflows"
    if not (f["here"] and wf.is_dir()):
        return []
    out = []
    for name in sorted(os.listdir(wf))[:30]:
        if name.endswith((".yml", ".yaml")):
            try:
                out.append((f["label"], name, (wf / name).read_text(encoding="utf-8",
                                                                    errors="replace")[:origin_files.MAX_TEXT]))
            except OSError:
                continue
    return out


def _runner_place(r: dict[str, Any], here: str | None) -> tuple[str, str]:
    """Where a job runs: (place key, words)."""
    if r["hosted"] == "github":
        return "github", f"GitHub's cloud runner ({', '.join(r['labels'])})"
    if r["hosted"] == "self-hosted":
        named = [x for x in r["labels"] if x not in ("self-hosted", "linux", "windows", "macos", "x64", "arm64")]
        if r.get("machine"):
            key = "this" if r["machine"] == here else f"m:{r['machine']}"
            return key, f"the self-hosted runner on {r['machine']}"
        return f"runner:{named[0] if named else 'self-hosted'}", f"a self-hosted runner ({', '.join(r['labels'])})"
    if r["hosted"] == "expression":
        return "unknown", f"a runner named by an expression ({', '.join(r['labels'])[:80]}), so not read"
    return "github", f"a runner named {', '.join(r['labels'])} (GitHub or a larger runner)"


def _ci_rows(project: Any, ctx: dict[str, Any], ci_state: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Each workflow with its own runs' result (kernel/ci_workflow_runs.py), never another workflow's."""
    from kernel import ci_workflow_runs as wruns

    out = []
    runs = wruns.kept_runs(project, ci_state["check"]) if ci_state else None
    for label, w in _workflows(project, ctx["folders"], ctx["mirror"]):
        main = label in ("main", "main (mirror)")      # a part's own workflow is named by its folder too
        runners = w.get("runners") or []
        places = [_runner_place(r, ctx["here"]) for r in runners] or [("github", "GitHub's cloud runner")]
        mine = wruns.own(ci_state, runs, w, main)
        out.append({"id": f"{project.pid}:ci:{w['file']}" if main else f"{project.pid}:ci:{label}:{w['file']}",
                    "kind": "ci", "name": w["name"] if main else f"{w['name']} ({label})", "projects": [project.pid],
                    "file": w["file"], "folder": label, "trigger": _ci_trigger(list(w.get("triggers") or [])),
                    "action": f"jobs {', '.join(w.get('jobs') or [])[:120]}" if w.get("jobs") else "its jobs",
                    "place": places[0][0], "runner": places[0][1], "places": sorted({p for p, _ in places}),
                    "reads": ctx["reads"], "state": "active", "last": mine["last"], "health": mine["health"],
                    "deploys": w.get("environments") or [], "why_unknown": mine["why_unknown"],
                    "href": f"#/p/{project.pid}/checks"})
    return out


def _hook_rows(project: Any, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for f in found:
        hooks = Path(f["path"]) / ".git" / "hooks"
        if not (f["here"] and hooks.is_dir()):
            continue
        for name in sorted(os.listdir(hooks)):
            if name in HOOKS:
                out.append({"id": f"{project.pid}:hook:{f['label']}:{name}", "kind": "hook", "name": name,
                            "projects": [project.pid], "folder": f["path"],
                            "trigger": {"kind": "commits", "words": f"git {name.replace('-', ' ')} in {f['label']}"},
                            "action": f"the script {f['label']}/.git/hooks/{name}", "place": "this",
                            "runner": "git, on the machine where the commit is made", "reads": [], "state": "active",
                            "last": None, "health": "unknown", "href": None})
    return out


def _reads_of(org: dict[str, Any]) -> list[dict[str, Any]]:
    """Where a project's code is read from; ``copy`` when only a local copy of that place was read, never fetched
    from it (kernel/adopt_origin.py), so no band says it is read from there when it is not."""
    kind, url = org.get("kind"), org.get("url")
    copy = (org.get("read") or {}).get("state") not in (None, "fetched")
    if kind == "local":
        return [{"place": "this", "ref": url, "words": f"the folder {url}"}]
    if kind == "github":
        place, ref, words = "github", org.get("slug"), f"GitHub {org.get('slug')}"
    elif kind == "machine":
        place, ref, words = f"m:{org.get('machine') or org.get('host')}", url, str(url) + ("" if copy else " over ssh")
    elif kind in ("gitlab", "bitbucket", "azure_devops", "remote"):
        place, ref, words = "cloud", url, str(url)
    else:
        return []
    return [{"place": place, "ref": ref, "copy": copy, "words": f"a local copy of {words}" if copy else words}]


def _context(project: Any) -> dict[str, Any]:
    from kernel import adopt_origin, machines, project_origin

    rows = machines.listed(project.factory)
    found, mir = project_origin.folders(project), project_origin.mirror(project)
    org = project_origin.origin(project, rows=rows, found=found, mir=mir)
    org = org | {"read": adopt_origin.said(project)}       # fetched from it over ssh, or only a local copy of it
    return {"folders": found, "mirror": mir, "origin": org, "reads": _reads_of(org),
            "here": project_origin.this_machine(rows)["machine"]}


def project_items(project: Any) -> dict[str, Any]:
    """One project's checks, CI workflows and git hooks, and where its code comes from (kept for a few seconds)."""
    key = ("p", str(project.factory.home), project.pid, _stamp_of(project.path("checks", "results.json")),
           _stamp_of(project.path("checks.json")), _machines_stamp(project.factory))

    def make() -> dict[str, Any]:
        try:
            ctx = _context(project)
        except (OSError, ValueError, KeyError) as exc:
            ctx = {"folders": [], "mirror": None, "origin": {"kind": "none", "source": f"not read ({exc})"},
                   "reads": [], "here": None}
        checks = _check_rows(project)
        ci_state = next((c for c in checks if c["check"].split(":")[0] == "ci"), None)
        return {"origin": ctx["origin"], "reads": ctx["reads"], "checks": checks,
                "ci": _ci_rows(project, ctx, ci_state), "hooks": _hook_rows(project, ctx["folders"]),
                "folders": [{"path": f["path"], "label": f["label"], "here": f["here"]} for f in ctx["folders"]]}
    out: dict[str, Any] = _kept(key, make)
    return out


def items(factory: Any, project: Any = None) -> dict[str, Any]:
    """Every thing that runs by itself (on one project, when given), with each project's origin."""
    projects = [project] if project is not None else [p for p in factory.projects() if not p.pid.startswith("_")]
    rows: list[dict[str, Any]] = []
    reads: dict[str, list[dict[str, Any]]] = {}
    origins: dict[str, Any] = {}
    for p in projects:
        got = project_items(p)
        reads[p.pid], origins[p.pid] = got["reads"], got["origin"]
        rows += got["checks"] + got["ci"] + got["hooks"]
    rows = _automation_rows(factory, projects, reads, one=project is not None) + rows
    return {"items": rows, "origins": origins, "projects": [p.pid for p in projects]}


# -- places --------------------------------------------------------------------------------------------------------

def _this(factory: Any) -> dict[str, Any]:
    from kernel import machines, project_origin

    me = project_origin.this_machine(machines.listed(factory))
    return {"key": "this", "label": f"This PC ({me['machine'] or me['host']})", "kind": "this_pc", "host": me["host"],
            "machine": me["machine"]}


def bands(factory: Any, got: dict[str, Any], *, scheduler: dict[str, Any] | None = None,
          ticker: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """The places things run in, each with its items by trigger, what is read from it, and its honest note."""
    from kernel import machines

    rows, listed = got["items"], machines.listed(factory)
    out: dict[str, dict[str, Any]] = {"this": {**_this(factory), "items": [], "reads": [], "note": "",
                                               "scheduler": scheduler, "ticker": ticker}}
    for m in listed:
        if m["name"] != out["this"]["machine"]:
            out.setdefault(f"m:{m['name']}", {"key": f"m:{m['name']}", "label": m["name"], "kind": "machine",
                                              "items": [], "reads": [], "note": ""})
    for it in rows:
        for place in it.get("places") or [it["place"]]:
            out.setdefault(place, _band_for(place))["items"].append(it["id"])
    for pid, org in got["origins"].items():
        for r in _reads_of(org):
            if r["place"] != "this":
                band = out.setdefault(r["place"], _band_for(r["place"]))
                band["reads"].append(pid)
                band.setdefault("copies", []).extend([pid] if r.get("copy") else [])
    for b in out.values():
        b["note"] = b.get("note") or _note(b)
        b["tally"] = _tally([it for it in rows if it["id"] in set(b["items"])])
    _runner_choices(out, listed)
    order = {"this_pc": 0, "machine": 1, "github": 2, "runner": 3, "cloud": 4, "unknown": 5}
    return sorted(out.values(), key=lambda b: (order.get(b["kind"], 9), b["label"]))


def _runner_choices(out: dict[str, dict[str, Any]], listed: list[dict[str, Any]]) -> None:
    """Each runner band with where its label may run, to confirm on the map: the listed machines and this computer."""
    for b in out.values():
        if b["kind"] == "runner":
            b["machines"] = [{"name": m["name"], "labels": m.get("labels") or []} for m in listed]
            b["this"] = {"host": out["this"]["host"], "machine": out["this"]["machine"]}


def _band_for(place: str) -> dict[str, Any]:
    if place == "github":
        return {"key": place, "label": "GitHub Actions (cloud runners)", "kind": "github", "items": [], "reads": []}
    if place.startswith("runner:"):
        label = place.split(":", 1)[1]
        return {"key": place, "label": f"Self-hosted runner {label}", "kind": "runner", "items": [], "reads": [],
                "unresolved": label}
    if place.startswith("m:"):
        return {"key": place, "label": place[2:], "kind": "machine", "items": [], "reads": []}
    if place == "cloud":
        return {"key": place, "label": "Other hosted repositories", "kind": "cloud", "items": [], "reads": []}
    return {"key": place, "label": "Where it runs was not read", "kind": "unknown", "items": [], "reads": []}


def _read_from(b: dict[str, Any], reads: int, where: str, how: str = "") -> str:
    """How projects are read from a place: from it, or only through a local copy of it that was not fetched."""
    copies = len(set(b.get("copies") or []))
    if not copies:
        return f"{reads} project(s) are read from {where}{how}"
    return (f"{reads} project(s) come from {where}, {copies} of them read only from a local copy that was not "
            f"fetched from {where}: sync them to read it")


def _note(b: dict[str, Any]) -> str:
    n, reads = len(b["items"]), len(set(b["reads"]))
    if b["kind"] == "runner":
        return (f"No machine in your list has the runner label {b['unresolved']}: add it to the machine it runs on "
                "(Settings, Machines), so this band says which computer it is.")
    if b["kind"] == "machine" and not n:
        return f"Nothing runs on {b['label']}; " + (f"{_read_from(b, reads, 'it', ' over ssh')}." if reads else
                                                    "nothing is read from it either.")
    if b["kind"] == "unknown":
        return ("A workflow names its runner by an expression (a matrix or a variable), so where it runs was not "
                "read: open the workflow to see its runners, or ask Rihma.")
    return f"{n} thing(s) run here" + (f"; {_read_from(b, reads, 'here')}" if reads else "") + "."


def _tally(rows: list[dict[str, Any]]) -> dict[str, int]:
    out: dict[str, int] = {}
    for it in rows:
        out[it["health"]] = out.get(it["health"], 0) + 1
    return out


def kpis(got: dict[str, Any]) -> dict[str, Any]:
    """The numbers at the top: how many of each kind, and how many failing, not measured, waiting or paused."""
    from kernel.alignment_suggest import plural

    rows = got["items"]
    kinds = {k: sum(1 for it in rows if it["kind"] == k) for k in KINDS}
    scheduled = sum(1 for it in rows if it["kind"] == "check" and it["trigger"]["kind"] == "schedule")
    health = _tally(rows)
    said = (f"{plural(kinds['automation'], 'automation')}, {plural(scheduled, 'check')} on a schedule, "
            f"{plural(kinds['ci'], 'CI workflow')} and {plural(kinds['hook'], 'git hook')} run by themselves; failing "
            f"now {health.get('failing', 0)}, not measured {health.get('not_measured', 0)}, waiting for a first run "
            f"{health.get('waiting', 0)}, paused {health.get('paused', 0)}"
            + (f", needing a look {health['look']}" if health.get("look") else "") + ".")
    return {"kinds": kinds, "scheduled": scheduled, "health": health, "said": said}


def view(factory: Any, project: Any = None, *, scheduler: dict[str, Any] | None = None,
         ticker: dict[str, Any] | None = None) -> dict[str, Any]:
    """The map as the cockpit draws it: the items, the bands, the numbers and the trigger columns."""
    got = items(factory, project)
    placed = bands(factory, got, scheduler=scheduler, ticker=ticker)
    return {"project": project.pid if project is not None else None, "items": got["items"],
            "bands": placed, "kpis": kpis(got),
            "links": __import__("kernel.automation_links", fromlist=["links"]).links(factory, got, placed),
            "triggers": [{"key": k, "label": v} for k, v in TRIGGERS.items()],
            "kinds": [{"key": k, "label": v} for k, v in KINDS.items()]}


__all__ = ["KINDS", "TRIGGERS", "automation_health", "bands", "clear_cache", "items", "kpis", "origin", "origin_said",
           "project_items", "versions", "view"]
