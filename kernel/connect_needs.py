"""What each project needs connected, against what is (FR-CNX1): the "connect" area of the scorecard and its fixes.

The owner (2026-11-30): every view populated for EVERY project, "now vs should", with the fix Rihma does on
confirmation. For connections the columns are, for every project but Rihmasto's own records:

- **Where it lives** (``where``): its folders are on this computer (or Rihmasto reads its mirror), the machine its
  code comes from is in the machines list and was reached, and every self-hosted CI runner it uses is on a known
  machine. A ``gpu:Desktop/tools`` origin with no such machine is *missing*, fixed by **Register the machine**
  (one signed write to Rihmasto's own list); a registered machine never tested is *not measured*, fixed by
  **Test it**; a machine that did not answer is *failing*, with the doctor's reason and steps;
- **Code host** (``code_host``): a project whose code is on GitHub needs GitHub's command line signed in, or a
  token, for Health's CI runs and the Square's issues; never tested is fixed by **Test it**; another host is said
  as not read; a project not on a code host does not need one;
- **Models** (``models``): every role's model answered its last Test (kernel/model_status.py), and a confidential
  project's roles are not blocked by a hosted model;
- **Data integrations** (``integrations``): each data system the project declares is bound and approved.

Whether its coding agents hear a nudge is the agent swarm's (kernel/scorecard_swarm.py): the IT view shows those
columns beside these, read from that area, never measured twice.

Each area may be audited only, or applied: ``mode(factory, pid)`` is ``audit`` (Rihma traces and says what is
missing, and offers no fix) or ``apply`` (the default: Rihma offers the fixes, each applied on a person's signed
confirmation). Nothing is ever applied without one. Reading writes nothing.
"""

from __future__ import annotations

import re
import time
from typing import Any

from kernel import fixes, itdata
from kernel.scorecard import Cell, Column, Provider, href

PERSONAS = ("it", "developer", "operations", "ai_architect")
MODES = ("apply", "audit")
MODE_FILE = "connect_mode.json"
FORGES = {"gitlab": "GitLab", "bitbucket": "Bitbucket", "azure_devops": "Azure DevOps"}
_SLUG = re.compile(r"[^a-z0-9.-]+")
_shared: dict[str, tuple[float, dict[str, Any]]] = {}
_origins: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}
SHARED_S = 5
LOCAL_ASK = "use my local model for the blocked roles"     # kernel/connect_chat.py answers it with the change


def columns(project: Any) -> list[Column]:
    if str(project.pid).startswith("_"):
        return []
    return [Column("where", "Where it lives", "its folders here, the machine its code comes from and its CI runners: "
                                              "known and reached", PERSONAS),
            Column("code_host", "Code host", "whether Rihmasto can read its CI runs and issues where its code is",
                   PERSONAS),
            Column("models", "Models", "whether each role's model answers, and may be used for this project",
                   PERSONAS),
            Column("integrations", "Data integrations", "whether each data system it declares is bound and approved",
                   ("it", "operations"))]


# -- audit only, or apply ----------------------------------------------------------------------------------------

def modes(factory: Any) -> dict[str, Any]:
    """The platform's mode and each project's own, as kept."""
    got = itdata.kept(factory, MODE_FILE)
    platform = got.get("platform") if got.get("platform") in MODES else "apply"
    projects = {k: v for k, v in (got.get("projects") or {}).items() if v in MODES}
    return {"platform": platform, "projects": projects, "set": got.get("set") or {}}


def mode(factory: Any, pid: str | None = None) -> str:
    """``audit`` or ``apply`` for a project (its own, else the platform's), or the platform's."""
    m = modes(factory)
    return m["projects"].get(pid, m["platform"]) if pid else m["platform"]


# -- what is read once for every project -------------------------------------------------------------------------

