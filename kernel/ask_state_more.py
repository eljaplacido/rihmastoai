"""The state answers of kernel/ask_state.py, each from the records a view reads, with its next step (FR-ASK1).

Each takes (factory, project, persona, question) and returns Ask Rihma's answer, or None to let the next answerer
try. Nothing is written.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.govern_reads import title as _title
from kernel.say_join import short, tidy


def _out(text: str, route: str, control: str | None = None, matches: list[str] | None = None,
         propose: list[Any] | None = None) -> dict[str, Any]:
    return {"answer": tidy(text), "navigate": {"route": route, "control": control}, "propose": propose or [],
            "dropped": [], "sources": [], "by": "rule", "matches": matches or ([control] if control else [])}


def _check_row(project: Any, key: str) -> dict[str, Any] | None:
    from kernel.checks import health as chealth

    return next((r for r in chealth.project_health(project)["checks"] if r["check"] == key), None)


def _row_said(r: dict[str, Any] | None, label: str) -> str:
    if r is None:
        return f"its {label} check is not enabled, so it is not measured"
    summary = str((r.get("last") or {}).get("summary") or "").strip()
    cause = (r.get("cause") or {}).get("title")
    return (f"its {r['label']} check is {r['state']}" + (f" ({summary[:200]})" if summary else "")
            + (f": {cause}" if cause else ""))


def tests(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """Tests and coverage: Health's Test suite check and the knowledge graph's requirements with no test."""
    from kernel import graph_score

    pid, row = project.pid, _check_row(project, "tests")
    try:
        traced = graph_score.cells(project)["traced"]
        cover = f" Coverage: {traced.why}." if traced.state in ("ok", "look") else f" Coverage: {traced.why}."
    except (OSError, ValueError, KeyError):
        cover = ""
    step = ("Next: turn on its Test suite check on Health (Take me there)." if row is None else
            "Next: open its Explain on Health and apply the fix it offers." if row["state"] != "passed" else
            "Next: the graph's issues show the requirements with no test.")
    return _out(f"{_title(project)}: {_row_said(row, 'Test suite')}.{cover} {step}",
                f"#/p/{pid}/checks" + ("?explain=tests" if row is not None and row["state"] != "passed" else ""),
                "health_enable" if row is None else "health_run", ["checks", "graph"])


def ci(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    row = _check_row(project, "ci")
    step = ("Next: turn on its CI/CD status check on Health." if row is None else
            "Next: open its Explain on Health; Rihma offers the fix when it has one." if row["state"] != "passed" else
            "Nothing needs you there.")
    return _out(f"{_title(project)}: {_row_said(row, 'CI/CD status')}. {step}", f"#/p/{project.pid}/checks",
                "health_enable" if row is None else "health_run", ["checks"])


def explain(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    from kernel import health_chat

    return health_chat.failure_first(factory, q, project, persona)


# "what changed in C-0009?" (that card's own change) and "since I last looked" (Review) are other answers'
NOT_CODE = re.compile(r"\b[CTFIQ]-\d{1,6}\b|\bsince (?:i|we) last\b|\bsince my last\b", re.I)


def code(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """The branch and its newest commits: the project's own folder's when it is on this computer, else its mirror's
    copy of that branch, never every branch of the mirror (a sibling project's branch, Rihmasto's own commit)."""
    from kernel import project_origin

    if NOT_CODE.search(q):
        return None

    main = next((f for f in project_origin.folders(project) if f["role"] in ("main", "working_copy")), None)
    b = project_origin.branches(project, main)
    branch = b.get("current") or b.get("adopted") or b.get("default")
    items, why = _branch_commits(project, main, branch)
    head = f"{_title(project)} is on {branch}" + (f" (default {b['default']})" if b.get("default") and
                                                   b.get("default") != branch else "") if branch else \
        f"{_title(project)}'s branch is not known to Rihmasto"
    if not items:
        return _out(f"{head}. No commit is readable here: {why}. Next: Sync its code, or add the folder it lives in.",
                    f"#/p/{project.pid}/overview", "parts", ["board"])
    newest = "; ".join(f"{c['short']} {str(c['at'])[:16].replace('T', ' ')} {c['author']}: {short(c['subject'], 90)}"
                       + (" (Rihmasto's own)" if c["author"] == OWN_AUTHOR else "") for c in items)
    return _out(f"{head}. Latest commits on it, newest first: {newest}. Next: the Board shows each with its task; "
                "Review lists what moved since you last looked.", f"#/p/{project.pid}/board", "dev_filters", ["board"])


OWN_AUTHOR = "Rihma kernel"      # the commit Rihmasto makes in its own mirror (the .gnomon/ surface)


def _branch_commits(project: Any, main: dict[str, Any] | None, branch: str | None) -> tuple[list[dict[str, Any]], str]:
    """The newest commits of the branch the project is on: its folder's when here, else the mirror's copy of it."""
    own = _folder_commits(main)
    if own:
        return own, ""
    repo = project.path("repo.git")
    if not repo.exists():
        return [], "it has no repository Rihmasto reads"
    from kernel.devboard import _git

    named = [f"refs/remotes/upstream/{branch}", f"refs/heads/{branch}"] if branch else []
    refs = [*named, "refs/remotes/upstream/HEAD", "HEAD"]
    ref = next((r for r in refs if _git(repo, "rev-parse", "--verify", "--quiet", r)), None)
    raw = _git(repo, "log", "-5", "--format=%h%x09%cI%x09%an%x09%s", ref) if ref else None
    rows = [line.split("\t", 3) for line in (raw or "").splitlines()]
    items = [{"short": r[0], "at": r[1], "author": r[2], "subject": r[3]} for r in rows if len(r) == 4]
    return items, "" if items else "the repository could not be read with git"


def _folder_commits(main: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The newest commits of the project's own folder on this computer (an attached repository), read-only."""
    from kernel.project_origin import _git

    if not main or not main["here"] or main.get("kind") != "git":
        return []
    raw = _git(main["path"], "log", "-5", "--format=%h%x09%cI%x09%an%x09%s") or ""
    rows = [line.split("\t", 3) for line in raw.splitlines()]
    return [{"short": r[0], "at": r[1], "author": r[2], "subject": r[3]} for r in rows if len(r) == 4]


