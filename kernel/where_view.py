"""Where a project lives, in one panel, and which project a folder is (FR-WHR1-AC-7). Read only.

``view(project)`` shapes kernel/project_origin.py ``resolve`` for the cockpit's "Where it lives" card, Ask Rihma and
the command line: each folder (on this computer, or the machine it is on), the origin's kind and slug, the default,
adopted and current branches, the machines, CI with its runners and where they run, the deploy targets, the agent
sessions by tool, and what Rihmasto cannot see, each said with its source; anything unread is "not read: why".

``which(factory, folder)`` finds the project a folder belongs to through the folder index, the most specific folder
first (``project_of``): its id, title, the project's folder it matched and how (the same folder or inside it); or
none, with the step: add it as a part or adopt it. It answers only for a folder the cockpit may read
(kernel/source_guard.py) and never lists the disk. This module does not change project_origin.py.
"""

from __future__ import annotations

from typing import Any

NOT_READ = "not read"


def _folder_row(f: dict[str, Any], here_name: str) -> dict[str, Any]:
    where = here_name if f.get("here") else (f.get("machine") or "not on this computer")
    return {"path": f["path"], "label": f["label"], "role": f["role"], "here": bool(f.get("here")),
            "machine": f.get("machine"), "where": where, "kind": f.get("kind"), "read_over": f.get("read_over")}


def _ci(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        runners = [{"labels": x.get("labels") or [], "hosted": x.get("hosted"), "machine": x.get("machine")}
                   for w in r.get("workflows") or [] for x in w.get("runners") or []]
        out.append({"label": r.get("label"), "folder": r.get("folder"), "files": [w.get("file") for w in
                                                                                     r.get("workflows") or []],
                    "runners": runners})
    return out


def _sessions(got: dict[str, Any] | None) -> dict[str, Any]:
    if not got:
        return {"claude_code": None, "cursor": None, "why": f"{NOT_READ}: sessions were not asked for"}
    out: dict[str, Any] = {}
    for tool in ("claude_code", "cursor"):
        t = got.get(tool) or {}
        out[tool] = {"count": len(t.get("found") or []), "why": t.get("why")}
    return out


def view(project: Any, *, sessions: bool = True) -> dict[str, Any]:
    """The 'Where it lives' panel of a project."""
    from kernel import project_origin

    try:
        r = project_origin.resolve(project, files=True, sessions=sessions)
    except (OSError, ValueError, KeyError) as exc:
        return {"project": project.pid, "measured": False, "why": f"{NOT_READ}: {type(exc).__name__}",
                "folders": [], "cannot_see": [f"where it lives could not be read ({type(exc).__name__})"]}
    m = r["machines"]
    here = m["this"]["machine"] or "this computer"
    org = r["origin"]
    br = r["branches"]
    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "measured": True,
            "said": r["said"], "folders": [_folder_row(f, here) for f in r["folders"]],
            "origin": {"kind": org.get("kind"), "url": org.get("url"), "slug": org.get("slug"),
                       "host": org.get("host"), "source": org.get("source") or NOT_READ},
            "branches": {"default": br.get("default"), "adopted": br.get("adopted"), "current": br.get("current"),
                         "source": br.get("source") or f"{NOT_READ}: no folder of it is on this computer"},
            "machines": {"this": m["this"], "on": m["on"]}, "ci": _ci(r["ci"]),
            "deploy": [{"label": d.get("label"), "folder": d.get("folder"), "file": d.get("file")}
                       for d in r["deploy"]],
            "sessions": _sessions(r.get("sessions")), "cannot_see": m["cannot_see"],
            "fixes": _fixes(project, org, m["cannot_see"])}


def _fixes(project: Any, org: dict[str, Any], cannot: list[str]) -> list[dict[str, str]]:
    out = []
    if org.get("kind") == "machine" and not org.get("registered"):
        out.append({"label": f"Register the machine {org.get('host')}", "route": "#/settings",
                    "control": "machine_add"})
    if any("self-hosted runner" in c for c in cannot):
        out.append({"label": "Label a machine for its runner", "route": "#/settings", "control": "machine_add"})
    if org.get("kind") in ("local", "none"):
        out.append({"label": "Add its folder as a part", "route": f"#/p/{project.pid}/overview", "control": "parts"})
    return out


def which(factory: Any, folder: str, persona: str = "developer") -> dict[str, Any]:
    """The project a folder belongs to, or none with the step; only for a folder the cockpit may read."""
    from pathlib import Path

    from kernel import project_origin, source_guard

    raw = str(folder or "").strip()
    if not raw:
        return {"folder": None, "pid": None, "why": "name a folder: ?folder=C:/work/orders (a folder the cockpit may "
                                                    "read)"}
    if any(ord(c) < 32 or ord(c) == 127 for c in raw):
        return {"folder": raw, "pid": None, "refused": True,
                "why": "refused: folder path may not contain control characters"}
    try:
        path = str(source_guard.check_folder(raw, persona, factory.home))
    except source_guard.SourceRefused as exc:
        return {"folder": raw, "pid": None, "refused": True, "why": str(exc)}
    except ValueError:
        try:
            why = source_guard._refused(Path(raw).expanduser().resolve(), factory.home)
        except (OSError, ValueError) as exc:
            return {"folder": raw, "pid": None, "refused": True, "why": f"refused: invalid folder path ({exc})"}
        if why:
            return {"folder": raw, "pid": None, "refused": True, "why": f"refused: {raw} {why}"}
        path = raw          # not on this computer: the index still knows its project's folders by name
    got = project_origin.project_of(factory, path)
    if got is None:
        return {"folder": path, "pid": None, "why": "no project claims this folder",
                "step": {"label": "Add it as a part of its project, or adopt it as a project", "route": "#/projects",
                         "control": "adopt_project"}}
    p = factory.project(got["pid"])
    return {"folder": path, "pid": got["pid"], "title": p.meta.get("title") or got["pid"], "matched": got["folder"],
            "role": got["role"], "label": got["label"], "match": got["match"],
            "route": f"#/p/{got['pid']}/overview"}