def shared(factory: Any) -> dict[str, Any]:
    """What every project's cells read alike: the machines, the kept tests, the models and the mode. Kept a few
    seconds, so one grid of twenty projects reads them once."""
    key = str(factory.home)
    hit = _shared.get(key)
    if hit and time.monotonic() - hit[0] < SHARED_S:
        return hit[1]
    from kernel import machines, model_status, models_setup

    try:
        view = models_setup.models_view(probe=False)
        models = model_status.summary(factory, view)
    except (OSError, ValueError, KeyError, models_setup.ModelsRefused) as exc:
        models = {"roles": {}, "counts": {}, "line": f"the models could not be read ({exc})", "error": True}
        view = {"roles": []}
    out = {"machines": machines.listed(factory), "health": itdata.kept(factory, "health.json"), "models": models,
           "model_view": view, "modes": modes(factory), "demo": itdata.demo_home(factory)}
    _shared[key] = (time.monotonic(), out)
    return out


def forget() -> None:
    """Forget what was read for every project (after a test or a change)."""
    _shared.clear()
    _origins.clear()


def _when(at: str | None) -> str:
    return f" ({str(at)[:16].replace('T', ' ')})" if at else ""


def host_slug(host: str) -> str:
    return _SLUG.sub("-", str(host).lower()).strip("-.")[:40] or "machine"


# -- the cells ------------------------------------------------------------------------------------------------------

def _origin(project: Any) -> dict[str, Any]:
    """Where the project lives (kernel/project_origin.py), read once for a few seconds: the cells and the fixes ask."""
    from kernel import project_origin

    key = (str(project.factory.home), project.pid)
    hit = _origins.get(key)
    if hit is None or time.monotonic() - hit[0] > SHARED_S:
        hit = (time.monotonic(), project_origin.resolve(project, sessions=False))
        _origins[key] = hit
    return hit[1]


def unknown_runners(project: Any) -> list[dict[str, Any]]:
    """The self-hosted CI runners the project uses that no machine is labelled for: {file, labels, label}."""
    try:
        return unknown_runners_of(_origin(project))
    except (OSError, ValueError, KeyError):
        return []


def runner_hint(runners: list[dict[str, Any]]) -> str:
    """What fixes an unknown CI runner, in words a person can say to Ask Rihma as they are (never a placeholder)."""
    label = next((r["label"] for r in runners if r.get("label")), None)
    if label is None:
        return ("Its labels are all generic, so no one machine can be named for it: give the runner a label of its own "
                "in the workflow, then say which machine carries it on Runners")
    return (f"If this computer runs it, press This computer runs {label} or ask Rihma \"this computer runs the CI "
            f"runner {label}\"; if another machine does, add it on Runners with the runner label {label}")


def unknown_runners_of(r: dict[str, Any]) -> list[dict[str, Any]]:
    """The same, from an origin already read (kernel/project_origin.py ``resolve``)."""
    from kernel import machines

    out = []
    for row in r.get("ci") or []:
        for w in row.get("workflows") or []:
            for r in w["runners"]:
                if r["hosted"] == "self-hosted" and not r["machine"]:
                    named = [x for x in r["labels"] if x not in machines.GENERIC_LABELS]
                    out.append({"file": w["file"], "labels": r["labels"], "label": named[0] if named else None})
    return out


def _machine_cell(pid: str, name: str, sh: dict[str, Any], words: str, applying: bool) -> Cell | None:
    """A registered machine the project lives on: reached, failing, or never tested (None when reached, or when it is
    reached by hand, such as this computer named for its CI runner: nothing connects to it, so nothing to test)."""
    row = next((m for m in sh["machines"] if m["name"] == name), {})
    if row.get("reach") == "hand":
        return None
    h = sh["health"].get(f"machine:{name}")
    if h is None:
        return Cell("not_measured", label="not tested", why=f"{words} is on {name}, which was never tested from here: "
                                                            "Test it, and Rihmasto knows whether it reaches it",
                    evidence_href=href(pid, "itdata"), fix=f"connect.test-machine.{host_slug(name)}" if applying else None)
    if h.get("ok") is False:
        return Cell("failing", label=f"{name} not reached", why=f"{words} is on {name}, which did not answer its last "
                                                                f"test{_when(h.get('at'))}: {h.get('why')}",
                    evidence_href=href(pid, "itdata"))
    return None


