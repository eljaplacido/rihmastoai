"""Where a project lives: its folders, its origin, the machines they are on, its CI, its deploy targets and the
agent sessions that worked in it (F3, FR-WHR1).

Every area asks the same questions about a project before it can measure anything: Health's CI check needs the
GitHub repository behind a local folder, Automations says where each run happens, the agent swarm finds the
sessions that worked in the project, Square knows whether issues can be read, Insights draws what runs where.
This one module answers them, by rule and by reading only:

- **folders**: the main source (the folder it was adopted or attached from), the working copy Rihmasto reads
  (kernel/wip.py), and every part (kernel/project_parts.py), each said with whether it is on this machine. The
  project's own mirror (``repo.git``) is read when the main folder is not here;
- **origin**: where the code comes from: the origin recorded at adoption, else the address it was adopted from,
  else the main folder's ``origin`` remote, else the mirror's ``upstream``; a local folder followed one step to
  its own origin. It is classified: ``github`` (with ``owner/name``), ``gitlab``, ``bitbucket``,
  ``azure_devops``, ``machine`` (an ssh host such as ``build-server:tools``, resolved to a machine in
  kernel/machines.py by its name, an alias or its ssh address), ``remote`` (another address), ``local`` (a folder
  with no remote) or ``none``;
- **branches**: the repository's default branch (the origin's HEAD), the branch adopted, and the current one;
- **machines**: this computer (and the registered machine it is, by its host name or an alias), the machine the
  origin is on, the machines self-hosted CI runners run on (by their labels), and what cannot be seen and why;
- **ci** and **deploy**: read from the files by kernel/origin_files.py;
- **sessions**: the Claude Code and Cursor session folders of the main folder and every part, matched by the cwd
  their sessions record (kernel/origin_sessions.py);
- **folder index**: any folder on this machine to the project it belongs to (the most specific folder wins), so a
  session or a hook started anywhere finds its project.

Git runs read-only (no fetch, no prompt, no optional locks) with a 5 second limit, and its answers are kept for
30 seconds; ``resolve`` reads each thing once per call. Nothing is written anywhere.
"""

from __future__ import annotations

import copy
import os
import re
import socket
import time
import urllib.parse
from pathlib import Path
from typing import Any

from kernel import (
    kept_answers,
    machines,
    origin_files,
    origin_sessions,
    project_parts,
    wip,
)
from kernel.local_agents import _norm
from kernel.material_git import git as _git_read

GIT_TIMEOUT = 5
CACHE_S = 30
SCP = re.compile(r"^(?:[\w.-]+@)?(?P<host>[A-Za-z0-9][\w.-]*):(?!//)(?P<path>[^\\]+)$")
DRIVE = re.compile(r"^[A-Za-z]:[\\/]")
HOSTS = {"github.com": "github", "gitlab.com": "gitlab", "bitbucket.org": "bitbucket", "dev.azure.com": "azure_devops",
         "ssh.dev.azure.com": "azure_devops"}
_cache: dict[tuple[str, ...], tuple[float, Any]] = {}
_RESOLVED = kept_answers.Kept("where each project lives", size=256)


def clear_cache() -> None:
    """Forget the git answers and the folder index kept for CACHE_S seconds, and every project resolved (a test, or
    after a change)."""
    _cache.clear()
    _RESOLVED.forget()


def _kept(key: tuple[str, ...], make: Any, fresh: bool = False) -> Any:
    now = time.monotonic()
    hit = _cache.get(key)
    if hit is None or fresh or now - hit[0] > CACHE_S:
        hit = (now, make())
        _cache[key] = hit
    return hit[1]


def _git(folder: Path | str, *args: str) -> str | None:
    """A read-only git answer in ``folder``, stripped; None when git fails, is missing or takes over 5 seconds."""
    def run() -> str | None:
        out = _git_read(Path(folder), *args, timeout=GIT_TIMEOUT)
        return out.strip() or None if out is not None else None
    return _kept(("git", os.path.normcase(str(folder)), *args), run)


