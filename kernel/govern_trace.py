"""The delivery trace (FR-GOV1): a change followed from the report to where it runs, each hop with its record.

The owner (2026-11-30): "the feedback loop traced seamlessly across dev and deployment (report -> fix commit -> CI
-> deploy -> running)". For one project this module follows the latest change, or the one asked for (a report
``FB-<n>`` or a commit), across six hops, each read from the records that already hold it:

1. **report**: the feedback that asked for it (kernel/feedback_loop.py: Rihmasto's own feedback for its own
   records, a project's for that project), or none: a commit needs no report;
2. **commit**: the fix's commit, or the head of the project's default branch (Rihmasto's copy, ``repo.git``; for
   Rihmasto's own records the code this cockpit runs), with its subject and date, read-only;
3. **ci**: the CI run Health read on that commit (kernel/checks/ci.py keeps the commit each run was on), else the
   latest one read and how far behind it is, else why CI is not read and Health's fix;
4. **release**: a Rihmasto release whose revision is that commit, else a tag of the repository that contains it;
5. **target**: where it deploys: the deploy files its folders declare (kernel/project_origin.py) and the
   environments its delivery plan names (kernel/destinations.py); for Rihmasto's own records, this cockpit;
6. **running**: whether it runs there: the last probe or delivery of each environment, or for Rihmasto's own
   records whether the commit is in the code this cockpit runs (kernel/feedback_loop.py ``live_here``: the commit
   it started on; a commit made since is on disk, not running until a restart).

Each hop has a scorecard state, a sentence, the record it rests on (``ref``, ``record``) and the ledger steps that
name it when read in depth; a hop that cannot be known says so, and where Rihma can find it out the hop names the
fix (Health's CI read, a destination check). ``items`` gives the hops as the governance area's items. Reading only.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.govern import item, link

HOPS = (("report", "Report"), ("commit", "Fix commit"), ("ci", "CI run"), ("release", "Release"),
        ("target", "Deploy target"), ("running", "Running"))
MAX_STEPS = 12
# What may be followed: a report (FB-<n>) or a commit by its hash. Anything else never reaches git, so a ref such as
# "--output=<file>" cannot become one of git's options (it would write a file).
REPORT = re.compile(r"FB-\d{1,6}\Z", re.I)
SHA = re.compile(r"[0-9a-f]{4,40}\Z", re.I)


def _git(repo: str | None, *args: str) -> str | None:
    from kernel.project_origin import _git as read

    return read(repo, *args) if repo else None


def _repo(project: Any) -> tuple[str | None, str | None]:
    """The repository to read and its default branch's head: Rihmasto's own code for its own records, else the
    project's mirror."""
    from kernel.project_origin import mirror
    from kernel.store import REPO_ROOT

    if project.pid.startswith("_"):
        return str(REPO_ROOT), _git(str(REPO_ROOT), "rev-parse", "HEAD")
    mir = mirror(project) or {}
    return mir.get("path"), mir.get("rev")


def _reports(project: Any) -> list[dict[str, Any]]:
    """The feedback that names this project (Rihmasto's own records: the feedback on Rihmasto), newest first, as
    kept (kernel/feedback_loop.py); whether a fix runs here is the running hop's to say, for the one followed."""
    from kernel.feedback import _path
    from kernel.store import read_json

    try:
        rows = (read_json(_path(project.factory), None) or {}).get("items") or []
    except (OSError, ValueError):
        return []
    mine = project.pid.startswith("_")
    rows = [dict(r, state=r.get("state") or "received") for r in rows if isinstance(r, dict)
            and r.get("kind", "report") == "report" and str(r.get("id", "")).startswith("FB-")
            and (r.get("project") in (None, "") if mine else r.get("project") == project.pid)]
    return sorted(rows, key=lambda r: str(r.get("at")), reverse=True)


def _checked(ref: str | None) -> str | None:
    """The ref to follow, or KeyError when it is neither a report nor a commit hash: checked before git is asked."""
    if ref and not (REPORT.match(str(ref)) or SHA.match(str(ref))):
        raise KeyError(f"{str(ref)[:40]!r} is neither a report (FB-<n>) nor a commit hash: follow one of those")
    return ref


