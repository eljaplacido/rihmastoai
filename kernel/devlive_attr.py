"""Which project a development session belongs to, said with how it matched (FR-DEV3).

The first rule that answers wins, and each says ``matched_by``:

1. the relay token is for exactly one project ("its relay token is shop's");
2. the session's folder is one of the project's folders on that machine, or inside one (the most specific wins):
   on this computer kernel/project_origin.py ``folder_index``; on another machine the folders a person mapped, the
   parts that name that machine and the origin on it (kernel/devlive_reading.py ``remote_folders``);
3. the folder is the one above a project folder and the session touched files under it ("parent folder, n files
   under <label>");
4. the working copy's git remote is the project's origin ("its repository's origin");
5. the tool named the project (``where.project``) and the token's scope holds it ("the tool named it").

Otherwise the session is not attributed: it is kept and listed under Not attributed yet, never guessed.
"""

from __future__ import annotations

import re
import time
from typing import Any

from kernel import origin_sessions

CACHE_S = 30
HOME = re.compile(r"^(?:/home/[^/]+|/Users/[^/]+|/root|[a-z]:/users/[^/]+)", re.IGNORECASE)
_cache: dict[tuple[str, str], tuple[float, list[dict[str, Any]]]] = {}


def clear_cache() -> None:
    _cache.clear()


def norm(path: Any) -> str:
    """A folder as compared on any machine: forward slashes, no trailing slash, a drive folder in lower case."""
    raw = str(path or "").replace("\\", "/").rstrip("/")
    return raw.lower() if re.match(r"[A-Za-z]:/", raw) else raw


def _expand(folder: str, cwd: str) -> str:
    """``~/x`` read against a session folder's own home (``/home/me/x``), else as written."""
    if not folder.startswith("~/"):
        return folder
    home = HOME.match(cwd)
    return norm((home.group(0) if home else "~") + folder[1:])


def _remote_rows(factory: Any, machine: str) -> list[dict[str, Any]]:
    from kernel import devlive_reading

    rows = []
    for p in factory.projects():
        try:
            found = devlive_reading.remote_folders(p)
        except (OSError, ValueError, KeyError):
            continue
        rows += [{"norm": norm(f["path"]), "path": f["path"], "pid": p.pid, "role": f["role"], "label": f["label"],
                  "how": f["how"]} for f in found if f["machine"] == machine]
    return rows


def index(factory: Any, machine: str, *, here: bool) -> list[dict[str, Any]]:
    """A machine's project folders, the most specific first (kept ``CACHE_S`` seconds)."""
    key = (str(factory.home), f"{'here:' if here else ''}{machine}")
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < CACHE_S:
        return hit[1]
    if here:
        from kernel import project_origin

        rows = [r | {"norm": norm(r["path"]), "how": "its folder"} for r in project_origin.folder_index(factory)]
    else:
        rows = _remote_rows(factory, machine)
    rows.sort(key=lambda r: len(r["norm"]), reverse=True)
    _cache[key] = (time.monotonic(), rows)
    return rows


def _slug(url: Any) -> str | None:
    """``host/owner/name`` of a git address, lower case, without credentials or ``.git``."""
    text = str(url or "").strip()
    m = re.match(r"(?:[a-z+]+://)?(?:[^@/]+@)?([^/:]+)[:/](.+?)(?:\.git)?/?\Z", text, re.IGNORECASE)
    return f"{m.group(1)}/{m.group(2)}".lower() if m else None


def origins(factory: Any) -> dict[str, str]:
    """Each project's origin as a slug, for rule 4."""
    from kernel import project_origin

    out: dict[str, str] = {}
    for p in factory.projects():
        try:
            slug = _slug(project_origin.origin(p).get("url"))
        except (OSError, ValueError, KeyError):
            slug = None
        if slug:
            out[slug] = p.pid
    return out


def _by_folder(cwd: str, files: list[str], rows: list[dict[str, Any]], machine: str) -> dict[str, Any] | None:
    for r in rows:
        how = origin_sessions.relation(cwd, _expand(r["norm"], cwd))
        if how in ("same", "inside"):
            word = "its folder" if how == "same" else "a folder inside"
            return {"pid": r["pid"], "match": how, "folder": r["label"], "folder_path": r["path"],
                    "matched_by": f"{word} {r['label']} on {machine}"}
    for r in rows:
        full = _expand(r["norm"], cwd)        # ``~/src/shop`` read against the session's home
        if origin_sessions.relation(cwd, full) == "parent":
            under = full[len(cwd) + 1:]
            n = sum(1 for f in files if norm(f).startswith(under + "/"))
            if n:
                return {"pid": r["pid"], "match": "parent", "folder": r["label"], "folder_path": r["path"],
                        "matched_by": f"parent folder, {n} file{'s' if n != 1 else ''} under {r['label']}"}
    return None


def attribute(factory: Any, rec: dict[str, Any], *, rows: list[dict[str, Any]], known: dict[str, str],
              remote: str | None = None, scope: list[str] | None = None) -> dict[str, Any]:
    """The project of one session (``rec``: a folded row or a record), or ``{"pid": None}``. A project outside the
    token's scope is never the answer, whichever rule found it (the intake refuses those events the same way)."""
    pids = {p.pid for p in factory.projects()}
    scope = scope if scope is not None else list(rec.get("scope") or [])
    if len(scope) == 1 and scope[0] in pids:
        return {"pid": scope[0], "match": "token", "matched_by": f"its relay token is {scope[0]}'s"}
    found = _found(rec, rows=rows, known=known, remote=remote) or _by_hint(rec.get("hint"), pids, scope)
    if found.get("pid") and scope and "*" not in scope and found["pid"] not in scope:
        return {"pid": None, "why": "outside its token's projects"}
    return found


def _found(rec: dict[str, Any], *, rows: list[dict[str, Any]], known: dict[str, str],
           remote: str | None) -> dict[str, Any] | None:
    """Rules 2 to 4: the folder, the folder above, the repository's origin."""
    cwd = norm(rec.get("cwd"))
    found = _by_folder(cwd, list(rec.get("files_touched") or rec.get("files") or []), rows,
                       str(rec.get("machine"))) if cwd else None
    slug = _slug(remote)
    if not found and slug and slug in known:
        found = {"pid": known[slug], "match": "origin", "matched_by": "its repository's origin"}
    return found


def _by_hint(hint: Any, pids: set[str], scope: list[str]) -> dict[str, Any]:
    if hint in pids and (not scope or "*" in scope or hint in scope):
        return {"pid": hint, "match": "hint", "matched_by": "the tool named it"}
    return {"pid": None}


def suggestions(factory: Any, cwd: str, remote: str | None = None) -> list[str]:
    """Projects an unattributed folder may be: by its base name against ids and titles, then by its git remote."""
    base = norm(cwd).rsplit("/", 1)[-1].lower()
    out = []
    for p in factory.projects():
        title = str(p.meta.get("title") or "").lower()
        if base and (base == p.pid.split("-")[0] or base in title.replace(" ", "-") or base == title):
            out.append(p.pid)
    slug = _slug(remote)
    known = origins(factory) if slug else {}
    if slug in known and known[slug] not in out:
        out.insert(0, known[slug])
    return out[:5]


__all__ = ["attribute", "clear_cache", "index", "norm", "origins", "suggestions"]