# -- addresses ----------------------------------------------------------------------------------------------------

def is_address(text: str | None) -> bool:
    """Whether a source is a repository address (``https://…``, ``git@host:org/repo``, ``host:path``), not a folder."""
    t = str(text or "").strip()
    return bool(t) and not DRIVE.match(t) and ("://" in t and not t.lower().startswith("file://") or bool(SCP.match(t)))


def _host_path(url: str) -> tuple[str, str]:
    if "://" in url:
        parts = urllib.parse.urlsplit(url)
        return (parts.hostname or "").lower(), parts.path
    m = SCP.match(url)
    return (m.group("host").lower(), m.group("path")) if m else ("", "")


def _slug(path: str) -> str | None:
    bits = [b for b in path.strip("/").removesuffix(".git").split("/") if b]
    return "/".join(bits[:2]) if len(bits) >= 2 else None


def classify(url: str | None, rows: list[dict[str, Any]] | None = None, factory: Any = None) -> dict[str, Any]:
    """What an origin address is: a forge with ``owner/name``, a machine over ssh, another remote, a folder, none."""
    text = str(url or "").strip()
    if not text:
        return {"url": None, "kind": "none"}
    if not is_address(text):
        return {"url": text.removeprefix("file://"), "kind": "local"}
    host, path = _host_path(text)
    forge = HOSTS.get(host) or ("azure_devops" if host.endswith(".visualstudio.com") else None)
    if forge:
        return {"url": text, "kind": forge, "host": host, "slug": _slug(path)}
    m = machines.resolve(factory, host, rows=rows) if factory is not None or rows is not None else None
    ssh = "://" not in text or text.lower().startswith("ssh://")
    kind = "machine" if m or (ssh and "." not in host) else "remote"
    return {"url": text, "kind": kind, "host": host, "path": path.strip("/"),
            "machine": m["name"] if m else None, "registered": m is not None}


# -- folders ------------------------------------------------------------------------------------------------------

def _main_source(project: Any) -> str | None:
    meta = project.meta
    if meta.get("source_kind") == "attached":
        return (meta.get("attached") or {}).get("repo")
    adopted = project.read("adopted.json", {}) or {}
    src = adopted.get("source") if adopted.get("source_kind") in (None, "path", "folder") else None
    src = src or meta.get("upstream")
    return None if not src or is_address(src) else str(src)


def _folder(path: str, label: str, role: str, **more: Any) -> dict[str, Any]:
    here = Path(path).is_dir()
    kind = more.pop("kind", None) or (("git" if (Path(path) / ".git").exists() else "folder") if here else None)
    return {"path": path, "label": label, "role": role, "here": here, "kind": kind} | more


def folders(project: Any) -> list[dict[str, Any]]:
    """The project's folders, the main source first, then the working copy when it differs, then every part."""
    out: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(row: dict[str, Any]) -> None:
        key = _norm(row["path"])
        if key not in seen:
            seen.add(key)
            out.append(row)

    main = _main_source(project)
    copy = __import__("kernel.machine_copy", fromlist=["on_machine"]).on_machine(project)   # read over ssh (FR-MCH1)
    if copy:      # never by a stat: the same path may exist here too
        add({"path": copy["path"], "label": "main", "role": "main", "here": False, "kind": "git",
             "machine": copy["machine"], "read_over": "ssh"})
    if main:
        add(_folder(main, "main", "main"))
    wc, _ = wip.working_copy(project)
    if wc is not None:
        add(_folder(str(wc), "working copy", "working_copy"))
    for p in project_parts.parts(project):
        extra = {"machine": p["machine"]} if p.get("machine") else {}
        add(_folder(str(p["path"]), str(p.get("label") or Path(p["path"]).name), "part", kind=p.get("kind"), **extra))
    return out