def _origin_machine(pid: str, org: dict[str, Any], sh: dict[str, Any], applying: bool) -> Cell | None:
    """The machine the code comes from over ssh: missing from the list, never tested, not reached; None when fine."""
    if org.get("kind") != "machine":
        return None
    host = str(org.get("host") or "")
    if not org.get("registered"):
        return Cell("gap", label=f"add {host}", why=f"its code comes from {org.get('url')} over ssh, and {host} is not "
                                                    "in your machines list: Rihmasto can neither test it nor carry asks "
                                                    "there. Register the machine, then Test it",
                    evidence_href=href(pid, "itdata"),
                    fix=f"connect.register-machine.{host_slug(host)}" if applying else None)
    return _machine_cell(pid, str(org.get("machine")), sh, "its code", applying)


def _runners(pid: str, r: dict[str, Any], sh: dict[str, Any], applying: bool) -> Cell | None:
    """Its self-hosted CI runners: one no machine is labelled for, or a known one never tested or not reached."""
    unknown = [c for c in r["machines"]["cannot_see"] if c.startswith("CI ")]
    if unknown:
        return Cell("look", count=len(unknown), label="CI runner unknown", why=unknown[0] + ". " +
                    runner_hint(unknown_runners_of(r)), evidence_href=href(pid, "itdata"))
    known = {m["name"] for m in sh["machines"]}
    for name, what in r["machines"]["on"].items():
        if name in known and any(w.startswith("CI ") for w in what):
            cell = _machine_cell(pid, name, sh, "its CI runner", applying)
            if cell is not None:
                return cell
    return None


def _not_here(project: Any, r: dict[str, Any]) -> Cell:
    """None of its folders is on this computer: read from Rihmasto's mirror, built in Rihmasto's own home (a project
    Rihmasto shapes and builds needs no folder of its own), or not readable here, with how to make it readable."""
    from kernel.adopt import is_adopted

    pid = project.pid
    mirror = r.get("mirror") or {}
    if mirror.get("rev"):
        return Cell("ok", label="read from its mirror", why="its folders are not on this computer; Rihmasto reads its "
                    "code from its own mirror of " + str(mirror.get("upstream") or "its origin"),
                    evidence_href=href(pid, "itdata"))
    away = r["folders"][0]["path"] if r["folders"] else None
    if away is None and not is_adopted(project):
        return Cell("ok", label="in Rihmasto's home", why="Rihmasto shapes and builds it in its own home, so it needs no "
                    "folder of its own. When its code lives in a repository of its own, add that folder as a part on "
                    "its Overview (Parts)", evidence_href=href(pid, "overview"))
    if away is None:
        return Cell("gap", label="folder not known", why="it was adopted, but no folder or address was recorded for it, "
                    "so Rihmasto cannot read its code here: add its folder as a part on its Overview (Parts), and "
                    "Rihmasto reads it from there", evidence_href=href(pid, "overview"))
    return Cell("unavailable", label="not on this computer",
                why=f"its folder {away} is not on this computer and Rihmasto keeps no mirror of it: open the project on "
                    "the computer that has it, or add the folder where it is here as a part on its Overview (Parts)",
                evidence_href=href(pid, "overview"))


def where_cell(project: Any, sh: dict[str, Any], r: dict[str, Any] | None = None) -> Cell:
    """Where it lives: its folders here, the machine its code comes from, its CI runners; the first problem found."""
    pid = project.pid
    r = r or _origin(project)
    applying = mode(project.factory, pid) == "apply"
    org, found = r["origin"], r["folders"]
    here = [f for f in found if f["here"]]
    cell = _origin_machine(pid, org, sh, applying) or _runners(pid, r, sh, applying)
    if cell is not None:
        return cell
    if not here:
        return _not_here(project, r)
    origin = {"github": f"GitHub {org.get('slug')}", "machine": f"{org.get('machine')}, reached"}.get(
        str(org.get("kind")), "")
    return Cell("ok", count=len(here), label=f"{len(here)} of {len(found)} here",
                why=f"{len(here)} of its {len(found)} folder(s) on this computer" + (f"; origin {origin}" if origin else ""),
                evidence_href=href(pid, "itdata"))