def _start(reports: list[dict[str, Any]], ref: str | None,
           head: str | None) -> tuple[dict[str, Any] | None, str | None, str]:
    """The report (if any) and the commit to follow, and how the start was chosen (``ref`` checked by ``_checked``)."""
    if ref and str(ref).upper().startswith("FB-"):
        rep = next((r for r in reports if r.get("id") == str(ref).upper()), None)
        if rep is None:
            raise KeyError(f"no feedback {ref} names this project")
        return rep, (rep.get("fix") or {}).get("commit"), f"the report {rep['id']}"
    if ref:
        return None, str(ref), f"the commit {str(ref)[:8]}"
    fixed = [r for r in reports if (r.get("fix") or {}).get("commit")]
    if fixed:
        rep = max(fixed, key=lambda r: str((r.get("fix") or {}).get("at") or r.get("at")))
        return rep, rep["fix"]["commit"], f"the latest fixed report, {rep['id']}"
    return None, head, "the head of its default branch"


def _hop(key: str, state: str, said: str, *, ref: str | None = None, record: Any = None, href: str | None = None,
         fix: str | None = None, ask: str | None = None, source: str | None = None, at: str | None = None,
         args: dict[str, Any] | None = None) -> dict[str, Any]:
    label = dict(HOPS)[key]
    return {"key": key, "label": label, "state": state, "said": said, "ref": ref, "record": record, "href": href,
            "fix": fix, "ask": ask, "source": source, "at": at, "fix_args": dict(args or {}), "steps": []}


def _report_hop(reports: list[dict[str, Any]], rep: dict[str, Any] | None, how: str) -> dict[str, Any]:
    if rep is None:
        open_ = [r for r in reports if r.get("state") in ("received", "being fixed")]
        said = ("No report names this change: it is followed from " + how + "."
                + (f" {len(open_)} report(s) on it wait for a fix." if open_ else ""))
        return _hop("report", "na", said, href="#/feedback", ask="what happened to my feedback?")
    fix = rep.get("fix") or {}
    state = "ok" if fix.get("commit") else "look" if rep.get("state") == "being fixed" else "not_measured"
    said = f"{rep['id']} \"{str(rep.get('words') or '')[:90]}\": {rep.get('state')}"
    return _hop("report", state, said, ref=rep["id"], record={k: rep.get(k) for k in ("id", "state", "words", "at",
                                                                                      "person", "fix", "history")},
                href="#/feedback", source="heal/feedback.json", at=rep.get("at"))


def _commit_hop(project: Any, repo: str | None, sha: str | None) -> tuple[dict[str, Any], str | None]:
    if not sha:
        if not repo:     # no code at all: nothing to follow until its repository is attached
            return _hop("commit", "na", "No code to follow: Rihmasto holds no repository of it yet. Attach or adopt "
                        "its repository (Data and context) to follow its changes.", href=link(project.pid, "context"),
                        ask=f"how do I attach {project.meta.get('title') or project.pid}'s repository?"), None
        return _hop("commit", "not_measured", "No commit to follow: Rihmasto's copy of its code has no default "
                    "branch yet: sync it.", href=link(project.pid, "context"),
                    ask=f"sync {project.meta.get('title') or project.pid}'s code"), None
    if not SHA.match(str(sha)):      # a recorded fix names its commit by hash; anything else is not passed to git
        return _hop("commit", "look", f"The recorded fix names {str(sha)[:20]!r}, which is not a commit hash.",
                    href=link(project.pid, "context")), None
    out = _git(repo, "log", "-1", "--format=%H%x1f%s%x1f%cI", sha)
    if not out:
        where = "the code this cockpit runs" if project.pid.startswith("_") else "Rihmasto's copy of its code"
        return _hop("commit", "look", f"{sha[:8]} is not in {where} yet: sync it to follow it further.",
                    ref=sha[:12], href=link(project.pid, "context"), fix=None if project.pid.startswith("_") else
                    "data.repository", ask=f"sync {project.meta.get('title') or project.pid}'s code"), sha
    full, subject, at = (out.split("\x1f") + ["", "", ""])[:3]
    own = project.pid.startswith("_")       # where it was read, in words: never this machine's own folders
    return _hop("commit", "ok", f"{full[:8]} \"{subject[:90]}\"", ref=full[:12], at=at,
                record={"commit": full, "subject": subject, "at": at},
                source="Rihmasto's own repository" if own else "repo.git",
                href="#/feedback" if own else link(project.pid, "context")), full