def mirror(project: Any) -> dict[str, Any] | None:
    """The project's own mirror of its source and the revision its default branch is at, or None."""
    bare = project.path("repo.git")
    if not bare.is_dir():
        return None
    adopted = project.read("adopted.json", {}) or {}
    refs = ([f"refs/remotes/upstream/{adopted['default_branch']}"] if adopted.get("default_branch") else [])
    if adopted.get("baseline"):
        refs.append(adopted["baseline"])
    refs.append("HEAD")
    has_up = (bare / "config").is_file() and 'remote "upstream"' in (bare / "config").read_text(encoding="utf-8", errors="ignore")
    for ref in refs:
        if ref and (rev := _git(bare, "rev-parse", "--verify", "-q", f"{ref}^{{commit}}")):
            return {"path": str(bare), "rev": rev,
                    "upstream": _git(bare, "config", "--get", "remote.upstream.url") if has_up else None}
    return {"path": str(bare), "rev": None, "upstream": None}


# -- origin and branches --------------------------------------------------------------------------------------------

def _followed(url: str | None) -> tuple[str | None, str | None]:
    """A local folder's own origin (one step), so a folder cloned from GitHub says GitHub; else the url itself."""
    if url and not is_address(url) and Path(url.removeprefix("file://")).is_dir():
        further = _git(url.removeprefix("file://"), "config", "--get", "remote.origin.url")
        if further:
            return further, url.removeprefix("file://")
    return url, None


def _candidates(project: Any, main: dict[str, Any] | None, mir: dict[str, Any] | None) -> list[tuple[str, str]]:
    adopted = project.read("adopted.json", {}) or {}
    out = [(adopted.get("origin"), "the origin recorded when it was adopted"),
           (adopted.get("source") if adopted.get("source_kind") == "url" else None, "the address it was adopted from"),
           (_git(main["path"], "config", "--get", "remote.origin.url") if main and main["here"] else None,
            f"the origin of its folder {main['path'] if main else ''}"),
           ((mir or {}).get("upstream"), "the upstream of Rihmasto's mirror of it")]
    return [(str(u), why) for u, why in out if u]


def origin(project: Any, *, rows: list[dict[str, Any]] | None = None,
           found: list[dict[str, Any]] | None = None, mir: dict[str, Any] | None = None) -> dict[str, Any]:
    """Where the project's code comes from, classified, with the record it was read from. Asked with nothing
    already read, it is kept as ``resolve`` is (Health's CI, the Square's issues and Connections all ask)."""
    if rows is None and found is None and mir is None:
        got = _RESOLVED.get((str(project.factory.home), project.pid, "origin"), kept_answers.project_mark(project),
                            lambda: _origin(project, None, None, None))
        return dict(got.value)
    return _origin(project, rows, found, mir)


def _origin(project: Any, rows: list[dict[str, Any]] | None, found: list[dict[str, Any]] | None,
            mir: dict[str, Any] | None) -> dict[str, Any]:
    rows = machines.listed(project.factory) if rows is None else rows
    found = folders(project) if found is None else found
    main = next((f for f in found if f["role"] in ("main", "working_copy")), None)
    for url, why in _candidates(project, main, mir if mir is not None else mirror(project)):
        followed, via = _followed(url)
        out = classify(followed, rows, project.factory) | {"source": why}
        return out | ({"via": via} if via else {})
    if main:
        return classify(main["path"]) | {"source": f"its folder {main['path']} has no remote"}
    return {"url": None, "kind": "none", "source": "no folder or address was recorded for it"}


def branches(project: Any, main: dict[str, Any] | None) -> dict[str, Any]:
    """The default branch (the origin's HEAD), the branch adopted and the current branch, each when known."""
    adopted = (project.read("adopted.json", {}) or {}).get("default_branch")
    here = main["path"] if main and main["here"] and main["kind"] == "git" else None
    head = _git(here, "symbolic-ref", "--short", "refs/remotes/origin/HEAD") if here else None
    current = _git(here, "rev-parse", "--abbrev-ref", "HEAD") if here else None
    default = head.split("/", 1)[1] if head and "/" in head else None
    source = "the origin's HEAD in its folder" if default else "the branch it was adopted from" if adopted else None
    return {"default": default or adopted, "source": source, "adopted": adopted,
            "current": None if current == "HEAD" else current}