def origin(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import project_origin

    o = project_origin.origin(project)
    here = [f"{f['label']} ({f['path']})" for f in project_origin.folders(project) if f["here"]]
    where = (f"Its code comes from {o['url']}" + (f" ({o.get('source')})" if o.get("source") else "")
             if o.get("url") else "Rihmasto knows no origin for its code")
    there = f"; on this computer: {', '.join(here[:3])}" if here else "; no folder of it is on this computer"
    step = (" Next: register that machine so it can be reached (\"add the machine this comes from\")."
            if o.get("kind") == "machine" and not o.get("registered") else "")
    return _out(f"{_title(project)}: {where}{there}.{step}", f"#/p/{project.pid}/overview", "parts", ["parts"])


def _place(p: Any) -> tuple[str, str]:
    """Where a project's code is read from: its folder and its branch."""
    folder = re.sub(r"[\/]+", "/", str(p.meta.get("upstream") or "")).rstrip("/").lower()
    return folder, str((p.read("adopted.json", {}) or {}).get("default_branch") or "")


def duplicate(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """Another project with the same title, by the Projects view's own rule (kernel/project_archive.py duplicates),
    or reading the same folder and branch; one that shares only the repository (another folder or branch of it) is
    told apart, and an archived one with the same title is said with why it was archived."""
    from kernel import project_archive, project_origin

    key = project_archive._key(project.meta.get("title"))
    group = next((g for g in project_archive.duplicates(factory) if project_archive._key(g["title"]) == key), None)
    url, here = project_origin.origin(project).get("url"), _place(project)
    same_place: list[str] = []
    shares: list[str] = []
    gone: list[str] = []
    for p in factory.projects(archived=True):
        if p.pid == project.pid:
            continue
        if p.meta.get("archived"):
            if project_archive._key(p.meta.get("title")) == key:
                gone.append(f"{p.meta.get('title')} ({p.pid}) is archived: "
                            f"{short(p.meta['archived'].get('reason') or 'no reason given', 90)}")
            continue
        if url and project_origin.origin(p).get("url") == url:
            (same_place if _place(p) == here and here[0] else shares).append(f"{p.meta.get('title')} ({p.pid})")
    return _duplicate_said(project, group, same_place, shares, gone)


def _duplicate_said(project: Any, group: dict[str, Any] | None, same_place: list[str], shares: list[str],
                    gone: list[str]) -> dict[str, Any]:
    parts = []
    if group is not None:
        copies = ", ".join(f"{c['title']} ({c['id']})" for c in group["copies"])
        parts.append(f"{_title(project)} shares its title with another live project: keep {group['keep']['title']} "
                     f"({group['keep']['id']}), the copies are {copies}. Next: \"archive the duplicates\" proposes it.")
    if same_place:
        parts.append(f"It reads the same folder and branch as {', '.join(same_place[:3])}: one of them is a copy. "
                     "Next: keep one and archive the other from Projects.")
    if shares:
        parts.append(f"It shares its repository with {', '.join(shares[:3])}, read from another folder or branch: "
                     "not a duplicate.")
    parts += [g + "." for g in gone[:2]]
    if not parts:
        parts.append(f"No other project shares {_title(project)}'s title or folder: it is not a duplicate.")
    return _out(" ".join(parts), "#/projects", "archived_projects")


def confidential(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """Whether it is confidential, what that allows, and the roles it blocks."""
    from kernel import itdata_project
    from kernel.confidential import confidential as is_conf

    if not is_conf(project):
        return _out(f"{_title(project)} is not confidential: its roles may use the hosted models Models setup routes "
                    "them to. To keep it on local models, mark it confidential in its settings.",
                    f"#/p/{project.pid}/itdata", "itdata_map", ["itdata"])
    view = itdata_project.project_view(project)
    blocked = [a["label"] for a in view.get("agents") or [] if a.get("blocked")]
    refused = [x["label"] for x in view["items"] if x.get("refused")]
    text = (f"{_title(project)} is confidential: every model call for it stays on this machine or your network"
            + (f"; refused here: {', '.join(refused)}" if refused else "") + ".")
    if blocked:      # a read question: the local model is offered in words, never proposed (SW-ask-do-2)
        from kernel import connect_chat

        text += f" Blocked until they have a local model: {', '.join(blocked)}.{connect_chat.local_hint()}"
    return _out(text, f"#/p/{project.pid}/itdata", "itdata_map", ["itdata"])


def _decided(c: dict[str, Any]) -> str:
    d = c.get("decision") or {}
    return f"{c['id']} {d.get('verdict')} by {d.get('person')} as {str(d.get('persona') or '').replace('_', ' ')}"


def approved(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel.canon import Canon

    done = [c for c in Canon(project).cards(state=None) if c["state"] != "open"][-6:]
    if not done:
        return _out(f"Nothing was decided on {_title(project)} yet.", f"#/p/{project.pid}/inbox", "decide")
    said = "; ".join(_decided(c) for c in reversed(done))
    return _out(f"Decided on {_title(project)}, newest first: {said}. Who acted shows every signed act.",
                f"#/p/{project.pid}/who", None, ["who"])


def owners(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import project_scan

    doc = project_scan.latest(project)
    if doc is None:
        return _out(f"{_title(project)} was never scanned, so its owners are not read. Next: scan it (\"scan this "
                    "project\"): CODEOWNERS, team folders and each item's owner are read.",
                    f"#/p/{project.pid}/overview", "project_scan")
    found = (doc.get("structure") or {}).get("owners") or []
    if not found:
        return _out(f"No owner is recorded for {_title(project)}: the scan found no CODEOWNERS and no owner on any "
                    "item. Next: add a CODEOWNERS file, or name an owner on its epics.", f"#/p/{project.pid}/board",
                    "dev_filters")
    names = ", ".join(str(o.get("owner") or o.get("name") or o)[:40] for o in found[:6])
    return _out(f"{_title(project)}'s owners, as its own files name them: {names}.", f"#/p/{project.pid}/board",
                "dev_filters")


def incidents(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import incidents as inc

    rows = [i for i in inc.incidents(factory, pid=project.pid) if i["state"] not in inc.DONE]
    if not rows:
        return _out(f"No incident is open on {_title(project)}.", f"#/p/{project.pid}/incidents", "incidents_open")
    said = "; ".join(f"{i['id']} {short(i.get('summary'), 90)} ({i['state']})" for i in rows[:5])
    return _out(f"{len(rows)} incident(s) open on {_title(project)}: {said}. Next: open {rows[0]['id']} and press "
                "Investigate, or the remedy it offers.", f"#/p/{project.pid}/incidents", "incidents_open")


def security(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    """Security problems: the secret scan and the assessment's security findings."""
    from kernel.assistant_live import open_findings

    every = open_findings(project)
    found = [f for f in every if re.search(r"secur", str(f.get("perspective")), re.I)]
    parts = [f"{_title(project)}: {_row_said(_check_row(project, 'secrets'), 'Secret scan')}."]
    if found:
        listed = "; ".join(f"{f['id']} ({f['severity']}) {f['said']}" for f in found[:4])
        parts.append(f"Security findings open: {listed}. Next: open the first on Assessment.")
    elif every:
        parts.append("The latest assessment has no open security finding. Next: keep the secret scan on a schedule.")
    else:
        parts.append("No assessment was run, so its security findings are not measured. Next: \"run the assessment\".")
    return _out(" ".join(parts), f"#/p/{project.pid}/assessment" if found else f"#/p/{project.pid}/checks",
                "assessment" if found else "health_run")


def evidence(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    from kernel.ask_do import named_checks
    from kernel.status import evidence as rows

    if named_checks(q):          # "what evidence does the secret scan have?": that check's, on Health
        return None
    if not project.path("contract.json").exists():
        return _out(f"{_title(project)} has no contract of Rihmasto's, so there is no evidence pack: its checks on "
                    "Health and its assessment are its evidence.", f"#/p/{project.pid}/checks", "health_run")
    counts: dict[str, int] = {}
    for e in rows(project):
        counts[e["state"]] = counts.get(e["state"], 0) + 1
    said = ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in sorted(counts.items(), key=lambda x: -x[1]))
    return _out(f"{_title(project)}'s criteria: {said or 'none'}. Verified means a passing gate proved it. Next: the "
                "Evidence view exports the pack.", f"#/p/{project.pid}/evidence", "export_evidence")


def spec(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """What the spec says: for a project Rihmasto builds itself its requirements, the questions answered and open, its
    stage and the next step; for an adopted or attached one, its requirements and how its own repository aligns."""
    from kernel.canon import Canon
    from kernel.next_step import next_step

    contract = project.read("contract.json", None) or project.read("spec.json", None) or {}
    reqs = contract.get("requirements") or []
    if project.meta.get("source_kind") in ("adopted", "attached"):
        return _own_spec(project, reqs)
    asked = Canon(project).questions()
    open_ = [x for x in asked if x.get("status") == "open"]
    nxt: dict[str, Any] = next(iter(a for a in next_step(project).get("actions") or [] if a.get("label")), {})
    step = f" Next: {nxt['label']}." if nxt else ""
    route = f"#/p/{project.pid}/{'spec' if reqs else 'questions'}"
    return _out(f"{_spec_head(project, reqs)}. Questions: {len(asked) - len(open_)} answered, {len(open_)} open.{step}",
                route, nxt.get("control"), ["spec"])


def _own_spec(project: Any, reqs: list[dict[str, Any]]) -> dict[str, Any]:
    """An adopted or attached project's spec: its requirements, and what Alignment read from its own repository."""
    from kernel import alignment_records

    view = alignment_records.view(project)
    head = _spec_head(project, reqs)
    if not view.get("scanned"):
        return _out(f"{head}. Its own repository is not aligned yet. Next: read its specs and tests on Alignment "
                    "(Scan it).", f"#/p/{project.pid}/align", None, ["align"])
    summary = (view.get("summary") or {}).get("text") or ""
    waiting = (view.get("status") or {}).get("open") or 0
    return _out(f"{head}. From its own repository: {summary}; {waiting} item(s) to review. Next: review them on "
                "Alignment.", f"#/p/{project.pid}/align", None, ["align"])


def _spec_head(project: Any, reqs: list[dict[str, Any]]) -> str:
    listed = ("; ".join(f"{r.get('id')} {short(r.get('statement') or r.get('title') or '', 80)}" for r in reqs[:4])
              if reqs else "none written yet: they are drawn from its documents and the answers to its questions")
    return f"{_title(project)}'s spec (stage {project.meta.get('stage')}): {len(reqs)} requirement(s): {listed}"


REACH = re.compile(r"\bis\s+(?:the\s+)?([\w.-]+)\s+(?:reachable|up|online|on|running|connected)\b", re.I)
NOT_MACHINE = {"it", "this", "that", "site", "app", "service", "ci", "project", "code", "test", "tests", "check"}


def unknown_machine(factory: Any, name: str, persona: str, project: Any = None) -> dict[str, Any] | None:
    """"Is <machine> up?" for a machine not in the machines list: which projects come from it, and registering it
    from the open project when it is one of them, else the first (a known machine is kernel/asks_chat.py's)."""
    from kernel import machines, project_origin

    low = name.lower()
    if low in NOT_MACHINE or machines.get(factory, low) is not None:
        return None
    from_it = [p for p in factory.projects()
               if (o := project_origin.origin(p)).get("kind") == "machine" and str(o.get("host") or "").lower() == low]
    if not from_it:
        return None
    from kernel import connect_chat

    first = next((p for p in from_it if project is not None and p.pid == project.pid), from_it[0])
    reg = connect_chat.register(factory, first, persona)
    names = ", ".join(_title(p) for p in from_it[:5])
    return _out(f"{name} is not in Rihmasto's machines list, so it cannot be tested from here yet. "
                f"{len(from_it)} project(s) come from it: {names}. Next: register it, then test it. "
                + reg["answer"], f"#/p/{first.pid}/itdata", "connect_machine", ["connections"], reg.get("propose"))


def runner(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import connect_chat

    return connect_chat.needed(factory, project, persona, "what is still needed for where it runs and its runners")
