"""What runs where, and is it checked (Insights for IT and developers, FR-INS2; FB-0022).

The owner (FB-0022): in a game, IT and the developer should see the infrastructure, such as its multiplayer
server, not only the tester's view. This module reads, by rule and reading only, what a project's own files say it
runs, and joins it with what IT checks on it:

- **components**: each deploy target its folders declare (kernel/origin_files.py through kernel/project_origin.py:
  Terraform with its providers, environments and modules, a CDK app, a Dockerfile, a Compose file, a deploy
  workflow, deployment notes), a **database** for each infrastructure module named like one (cloudsql, rds,
  postgres ...), a **multiplayer server** where a container or a Compose file names a multiplayer backend
  (Nakama, Colyseus, Agones, Photon ...), and the **network code** of a game (its multiplayer, netcode or
  networking folders). Files under example, demo, hand-over or build-output folders are listed apart as examples:
  they are not where the project runs;
- **checked**: whether a check that watches that kind of component is enabled on Health (kernel/checks/store.py),
  and the solution types IT's check set is built from (kernel/itops.py);
- **concerns**, each with its impact and the one thing that moves it: a component nothing checks, a deploy step
  that is a placeholder (its line quoted), an assessment finding inside a component's folder (a container that
  runs as root), and environments with no address, so nothing deployed can be probed.

``implied_types`` are the solution types the components show the project runs (a server, a database), so IT's
check set can be built from what is really there (kernel/insights_scorecard.py offers it as a fix). Nothing here
writes; git runs read-only through kernel/project_origin.py, and a read is kept for a minute (and read again at
once when the project's check set, checks or parts change).
"""

from __future__ import annotations

import copy
import re
import threading
import time
from pathlib import PurePosixPath
from typing import Any

from kernel.work_structures import plural

EXAMPLE_DIRS = frozenset({"demo", "demos", "example", "examples", "sample", "samples", "output", "outputs",
                          "handovers", "handover", "blueprint", "blueprints", "tmp", "fixtures", "testdata", "archive",
                          "results"})
TEST_DIRS = frozenset({"tests", "test", "spec", "__tests__", "fixtures", "testdata"})
BACKEND = re.compile(r"\b(nakama|heroiclabs|colyseus|agones|photon|playfab|smartfox|edgegap|mirror-?networking|"
                     r"fish-?net|hathora|spacetimedb)\b", re.I)
NET_DIRS = frozenset({"multiplayer", "netcode", "networking", "network", "matchmaking", "matchmaker", "lobby",
                      "realtime", "replication"})
DB_MODULE = re.compile(r"cloud_?sql|\brds\b|aurora|database|\bdb\b|postgres|mysql|dynamo|cosmos|redis|firestore|"
                       r"spanner|mongo", re.I)
STUB = re.compile(r"placeholder|not (yet )?implemented|unimplemented|\bstub\b|todo:? *deploy|echo\s+['\"]?(would )?"
                  r"deploy", re.I)
PROVIDERS = {"google": "Google Cloud", "aws": "AWS", "azurerm": "Azure", "azure": "Azure", "kubernetes": "Kubernetes",
             "cloudflare": "Cloudflare", "digitalocean": "DigitalOcean", "hcloud": "Hetzner"}
# What watches each kind of component on Health: a component is checked when one of these kinds is enabled.
COVER: dict[str, tuple[str, ...]] = {
    "multiplayer": ("app", "probe", "tls", "dns", "deployment"),
    "container": ("app", "probe", "deployment", "uptime"), "compose": ("app", "probe", "deployment"),
    "cloud": ("app", "probe", "dns", "tls", "destinations", "deployment", "uptime"),
    "database": ("database", "replication"), "workflow": ("ci", "destinations", "deployment"), "network": ("tests",),
    "doc": ()}
KIND_WORDS = {"multiplayer": "Multiplayer server", "container": "Container", "compose": "Services run together",
              "cloud": "Cloud infrastructure", "database": "Database", "workflow": "Deploy workflow",
              "network": "Network code", "doc": "Deployment notes"}