def _ci_rows(project: Any) -> list[dict[str, Any]]:
    from kernel.checks import store as cstore

    keys = [k for k, e in cstore.enabled(project).items() if (e.get("kind") or k.split(":")[0]) == "ci"]
    rows: list[dict[str, Any]] = []
    for k in keys:
        rows += [dict(r, key=k) for r in cstore.results(project, k, 50)]
    return sorted(rows, key=lambda r: str(r.get("at")))


def _ci_unread(project: Any, repo: str | None, sha: str | None, here: str) -> dict[str, Any] | None:
    """The CI hop where no run is read here: Rihmasto's own (its CI is on GitHub), or no code to run CI on."""
    if project.pid.startswith("_"):
        return _hop("ci", "not_measured", "Rihmasto's own CI runs on GitHub and is not read into this home: its "
                    "runs are on the repository's Actions page.", href="#/feedback",
                    ask="is my fix running here?")
    if not sha and not repo:    # no code here: there is no commit a CI run could be on (the commit hop says how)
        return _hop("ci", "na", "No commit to look for a CI run on: Rihmasto holds no code of it yet.", href=here)
    return None


def _behind(repo: str | None, last: dict[str, Any], sha: str | None) -> str:
    """How far the commit followed is ahead of the one CI last ran on, in words ("" when it cannot be told)."""
    behind = _git(repo, "rev-list", "--count", f"{last['commit']}..{sha}") if sha else None
    return f", {behind} commit(s) before this one" if behind and behind != "0" else ""


def _ci_hop(project: Any, repo: str | None, sha: str | None) -> dict[str, Any]:
    here = link(project.pid, "checks", explain="ci")
    unread = _ci_unread(project, repo, sha, here)
    if unread is not None:
        return unread
    rows = _ci_rows(project)
    if not rows:
        return _hop("ci", "gap", "CI is not read for this project: Health has no CI check on.", href=here,
                    fix="health.enable.ci", ask=f"enable the ci check on {project.meta.get('title') or project.pid}")
    on = [r for r in rows if sha and str(r.get("commit") or "")[:7] and sha.startswith(str(r["commit"])[:12])]
    if on:
        r = on[-1]
        state = {"passed": "ok", "failed": "failing"}.get(str(r.get("verdict")), "not_measured")
        return _hop("ci", state, f"{r.get('summary')}", ref=str(r.get("commit"))[:12], record=r, href=here,
                    at=r.get("at"), source="checks/results.json")
    last = rows[-1]
    if last.get("commit"):
        return _hop("ci", "look", f"CI's latest run read is on {str(last['commit'])[:8]}{_behind(repo, last, sha)}"
                    f": {last.get('summary')}", record=last, href=here, at=last.get("at"),
                    source="checks/results.json",
                    ask=f"run the ci check on {project.meta.get('title') or project.pid} now")
    return _hop("ci", "not_measured", f"{last.get('summary')}", record=last, href=here, at=last.get("at"),
                source="checks/results.json", fix="health.ci.read",
                ask=f"why is {project.meta.get('title') or project.pid}'s CI not measured?")


def _same(sha: str | None, rev: str) -> bool:
    return bool(sha and rev) and (str(sha).startswith(rev[:12]) or rev.startswith(str(sha)[:12]))