def code_host_cell(project: Any, sh: dict[str, Any], r: dict[str, Any] | None = None) -> Cell:
    from kernel import connect_items as ci

    pid = project.pid
    org = (r or _origin(project))["origin"]
    kind = str(org.get("kind"))
    if kind in FORGES:
        return Cell("unavailable", label=f"{FORGES[kind]}: not read",
                    why=f"its code is on {FORGES[kind]} ({org.get('slug') or org.get('url')}): Rihmasto reads CI runs "
                        "and issues from GitHub only, so they are not seen here", evidence_href=href(pid, "itdata"))
    if kind != "github":
        return Cell("na", why="its code is not on a code host, so nothing is read from one")
    gh = ci.github([pid])[0]
    h = sh["health"].get(ci.GITHUB_ID)
    if gh["missing"]:
        return Cell("gap", label="no GitHub access", why=gh["missing"][0], evidence_href=href(pid, "itdata"))
    if h is None:
        return Cell("not_measured", label="not tested", why=f"its code is on GitHub {org.get('slug')}; whether gh is "
                                                            "signed in here was never tested: Test it",
                    evidence_href=href(pid, "itdata"),
                    fix="connect.test-code-host" if mode(project.factory, pid) == "apply" else None)
    if h.get("ok") is False:
        return Cell("failing", label="GitHub not reached", why=f"{h.get('why')}{_when(h.get('at'))}: run gh auth login "
                                                               "on this computer once, then Test again",
                    evidence_href=href(pid, "itdata"))
    return Cell("ok", label="GitHub reached", why=f"GitHub {org.get('slug')}: {h.get('why')}{_when(h.get('at'))}",
                evidence_href=href(pid, "itdata"))


def models_cell(project: Any, sh: dict[str, Any]) -> Cell:
    from kernel.confidential import confidential

    pid = project.pid
    if sh["demo"]:
        return Cell("ok", label="the demo's model", why="a demo home answers with its scripted model",
                    evidence_href="#/models")
    m = sh["models"]
    if m.get("error"):
        return Cell("unavailable", why=m["line"], evidence_href="#/models")
    if confidential(project):
        hosted = [r["role"] for r in sh["model_view"]["roles"] if not r.get("local") and not r.get("harness")]
        if hosted:
            return Cell("look", count=len(hosted), label=f"{len(hosted)} blocked",
                        why=f"This project is confidential and the {', '.join(h.replace('_', ' ') for h in hosted)} use "
                            "a hosted model, so their work is refused here: press Use my local model for these roles, "
                            f"or ask Rihma \"{LOCAL_ASK}\" (it changes Models setup for every project)",
                        evidence_href=href(pid, "itdata"))
    c, n = m["counts"], len(m["roles"])
    if c.get("failed"):
        bad = next(k for k, v in m["roles"].items() if v["state"] == "failed")
        return Cell("failing", count=c["failed"], label=f"{c['failed']} failed",
                    why=f"the {bad.replace('_', ' ')}'s model {m['roles'][bad]['said']}", evidence_href="#/models")
    if c.get("untested") == n:
        return Cell("not_measured", label="not tested", why="no role's model was tested here yet: Test every role on "
                                                            "Models, and each says whether it answers",
                    evidence_href="#/models")
    if c.get("untested") or c.get("stale"):
        k = c.get("untested", 0) + c.get("stale", 0)
        return Cell("look", count=k, label=f"{c.get('answered', 0)} of {n} answer", why=m["line"] + " Test the others: "
                    "Test every role here or on Models, and each says whether it answers", evidence_href="#/models")
    return Cell("ok", count=n, label=f"{n} answer", why=m["line"], evidence_href="#/models")


def integrations_cell(project: Any) -> Cell:
    from kernel import itdata_project

    pid = project.pid
    ints = itdata_project.integrations_of(project)
    if not ints:
        return Cell("na", why="it declares no data integration")
    waiting = [x for x in ints if x["missing"]]
    if waiting:
        return Cell("gap", count=len(waiting), label=f"{len(waiting)} not set up",
                    why=f"{waiting[0]['label']}: {waiting[0]['missing'][0]}", evidence_href=href(pid, "itdata"))
    return Cell("ok", count=len(ints), label=f"{len(ints)} bound", why="each declared data system is bound and "
                                                                       "approved", evidence_href=href(pid, "itdata"))


