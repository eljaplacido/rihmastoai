"""Which machines' development Rihmasto reads, and a project's folders on other machines (FR-DEV3).

- **Reading on a machine** (platform-wide, ``_factory/devlive/reading.json``): whether Rihmasto pulls a registered
  ssh machine's development over the person's own ssh, which harnesses, whether a prompt's summary is kept
  (``words``), whose work it is (``whose``: the person every pulled event is for) and the interpreter there (a key
  of ``INTERPRETERS``, never free text). Turning it on or off is the developer's or IT's working alone, IT's in a team
  (``machines.editors``), signed, recorded as ``dev_reading_set`` without any address.
- **A project's folders on other machines** (``projects/<pid>/dev_folders.json``): a person says "this folder on
  that machine is this project" (developer or IT, signed, ``dev_folder_mapped`` with the folder's base name only),
  joined by ``remote_folders`` with the project's parts and origin that name a machine.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import devlive_store, machines
from kernel.canon import DecisionRefused
from kernel.people import is_person

FILE = "devlive/reading.json"
FOLDERS = "dev_folders.json"
WORDS = ("summary", "none")
HARNESSES = ("claude-code", "codex", "ide")
INTERPRETERS = ("python3", "python", "py")        # py: the Windows launcher, as "py -3"
MAPPERS = ("developer", "it")
SET, MAPPED, UNMAPPED = "dev_reading_set", "dev_folder_mapped", "dev_folder_unmapped"
REMOTE_PATH = re.compile(r"(?:/|~/|[A-Za-z]:[\\/])[^\x00-\x1f\x7f]{0,398}\Z")


def _doc(factory: Any) -> dict[str, Any]:
    from kernel.store import read_json

    own = devlive_store.own(factory, False)
    doc = read_json(own.path(FILE), {}) if own is not None else {}
    return doc if isinstance(doc, dict) else {}


def reading_of(factory: Any, machine: str) -> dict[str, Any]:
    """A machine's reading: ``{on, harnesses, words, whose, interpreter, by, persona, at}``; ``{on: False}`` unset."""
    row = _doc(factory).get(str(machine or "").lower())
    return row if isinstance(row, dict) else {"on": False}


def every(factory: Any) -> dict[str, dict[str, Any]]:
    return {k: v for k, v in _doc(factory).items() if isinstance(v, dict)}


def default_interpreter(system: str | None) -> str:
    return "python" if system == "windows" else "python3"


def _signed(factory: Any, person: str, persona: str, allowed: tuple[str, ...], what: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"{what} is signed by a named person")
    if persona not in allowed:
        raise DecisionRefused(f"{what} is for {' or '.join(allowed)}, not {persona}"
                              + (": in a team, IT turns reading on" if allowed == ("it",) else ""))


def _choices(harnesses: Any, words: str, interpreter: Any, system: str | None) -> tuple[list[str], str, str]:
    picked = [h for h in (harnesses or HARNESSES) if h in HARNESSES]
    if harnesses and len(picked) != len(list(harnesses)):
        raise ValueError(f"harnesses are some of {', '.join(HARNESSES)}")
    if words not in WORDS:
        raise ValueError("words is summary (keep a prompt's 140 redacted characters) or none")
    chosen = interpreter or default_interpreter(system)
    if chosen not in INTERPRETERS:
        raise ValueError(f"the interpreter there is one of {', '.join(INTERPRETERS)}")
    return picked, words, chosen


def set_reading(factory: Any, machine: str, *, on: bool, person: str, persona: str, harnesses: Any = None,
                words: str = "summary", whose: str | None = None, interpreter: str | None = None) -> dict[str, Any]:
    """Turn reading a machine's development on or off. On only for an ssh machine; signed; recorded."""
    from kernel.store import updating_json

    _signed(factory, person, persona, machines.editors(factory), "turning reading on or off")
    m = machines.get(factory, machine)
    if m is None:
        raise DecisionRefused(f"there is no machine {machine!r}: add it in Settings, Machines first")
    if on and m.get("reach") != "ssh":
        raise DecisionRefused(f"{m['name']} is not reached over ssh: set up the relay there, or import a reading")
    picked, kept_words, chosen = _choices(harnesses, words, interpreter, m.get("os"))
    if whose is not None and not is_person(whose):
        raise ValueError("whose is a person's name")
    row = {"on": bool(on), "harnesses": picked, "words": kept_words, "whose": whose or person,
           "interpreter": chosen, "by": person, "persona": persona, "at": factory.clock.stamp()}
    with updating_json(devlive_store.own(factory, True).path(FILE), {}) as doc:
        doc[m["name"]] = row
    devlive_store.own(factory, True).log(SET, {"machine": m["name"], "on": row["on"], "harnesses": picked,
                                               "words": kept_words, "whose": row["whose"], "person": person,
                                               "persona": persona})
    said = (f"Rihmasto reads development on {m['name']} now: Read now, and every five minutes in the background."
            if on else f"Rihmasto no longer reads development on {m['name']}; what it read stays until forgotten.")
    return {"machine": m["name"], "reading": row, "said": said}