IMPLIES = {"multiplayer": "web_service", "container": "web_service", "compose": "web_service", "cloud": "web_service",
           "database": "database"}
CACHE_S = 60
MAX_COMPONENTS = 24
_cache: dict[str, tuple[float, tuple[float, ...], dict[str, Any]]] = {}
_found_cache: dict[str, tuple[float, tuple[float, ...], dict[str, Any]]] = {}
_lock = threading.Lock()


def _is_example(rel: str) -> bool:
    return bool(EXAMPLE_DIRS.intersection(p.lower() for p in rel.split("/")[:-1]))


def _is_test(rel: str) -> bool:
    return bool(TEST_DIRS.intersection(p.lower() for p in rel.split("/")[:-1])) or _is_example(rel)


def _merged(components: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One component per kind and folder: the same folder found by two files, or in two parts, is said once."""
    out: dict[tuple[str, tuple[str, ...]], dict[str, Any]] = {}
    for c in components:
        key = (c["kind"], tuple(c["dirs"]) or (c["label"],))
        if key in out:
            kept = out[key]
            kept["files"] = list(dict.fromkeys(kept["files"] + c["files"]))[:8]
            if c["folder"] not in kept["folder"].split(", "):
                kept["folder"] += ", " + c["folder"]
            kept["stub"] = kept["stub"] or c["stub"]
        else:
            out[key] = c
    return list(out.values())


def _stub(tree: Any, files: list[str]) -> dict[str, Any] | None:
    """The first line of these files that says the step is a placeholder or not implemented, quoted with any
    credential on it masked (a page, Ask Rihma and the ledger never show a key from the project's files)."""
    from kernel.redteam.masking import mask

    for rel in files[:12]:
        for n, line in enumerate(tree.text(rel).splitlines(), 1):
            if STUB.search(line):
                return {"path": rel, "line": n, "text": mask(line.strip())[:160]}
    return None


def _backend(tree: Any, files: list[str]) -> str | None:
    """The multiplayer backend a container or Compose file names, by its path or its text."""
    for rel in files[:12]:
        found = BACKEND.search(rel) or BACKEND.search(tree.text(rel)[:20000])
        if found:
            return found.group(1).lower().replace("heroiclabs", "nakama")
    return None


def _component(kind: str, label: str, folder: str, files: list[str], **more: Any) -> dict[str, Any]:
    dirs = sorted({str(PurePosixPath(f).parent) for f in files})
    first = files[0] if files else None
    return {"id": f"{kind}:{folder}:{dirs[0] if dirs else label}", "kind": kind, "kind_said": KIND_WORDS[kind],
            "label": label, "folder": folder, "dirs": [d for d in dirs if d != "."][:6], "files": files[:8],
            "source": {"path": first, "line": 1} if first else None, "environments": [], "provider": None,
            "stub": None, "findings": []} | more


def _terraform(tree: Any, folder: str, row: dict[str, Any], files: list[str]) -> list[dict[str, Any]]:
    d = row.get("detail") or {}
    providers = [PROVIDERS.get(p, p) for p in d.get("providers") or []]
    envs = list(d.get("environments") or [])
    out = [_component("cloud", "Infrastructure as code (Terraform)" + (f" on {', '.join(providers)}" if providers
                                                                       else ""), folder, files,
                      environments=envs, provider=", ".join(providers) or None, stub=_stub(tree, files))]
    for module in d.get("modules") or []:
        if DB_MODULE.search(module):
            mine = [f for f in files if f"/modules/{module}/" in f"/{f}"] or files
            out.append(_component("database", f"Database (Terraform module {module})", folder, mine,
                                  environments=envs, provider=", ".join(providers) or None))
    return out


def _container(tree: Any, folder: str, row: dict[str, Any], files: list[str]) -> list[dict[str, Any]]:
    out = []
    by_dir: dict[str, list[str]] = {}
    for f in files:
        by_dir.setdefault(str(PurePosixPath(f).parent), []).append(f)
    base = "container" if row["kind"] == "dockerfile" else "compose"
    for d, mine in sorted(by_dir.items()):
        backend = _backend(tree, mine)
        kind = "multiplayer" if backend else base
        where = d if d != "." else "the top folder"
        label = (f"Multiplayer server ({backend.title()}) in {where}" if backend else
                 f"{'Container' if base == 'container' else 'Services run together'} in {where}")
        out.append(_component(kind, label, folder, mine, backend=backend))
    return out


def _workflow(tree: Any, folder: str, row: dict[str, Any], files: list[str]) -> list[dict[str, Any]]:
    detail = row.get("detail") or {}
    jobs = ", ".join(detail.get("jobs") or []) or "a deploy job"
    return [_component("workflow", f"Deploy workflow ({jobs})", folder, files,
                       environments=list(detail.get("environments") or []), stub=_stub(tree, files))]


def _notes(tree: Any, folder: str, row: dict[str, Any], files: list[str]) -> list[dict[str, Any]]:
    return [_component("doc", "Deployment notes", folder, files)]


def _other(tree: Any, folder: str, row: dict[str, Any], files: list[str]) -> list[dict[str, Any]]:
    return [_component("cloud", row.get("label") or row["kind"], folder, files, stub=_stub(tree, files))]


READERS = {"terraform": _terraform, "dockerfile": _container, "compose": _container, "workflow": _workflow,
           "deploy_doc": _notes}


def _from_target(tree: Any, folder: str, row: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """A deploy target as components, and the files of it that sit in example or output folders."""
    paths = list(row.get("paths") or [])
    files = [p for p in paths if not _is_example(p)]
    examples = [p for p in paths if _is_example(p)]
    if not files:
        return [], examples
    return READERS.get(row["kind"], _other)(tree, folder, row, files), examples


def _network(tree: Any, folder: str, game: bool, has_backend: bool) -> list[dict[str, Any]]:
    """A game's network code: its multiplayer, netcode or networking folders (tests and examples left out)."""
    if not (game or has_backend):
        return []
    found: dict[str, list[str]] = {}
    for rel in tree.files:
        parts = rel.split("/")[:-1]
        if _is_test(rel) or any(p.lower() == "docs" for p in parts):
            continue
        hit = next((i for i, p in enumerate(parts) if p.lower() in NET_DIRS), None)
        if hit is not None:
            found.setdefault("/".join(parts[:hit + 1]), []).append(rel)
    return [_component("network", f"Network code in {d}", folder, files, count=len(files))
            for d, files in sorted(found.items(), key=lambda kv: -len(kv[1]))[:3]]


def _part_risk(check: dict[str, Any], rel: str) -> bool:
    """A failed security finding of a part: not a secret-scan hit (Health judges those), not in a test file."""
    secret = "SECRET" in str(check.get("key") or "")
    failed = check.get("verdict") == "failed" and check.get("perspective") == "security"
    return failed and not secret and not _is_test(rel)


def _findings(project: Any) -> list[dict[str, Any]]:
    """The latest assessment's failed security checks that name a file (a secret hit is Health's to judge, and a
    test file is not where it runs): (title, severity, file, line)."""
    index = project.read("assessments/index.json", None)
    if not isinstance(index, list) or not index:
        return []
    record = project.read(f"assessments/{index[-1].get('id')}.json", None) or {}
    out = []
    for c in record.get("checks") or []:
        ev = next((e for e in c.get("evidence") or [] if isinstance(e, dict) and e.get("file")), None)
        if ev and _part_risk(c, str(ev["file"])):
            out.append({"id": c.get("id"), "title": c.get("title"), "severity": c.get("severity"),
                        "perspective": c.get("perspective"), "file": ev["file"], "line": ev.get("line"),
                        "assessment": index[-1].get("id")})
    return out


def _measuring(project: Any) -> tuple[set[str], set[str]]:
    """The kinds of check that are on, and those of them that measure (a check turned on that never ran, or whose
    last run could not measure, watches nothing yet: Health's own reading of each, kernel/health_causes.py)."""
    from kernel import health_causes as hc
    from kernel.checks import store as cstore

    on, measuring = set(), set()
    for key, entry in cstore.enabled(project).items():
        kind = str(entry.get("kind") or key.split(":")[0])
        on.add(kind)
        if hc.check_row(project, key, entry)["state"] != "not_measured":
            measuring.add(kind)
    return on, measuring


def _covered(components: list[dict[str, Any]], on: set[str], measuring: set[str]) -> None:
    """Each part checked when a check that watches its kind measures; one turned on and not measuring yet is said."""
    for c in components:
        kinds = COVER[c["kind"]]
        by = sorted(k for k in kinds if k in measuring)
        c["checked"] = {"state": "na" if not kinds else "checked" if by else "unchecked", "by": by,
                        "on": sorted(k for k in kinds if k in on and k not in measuring), "would": list(kinds)}


def _attach(components: list[dict[str, Any]], findings: list[dict[str, Any]]) -> None:
    for f in findings:
        best = max((c for c in components for d in c["dirs"] if f["file"].startswith(d + "/")),
                   key=lambda c: max(len(d) for d in c["dirs"]), default=None)
        if best is not None:
            best["findings"].append(f)


def _found(project: Any) -> dict[str, Any]:
    """What the project's own files say it runs: its components, the example files left out, its folders."""
    from kernel import origin_files as of
    from kernel import project_origin as po

    found, mir = po.folders(project), po.mirror(project)
    trees = po.trees(found, mir)
    game = is_game(project)
    components: list[dict[str, Any]] = []
    examples: list[str] = []
    for label, tree in trees:
        for row in of.deploy_targets(tree, of.ci(tree, project.factory)):
            made, ex = _from_target(tree, label, row)
            components += made
            examples += [f"{label}: {p}" for p in ex]
        has_backend = any(c["kind"] == "multiplayer" for c in components)
        components += _network(tree, label, game, has_backend)
    return {"game": game, "here": bool(trees), "folders": len(found),
            "components": _merged(components)[:MAX_COMPONENTS], "examples": examples[:12]}


def _found_kept(project: Any) -> dict[str, Any]:
    """``_found``, kept a minute (a copy each time: the caller may change it)."""
    stamp = _stamp(project)
    with _lock:
        kept = _found_cache.get(project.pid)
    if not (kept and kept[1] == stamp and time.monotonic() - kept[0] < CACHE_S):
        kept = (time.monotonic(), stamp, _found(project))
        with _lock:
            _found_cache[project.pid] = kept
    return copy.deepcopy(kept[2])


def components(project: Any) -> list[dict[str, Any]]:
    """The components the project's own files declare (a container, services run together, a cloud host), read by
    rule and kept a minute; IT's check set reads its solution types from them (kernel/itops.py)."""
    return list(_found_kept(project)["components"])


def _read(project: Any) -> dict[str, Any]:
    from kernel import itops

    got = _found_kept(project)
    comps = got["components"]
    _covered(comps, *_measuring(project))
    _attach(comps, _findings(project))
    types = itops.types_of(project)
    return {"project": project.pid, **got, "types": sorted(types), "implied": implied_types(comps, types),
            "environments": _envs(comps), "concerns": concerns(project.pid, comps, types)}


def _envs(components: list[dict[str, Any]]) -> list[str]:
    return sorted({e for c in components for e in c["environments"]})


def implied_types(components: list[dict[str, Any]], types: Any) -> list[str]:
    """The solution types the components show the project runs and its IT check set is not built from yet."""
    have = set(types)
    return sorted({IMPLIES[c["kind"]] for c in components if c["kind"] in IMPLIES} - have)


def _concern(cid: str, said: str, impact: str, component: dict[str, Any] | None, **more: Any) -> dict[str, Any]:
    return {"id": cid, "said": said, "impact": impact, "component": component["id"] if component else None} | more


def concerns(pid: str, components: list[dict[str, Any]], types: Any) -> list[dict[str, Any]]:
    """What should change, most serious first: placeholders, unchecked components, findings inside them, no address."""
    out = []
    for c in components:
        if c["stub"]:
            out.append(_concern("stub", f"{c['label']}: the deploy step is a placeholder ({c['stub']['path']}:"
                                f"{c['stub']['line']}: \"{c['stub']['text']}\")", "nothing is really deployed by it",
                                c, tone="critical", href=f"#/p/{pid}/destinations"))
        for f in c["findings"][:3]:
            out.append(_concern("finding", f"{c['label']}: {f['title']} ({f['file']}:{f.get('line') or 1})",
                                f"{f.get('severity') or 'a'} {f.get('perspective') or ''} finding of "
                                f"{f['assessment']}".replace("  ", " "), c, tone="warning",
                                href=f"#/p/{pid}/assessment"))
    unchecked = [c for c in components if c["checked"]["state"] == "unchecked"]
    for c in unchecked:
        out.append(_concern("unchecked", f"{c['label']}: " + (f"its checks ({', '.join(c['checked']['on'])}) are on "
                            "but have not measured yet" if c["checked"]["on"] else "nothing checks it"),
                            "a failure there is found by people "
                            "first, not by Rihmasto", c, tone="warning", href=f"#/p/{pid}/itops"))
    envs = _envs(components)
    if envs and any(c["kind"] in ("cloud", "multiplayer", "workflow") for c in components):
        out.append(_concern("no_address", f"{plural(len(envs), 'environment')} declared ({', '.join(envs)}) with "
                            "no address "
                            "in its files", "nothing deployed can be probed until IT names where each runs", None,
                            tone="nm", href=f"#/p/{pid}/itops"))
    return out


def is_game(project: Any) -> bool:
    """A game: its work profile says so, or its IT check set was chosen or found to be one."""
    from kernel import itops

    if project.meta.get("profile") == "game":
        return True
    try:
        return "game" in itops.types_of(project, files=False)     # a game is never read from deploy files
    except (OSError, ValueError):
        return False


def _stamp(project: Any) -> tuple[float, ...]:
    out = []
    for name in ("itops.json", "checks.json", "checks/results.json", "parts.json", "adopted.json",
                 "assessments/index.json"):
        try:
            out.append(project.path(name).stat().st_mtime)
        except OSError:
            out.append(0.0)
    return tuple(out)


def read(project: Any, *, fresh: bool = False) -> dict[str, Any]:
    """What the project runs, where, whether it is checked, and what to change: kept a minute, or read again at once
    when its check set, checks, parts or assessments changed."""
    stamp = _stamp(project)
    with _lock:
        kept = _cache.get(project.pid)
    if kept and not fresh and kept[1] == stamp and time.monotonic() - kept[0] < CACHE_S:
        return kept[2]
    out = _read(project) | {"said": ""}
    out["said"] = said(out)
    with _lock:
        _cache[project.pid] = (time.monotonic(), stamp, out)
    return out


def said(r: dict[str, Any]) -> str:
    """One plain line: what it runs, how much of it is checked, and what to change first."""
    comps = [c for c in r["components"] if c["kind"] != "doc"]
    if not r["here"] and not r["folders"]:
        return "It has no code folder yet: nothing is deployed from it."
    if not r["here"]:
        return ("Its folders are not on this computer and Rihmasto keeps no copy of its code: what it runs cannot "
                "be read.")
    if not comps:
        return ("No deploy files, container or infrastructure code in its folders: it runs nowhere Rihmasto can see"
                + (f" ({plural(len(r['examples']), 'file')} in example or output folders left out)." if r["examples"]
                   else "."))
    checked = sum(1 for c in comps if c["checked"]["state"] == "checked")
    kinds = sorted({c["kind_said"].lower() for c in comps})
    envs = f" in {', '.join(r['environments'])}" if r["environments"] else ""
    first = r["concerns"][0]["said"] if r["concerns"] else "nothing to change"
    return (f"It runs {plural(len(comps), 'part')} ({', '.join(kinds)}){envs}; {checked} of {len(comps)} checked. "
            f"First: {first}.")


def clear_cache() -> None:
    with _lock:
        _cache.clear()
        _found_cache.clear()


__all__ = ["COVER", "clear_cache", "concerns", "implied_types", "is_game", "read", "said"]