def cells(project: Any) -> dict[str, Cell]:
    sh = shared(project.factory)
    try:
        r = _origin(project)
    except (OSError, ValueError, KeyError) as exc:
        why = f"where it lives could not be read ({type(exc).__name__})"
        r = None
        out = {"where": Cell("unavailable", why=why), "code_host": Cell("unavailable", why=why)}
    else:
        out = {"where": where_cell(project, sh, r), "code_host": code_host_cell(project, sh, r)}
    out["models"] = models_cell(project, sh)
    out["integrations"] = integrations_cell(project)
    if mode(project.factory, project.pid) == "audit":
        out = {k: Cell(c.state, c.count, c.label, c.why + " (audit only: Rihma traces it and offers no fix)"
                       if c.state not in ("ok", "na") else c.why, c.evidence_href, None) for k, c in out.items()}
    return out


PROVIDER = Provider(area="connect", title="Connections", columns=columns, cells=cells,
                    href=lambda pid: href(pid, "itdata"), personas=PERSONAS)


# -- fixes ------------------------------------------------------------------------------------------------------------

def _register(groups: dict[str, dict[str, Any]], pid: str, org: dict[str, Any]) -> None:
    host = str(org.get("host") or "")
    fid = f"connect.register-machine.{host_slug(host)}"
    g = groups.setdefault(fid, {"kind": "register_machine", "op": "register_machine", "host": host, "args": {},
                                "writes": {}, "priority": "P2"})
    g["args"][pid] = {"name": host_slug(host), "address": host}
    g["writes"][pid] = [f"_factory/machines.json: the machine {host_slug(host)}, reached by ssh {host} (Rihmasto's "
                        "own list; nothing on that machine)"]


def _test(groups: dict[str, dict[str, Any]], pid: str, fid: str, item: str, kind: str, what: str) -> None:
    g = groups.setdefault(fid, {"kind": kind, "op": "test_connection", "item": item, "what": what, "args": {},
                                "writes": {}, "priority": "P3"})
    g["args"][pid] = {"item": item}
    g["writes"][pid] = [f"itdata/health.json: the test's result for {what} (one read-only test, kept)"]


def provide(factory: Any, project: Any = None) -> list[fixes.Fix]:
    """Register the machine a project's code comes from, and Test what was never tested: one fix per machine or
    host, fitting every project it is for (projects audited only are left out)."""
    projects = [project] if project is not None else [p for p in factory.projects() if not p.pid.startswith("_")]
    groups: dict[str, dict[str, Any]] = {}
    for p in projects:
        if str(p.pid).startswith("_") or mode(factory, p.pid) != "apply":
            continue
        try:
            got = cells(p)
        except (OSError, ValueError, KeyError):
            continue
        for key in ("where", "code_host"):
            fid = got[key].fix
            if not fid:
                continue
            if fid.startswith("connect.register-machine."):
                _register(groups, p.pid, _origin(p)["origin"])
            elif fid.startswith("connect.test-machine."):
                name = fid.removeprefix("connect.test-machine.")
                _test(groups, p.pid, fid, f"machine:{name}", "test_machine", f"the machine {name}")
            elif fid == "connect.test-code-host":
                _test(groups, p.pid, fid, "code:github", "test_code_host", "GitHub")
    return [_fix(fid, g) for fid, g in groups.items()]


def _fix(fid: str, g: dict[str, Any]) -> fixes.Fix:
    n = len(g["args"])
    if g["kind"] == "register_machine":
        title = f"Register the machine {g['host']}"
        said = (f"The code of {n} project(s) comes from {g['host']} over ssh, which is not in your machines list: "
                "Rihmasto can neither test it nor carry asks to its agents. Registering it writes one line to "
                "Rihmasto's own list; then Test it.")
    else:
        title = f"Test {g['what']}"
        said = (f"{n} project(s) depend on {g['what']}, which was never tested from this computer: one read-only test "
                "says whether it answers, and why not with the steps to fix it.")
    return fixes.Fix(id=fid, area="connect", kind=g["kind"], title=title, op=g["op"], projects=list(g["args"]),
                     args=g["args"], priority=g["priority"], cause=fid, writes=g["writes"],
                     evidence={"said": said, "count": n, "href": "#/connections"})


fixes.register("connect", provide)

__all__ = ["MODES", "PROVIDER", "cells", "columns", "forget", "host_slug", "mode", "modes", "provide", "shared"]