# -- machines -------------------------------------------------------------------------------------------------------

def this_machine(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """This computer: its host name and the registered machine it is (by name or alias), if any."""
    host = socket.gethostname().split(".")[0].lower()
    m = next((r for r in rows if host in (r["name"], *(r.get("aliases") or []))), None)
    return {"host": host, "machine": m["name"] if m else None}


def _where(found: list[dict[str, Any]], org: dict[str, Any], ci: list[dict[str, Any]],
           here: dict[str, Any]) -> dict[str, Any]:
    on: dict[str, list[str]] = {}
    cannot: list[str] = []
    name = here["machine"] or "this computer"
    for f in found:
        if f["here"]:
            on.setdefault(name, []).append(f"{f['label']} folder")
        elif f.get("read_over"):
            on.setdefault(f["machine"], []).append(f"{f['label']} folder, read over {f['read_over']}")
        else:
            cannot.append(f"its {f['label']} folder {f['path']} is not on this computer"
                          + (f" (it is on {f['machine']})" if f.get("machine") else ""))
    if org.get("kind") == "machine":
        on.setdefault(org.get("machine") or org["host"], []).append("origin")
        if not org.get("registered"):
            cannot.append(f"its origin is on {org['host']} over ssh, which is not in your machines list: add the "
                          f"machine {org['host']} (Settings, Machines) so Rihmasto can test and reach it")
    for row in ci:
        for w in row.get("workflows") or []:
            for r in w["runners"]:
                if r["hosted"] == "self-hosted":
                    _runner_place(r, w, on, cannot)
    return {"this": here, "on": on, "cannot_see": cannot}


def _runner_place(r: dict[str, Any], w: dict[str, Any], on: dict[str, list[str]], cannot: list[str]) -> None:
    if r["machine"]:
        on.setdefault(r["machine"], []).append(f"CI {w['file']}")
        return
    named = [x for x in r["labels"] if x not in machines.GENERIC_LABELS]
    cannot.append(f"CI {w['file']} runs on a self-hosted runner ({', '.join(r['labels'])}) that no machine is "
                  + (f"labelled for: give a machine the label {named[0]}" if named else "labelled for"))


# -- files and sessions per source ---------------------------------------------------------------------------------

def trees(found: list[dict[str, Any]], mir: dict[str, Any] | None) -> list[tuple[str, origin_files.Tree]]:
    """Each source's files: the folders on this machine, or the mirror when the main folder is not here."""
    out = [(f["label"], origin_files.Tree(Path(f["path"]))) for f in found if f["here"]]
    has_main = any(f["here"] and f["role"] in ("main", "working_copy") for f in found)
    if not has_main and mir and mir.get("rev"):
        out.insert(0, ("main (mirror)", origin_files.Tree(Path(mir["path"]), rev=mir["rev"])))
    return out


def delivery(project: Any, found: list[dict[str, Any]], mir: dict[str, Any] | None) -> dict[str, Any]:
    """The CI providers and the deploy targets every source declares, each row naming its source."""
    ci: list[dict[str, Any]] = []
    deploy: list[dict[str, Any]] = []
    for label, tree in trees(found, mir):
        rows = origin_files.ci(tree, project.factory)
        ci.extend(r | {"folder": label} for r in rows)
        deploy.extend(t | {"folder": label} for t in origin_files.deploy_targets(tree, rows))
    return {"ci": ci, "deploy": deploy}


def resolve(project: Any, *, home: Path | None = None, appdata: Path | None = None,
            files: bool = True, sessions: bool = True) -> dict[str, Any]:
    """Everything above for one project, each thing read once. Without its sessions it is kept while the project's
    records, its folders' commits and the home's settings stand (kernel/kept_answers.py, FR-PRF1): Connections, the
    scorecard, Governance and the fixes all ask, and walking a folder of sixty thousand files took seconds."""
    if sessions or home is not None or appdata is not None:
        return _resolve(project, home=home, appdata=appdata, files=files, sessions=sessions)
    key = (str(project.factory.home), project.pid, files)
    got = _RESOLVED.get(key, kept_answers.project_mark(project),
                        lambda: _resolve(project, home=None, appdata=None, files=files, sessions=False))
    return copy.deepcopy(got.value)


def _resolve(project: Any, *, home: Path | None, appdata: Path | None, files: bool, sessions: bool) -> dict[str, Any]:
    rows = machines.listed(project.factory)
    found, mir = folders(project), mirror(project)
    org = origin(project, rows=rows, found=found, mir=mir)
    main = next((f for f in found if f["role"] in ("main", "working_copy")), None)
    made = delivery(project, found, mir) if files else {"ci": [], "deploy": []}
    out = {"project": project.pid, "folders": found, "mirror": mir, "origin": org, "branches": branches(project, main),
           "ci": made["ci"], "deploy": made["deploy"], "machines": _where(found, org, made["ci"], this_machine(rows))}
    if sessions:
        out["sessions"] = origin_sessions.sessions([{"path": f["path"], "label": f["label"]} for f in found],
                                                   home=home, appdata=appdata)
    out["said"] = said(out)
    return out


def said(r: dict[str, Any]) -> str:
    """One plain line: where it comes from, where its folders are, its CI and its deploy targets."""
    org = r["origin"]
    where = {"github": f"GitHub {org.get('slug')}", "machine": f"{org.get('host')} over ssh",
             "local": "a folder with no remote", "none": "nowhere recorded"}.get(org["kind"], org.get("url") or "")
    here = sum(1 for f in r["folders"] if f["here"])
    ci = ", ".join(sorted({c["label"] for c in r["ci"]})) or "no CI files"
    deploy = ", ".join(sorted({d["label"] for d in r["deploy"]})) or "no deploy files"
    nf = len(r["folders"])
    return (f"Origin: {where}. {here} of {nf} {'folder' if nf == 1 else 'folders'} on this computer. CI: {ci}. "
            f"Deploy: {deploy}.")


def github_repo(project: Any) -> dict[str, Any]:
    """The GitHub ``owner/name`` behind the project, or why there is none (Health's CI and Square's issues)."""
    org = origin(project)
    if org["kind"] == "github" and org.get("slug"):
        return {"slug": org["slug"], "url": org["url"], "source": org["source"]}
    why = {"machine": f"its origin {org.get('url')} is on {org.get('host')} over ssh, not GitHub: name the GitHub "
                      "repository (owner/name) if it has one",
           "local": f"its origin is a folder with no remote ({org.get('url')})",
           "none": "no folder or address was recorded for it"}.get(org["kind"], f"its origin {org.get('url')} is "
                                                                            f"not on GitHub")
    return {"slug": None, "url": org.get("url"), "source": org.get("source"), "why": why}


# -- folder to project ------------------------------------------------------------------------------------------------

def folder_index(factory: Any, *, fresh: bool = False) -> list[dict[str, Any]]:
    """Every project's folders, the most specific first, so a part inside another project's folder wins."""
    def build() -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for p in factory.projects():
            try:
                rows.extend({"norm": _norm(f["path"]), "path": f["path"], "pid": p.pid, "role": f["role"],
                             "label": f["label"]} for f in folders(p) if not f.get("read_over"))
            except (OSError, ValueError, KeyError):
                continue
        return sorted(rows, key=lambda r: len(r["norm"]), reverse=True)
    return _kept(("index", str(factory.home)), build, fresh)


def project_of(factory: Any, path: str | Path, *, index: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """The project a folder belongs to (it is one of the project's folders, or inside one), or None."""
    want = _norm(path)
    for r in folder_index(factory) if index is None else index:
        how = origin_sessions.relation(want, r["norm"])
        if how in ("same", "inside"):
            return {"pid": r["pid"], "folder": r["path"], "role": r["role"], "label": r["label"], "match": how}
    return None


__all__ = ["branches", "classify", "clear_cache", "delivery", "folder_index", "folders", "github_repo",
           "is_address", "mirror", "origin", "project_of", "resolve", "said", "this_machine", "trees"]