def _release_hop(project: Any, repo: str | None, sha: str | None) -> dict[str, Any]:
    from kernel.deliver import releases

    here, name = link(project.pid, "releases"), project.meta.get("title") or project.pid
    rels = releases(project)
    rel = next((r for r in reversed(rels) if _same(sha, str(r.get("revision") or ""))), None)
    if rel is not None:
        return _hop("release", "ok", f"release {rel.get('release')} ({rel.get('state') or 'recorded'})",
                    ref=f"release {rel.get('release')}", record={k: rel.get(k) for k in ("release", "state",
                                                                                         "revision", "env")},
                    href=here, source=f"releases/{rel.get('release')}.json", at=rel.get("created"))
    tags = (_git(repo, "tag", "--contains", sha, "--sort=creatordate") or "").split() if sha else []
    if tags:
        later = f" (and {len(tags) - 1} later)" if len(tags) > 1 else ""
        return _hop("release", "ok", f"in tag {tags[0]}{later}", ref=tags[0], href=here, source=repo,
                    record={"tags": tags[:10]})
    if rels or (_git(repo, "tag", "--list") or "").strip():
        return _hop("release", "look", "Not released yet: no release record or tag carries this commit, though the "
                    "project releases that way.", href=here, ask=f"how is {name} released?")
    return _hop("release", "na", "It is not released by tags or Rihmasto releases: what runs is followed from its "
                "branch and where it deploys.", href=here, ask=f"how is {name} released?")


def _target_hop(project: Any, origin: dict[str, Any] | None) -> dict[str, Any]:
    from kernel import destinations

    if project.pid.startswith("_"):
        from kernel.run_events import this_machine

        return _hop("target", "ok", f"This cockpit on {this_machine()}: Rihmasto runs from the code it was started "
                    "from.", href="#/feedback")
    here = link(project.pid, "destinations")
    if followed := __import__("kernel.deploy_view", fromlist=["target_hop"]).target_hop(project):   # FR-DPL2
        return _hop("target", "ok", followed[0], href=here, record=followed[1], source="followed deployments")
    files = sorted({f"{d['label']} ({d.get('folder')})" for d in (origin or {}).get("deploy") or []})
    planned: list[Any] = [d.get("environment") for d in destinations.deployed(project) if d.get("environment")]
    if files:
        return _hop("target", "ok", "Declared in its files: " + "; ".join(files[:4])
                    + (f"; the plan names {', '.join(planned)}" if planned else ""), href=here,
                    record={"deploy": (origin or {}).get("deploy", [])[:8], "planned": planned},
                    source="its deploy files")
    if planned:
        return _hop("target", "look", f"The plan names {', '.join(planned)}, but no deploy file was found in its "
                    "folders: where it really runs is not known.", href=here, record={"planned": planned},
                    ask=f"where does {project.meta.get('title') or project.pid} run?")
    return _hop("target", "gap", "No deploy target is known: no deploy file in its folders and none in its plan.",
                href=here, ask=f"where does {project.meta.get('title') or project.pid} run?")


RUNNING_HERE = {True: ("ok", "Running in this cockpit: the commit is in the code it started on."),
                False: ("look", "Fixed, not running here yet: the commit is not in the code here."),
                "on disk": ("look", "On disk, not running yet: the commit came after this cockpit started; restart "
                                    "the cockpit to run it."),
                None: ("not_measured", "Whether it runs here cannot be told: the cockpit does not run from a git "
                                       "checkout.")}


def _running_here(sha: str | None) -> dict[str, Any]:
    """Rihmasto's own records: whether the commit is in the code this cockpit runs."""
    from kernel import feedback_loop

    state, said = RUNNING_HERE[feedback_loop.live_here(sha) if sha else None]
    return _hop("running", state, said, href="#/feedback", ref=sha[:12] if sha else None)


def _running_hop(project: Any, sha: str | None) -> dict[str, Any]:
    from kernel import destinations

    if project.pid.startswith("_"):
        return _running_here(sha)
    here, name = link(project.pid, "destinations"), project.meta.get("title") or project.pid
    if live := __import__("kernel.deploy_view", fromlist=["running_hop"]).running_hop(project, sha):   # FR-DPL2
        return _hop("running", live[0], live[1], href=here, record=live[2], source="followed deployments",
                    ask="what is not live yet?" if live[0] == "look" else None)
    rows = destinations.deployed(project)
    seen = {d.get("environment"): d.get("state") for d in rows}
    by: dict[str, list[Any]] = {state: [e for e, s in seen.items() if s == state]
                                for state in ("failing", "healthy", "delivered", "not measured")}
    if by["failing"]:
        return _hop("running", "failing", f"Failing on {', '.join(by['failing'])}.", href=here, record=seen,
                    fix="govern.running", ask=f"why is {name} failing?")
    if by["healthy"]:
        return _hop("running", "ok", "Healthy on " + ", ".join(by["healthy"]) + ".", href=here, record=seen)
    if by["delivered"] or by["not measured"]:
        return _hop("running", "look", "Delivered; its health is not measured yet.", href=here, record=seen,
                    fix="govern.running")
    where = "its environments" if rows else "it"
    return _hop("running", "not_measured", f"Nothing says it runs: no delivery or probe is recorded for {where}. A "
                "health check on its address (Health) or a delivery through Rihmasto would show it.", href=here,
                record=seen or None, ask=f"is {name} running?")