def _path(text: Any) -> str:
    raw = str(text or "").strip().replace("\\", "/")
    if not REMOTE_PATH.match(raw):
        raise ValueError("the folder is an absolute path on that machine (/srv/shop, ~/src/shop, C:/work/shop), "
                         "at most 400 characters")
    return raw.rstrip("/") or "/"


def folders_of(project: Any) -> list[dict[str, Any]]:
    doc = project.read(FOLDERS, None)
    rows = doc.get("folders") if isinstance(doc, dict) else None
    return [r for r in rows or [] if isinstance(r, dict) and r.get("machine") and r.get("path")]


def _base(path: str) -> str:
    return path.rstrip("/").rsplit("/", 1)[-1] or path


def map_folder(project: Any, *, machine: str, path: str, person: str, persona: str,
               remove: bool = False) -> dict[str, Any]:
    """Say a folder on a machine is this project's (or no longer is). Developer or IT, signed, recorded with the
    folder's base name only."""
    from kernel.store import updating_json

    _signed(project.factory, person, persona, MAPPERS, "a project's folder on another machine")
    name = str(machine or "").strip().lower()
    if not machines.NAME.match(name):
        raise ValueError("name the machine the folder is on")
    folder = _path(path)
    with updating_json(project.path(FOLDERS), {"folders": []}) as doc:
        rows = [r for r in doc.setdefault("folders", []) if not (r.get("machine") == name and r.get("path") == folder)]
        if not remove:
            rows.append({"machine": name, "path": folder, "by": person, "persona": persona,
                         "at": project.factory.clock.stamp()})
        doc["folders"] = rows
    from kernel import devlive_attr
    devlive_attr.clear_cache()     # the folders' index is kept 30 s: the page shows this mapping at once, not then
    project.log(UNMAPPED if remove else MAPPED, {"machine": name, "folder": _base(folder), "person": person,
                                                 "persona": persona})
    title = project.meta.get("title") or project.pid
    said = (f"{_base(folder)} on {name} is no longer {title}'s." if remove else
            f"{_base(folder)} on {name} is {title}'s: its sessions there, and every later one, are this project's.")
    return {"project": project.pid, "machine": name, "path": folder, "removed": remove, "said": said}


def remote_folders(project: Any) -> list[dict[str, Any]]:
    """The project's folders on other machines: those a person mapped, the parts that name a machine and the origin
    when it is on a machine. ``{machine, path, role, label, how}``."""
    from kernel import project_origin

    out = [{"machine": r["machine"], "path": r["path"], "role": "mapped", "label": _base(r["path"]),
            "how": f"mapped by {r.get('by')}"} for r in folders_of(project)]
    try:
        for f in project_origin.folders(project):
            if f.get("machine"):
                out.append({"machine": f["machine"], "path": str(f["path"]).replace("\\", "/"), "role": f["role"],
                            "label": f["label"], "how": "a part on that machine"})
        org = project_origin.origin(project)
    except (OSError, ValueError, KeyError):
        org = {}
    if org.get("kind") == "machine" and org.get("machine") and org.get("path"):
        path, url = str(org["path"]), str(org.get("url") or "")
        whole = f":/{path}" in url or url.lower().startswith("ssh://")     # host:/abs and ssh://host/abs
        out.append({"machine": org["machine"], "path": path if path.startswith(("/", "~")) else
                    (f"/{path}" if whole else f"~/{path}"),
                    "role": "origin", "label": _base(path), "how": "its origin on that machine"})
    return out


__all__ = ["HARNESSES", "INTERPRETERS", "WORDS", "every", "folders_of", "map_folder", "reading_of",
           "remote_folders", "set_reading"]