def _steps(project: Any, hops: list[dict[str, Any]]) -> None:
    """Each hop's ledger records: those of the project (and Rihmasto's own) that name its record."""
    from kernel.learn import factory_project
    from kernel.run_events import events, names

    stores = [project] + ([] if project.pid.startswith("_") else [p for p in [factory_project(project.factory,
                                                                                              create=False)] if p])
    evs = []
    for s in stores:
        try:
            evs += events(s)
        except (OSError, ValueError):
            continue
    for h in hops:
        if not h["ref"]:
            continue
        hit = [e for e in evs if names(e, {str(h["ref"])})]
        h["steps"] = [{"seq": e.get("seq"), "project": e.get("project"), "kind": e.get("kind"), "at": e.get("ended"),
                       "what": e.get("what") or str(e.get("kind") or "").replace("_", " ")} for e in hit][-MAX_STEPS:]


def _said(how: str, hops: list[dict[str, Any]], gap: dict[str, Any] | None) -> str:
    """The trace in one sentence: where it was followed from, the last hop known before the gap, and the gap."""
    if gap is None:
        return f"Followed from {how}: every hop is known, from the commit to where it runs."
    known = [h for h in hops[:hops.index(gap)] if h["state"] == "ok"]
    upto = f"known up to {known[-1]['label'].lower()}; " if known else ""
    return f"Followed from {how}: {upto}{gap['label'].lower()}: {gap['said']}"


def trace(factory: Any, project: Any, ref: str | None = None, *, deep: bool = False) -> dict[str, Any]:
    """The six hops for the latest change of the project (or the report or commit ``ref``), with the first hop
    that is not known said as the gap. ``deep`` also reads each hop's ledger steps."""
    from kernel import project_origin

    repo, head = _repo(project)
    reports = _reports(project)
    rep, sha, how = _start(reports, _checked(ref), head)
    commit, full = _commit_hop(project, repo, sha)
    origin = None if project.pid.startswith("_") else project_origin.resolve(project, sessions=False)
    hops = [_report_hop(reports, rep, how), commit, _ci_hop(project, repo, full or sha),
            _release_hop(project, repo, full or sha), _target_hop(project, origin), _running_hop(project, full or sha)]
    if deep:
        _steps(project, hops)
    gap = next((h for h in hops[1:] if h["state"] in ("gap", "not_measured", "failing", "look")), None)
    said = _said(how, hops, gap)
    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "start": how, "ref": ref,
            "commit": full or sha, "hops": hops, "gap": gap["key"] if gap else None, "said": said,
            "reports": [{"id": r["id"], "state": r.get("state"), "words": str(r.get("words") or "")[:90]}
                        for r in reports[:12]]}


def items(factory: Any, project: Any) -> list[dict[str, Any]]:
    """The hops from the commit on as the delivery area's items (the report is the trace's start, not a should)."""
    t = trace(factory, project)
    out = []
    for h in t["hops"][1:]:
        out.append(item(h["key"], h["label"], h["state"], h["said"][:160], _SHOULD[h["key"]], why=h["said"],
                        href=h["href"], ref=h["ref"] if h["key"] != "release" else None, source=h["source"],
                        fix=h["fix"], ask=h["ask"],
                        args=h["fix_args"]))
    return out


_SHOULD = {"commit": "the fix's commit in the code Rihmasto reads", "ci": "a CI run on that commit, passing",
           "release": "a release or a tag that carries it", "target": "a known place it deploys to",
           "running": "running and healthy where it deploys"}

__all__ = ["HOPS", "items", "trace"]
