"""A demo home stays self-contained when the cockpit opens it (FR-AOP3).

`rihmasto demo` builds a throwaway home with no model keys, no network and no Gnomon. Opening the cockpit on it
must not reach the machine's own state: by default the cockpit prepares the analyst lane under ``~/gf-lanes`` and
asks real Gnomon, which on a demo would touch the person's real lanes and send demo questions to a real model.

On a demo home (its ``demo.json`` marker) the cockpit therefore uses the home's own lanes (``<home>/lanes``, set as
``GF_LANES`` for this process, whatever it was), and the assistant answers from the cockpit map and Rihma's rules
unless the person asks for Gnomon with ``--assistant gnomon`` (in the demo's own lanes then).

``is_demo`` is the one rule every reader uses (the cockpit's start, the lanes, Connections, Data and context, and
``rihmasto demo``, which replaces an earlier demo home only by it): a home is a demo when it has the marker and
holds only projects the marker lists (an archived project is not listed, as ``Factory.projects`` leaves it out). A
home that began as a demo and now holds projects of its own is a real home that carries a stray marker; the cockpit
says so at its start, and a person retires the marker with ``rihmasto --home <home> demo retire`` or Retire the
marker on Data and context (renamed to ``demo.retired.json``, never deleted; signed and recorded in Rihma's own
ledger).
"""

from __future__ import annotations

import argparse
import json
import os
from collections.abc import Callable, Iterable, MutableMapping
from pathlib import Path
from typing import Any

MARKER = "demo.json"     # kernel/demo.py DEMO_MARKER
RETIRED = "demo.retired.json"
LANES_ENV = "GF_LANES"   # kernel/lanes.py LANES_ENV
RETIRERS = ("it", "operations", "developer")


def _listed(marker: Path) -> set[str] | None:
    """The project ids the marker says the demo built; None when it lists none (or cannot be read)."""
    try:
        doc = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    listed = doc.get("projects") if isinstance(doc, dict) else None
    return {str(v) for v in listed.values()} if isinstance(listed, dict) else None


def _active(meta: Path) -> bool:
    """A project folder that counts: its project.json is there and does not mark it archived (as
    ``Factory.projects`` leaves an archived one out, so both forms of the rule agree)."""
    try:
        doc = json.loads(meta.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False
    except (OSError, ValueError):
        return True      # there but unreadable: counted, so a home is never taken for a demo on a bad read
    return not (isinstance(doc, dict) and doc.get("archived"))


def _project_ids(home: Path) -> set[str]:
    """The home's project folders (each with a project.json, not archived), when no factory lists them."""
    folder = home / "projects"
    try:
        return {p.name for p in folder.iterdir() if _active(p / "project.json")}
    except OSError:
        return set()


def is_demo(home: str | Path, projects: Iterable[str] | None = None) -> bool:
    """A demo home: the marker is there and every project (but Rihma's own, ``_``) is one it lists. A marker that
    lists nothing cannot tell a demo from a real home, so the home stays a demo. ``projects`` are the home's
    project ids when they are at hand (``factory.projects()``), else its project folders are read."""
    marker = Path(home) / MARKER
    if not marker.is_file():
        return False
    built = _listed(marker)
    if built is None:
        return True
    mine = _project_ids(Path(home)) if projects is None else set(projects)
    return {p for p in mine if not p.startswith("_")} <= built


def of(factory: Any) -> bool:
    """``is_demo`` for a factory, from the projects it lists (an archived one is not among them)."""
    if factory is None:
        return False
    try:
        ids: list[str] | None = [p.pid for p in factory.projects()]
    except (OSError, ValueError):
        ids = None
    return is_demo(factory.home, ids)


def stray(home: str | Path, projects: Iterable[str] | None = None) -> bool:
    """A real home that still carries the demo marker."""
    return (Path(home) / MARKER).is_file() and not is_demo(home, projects)


def retire_command(home: str | Path) -> str:
    return f"rihmasto --home {home} demo retire --person <your name> --persona it"


def stray_note(home: str | Path) -> str:
    return (f"This home holds projects of its own but still carries a stray demo marker ({MARKER}): it runs as a "
            f"real home. Retire it with `{retire_command(home)}` (or Retire the marker on Data and context).")


def contain(factory: Any, choice: str | None,
            environ: MutableMapping[str, str] | None = None) -> tuple[str | None, list[str]]:
    """The assistant choice to use and what to say, with the demo's lanes set; nothing changes for a real home (one
    with a stray marker is told how to retire it)."""
    env = os.environ if environ is None else environ
    if not of(factory):
        return choice, ([stray_note(factory.home)] if (Path(factory.home) / MARKER).is_file() else [])
    lanes = Path(factory.home) / "lanes"
    env[LANES_ENV] = str(lanes)
    notes = [f"This is a demo home: it keeps its own lanes ({lanes}) and touches none of this machine's."]
    if choice is None:
        choice = "map"
        notes.append("On a demo home the assistant answers from the cockpit map and Rihma's rules; start the cockpit "
                     "with --assistant gnomon to ask Gnomon instead (in the demo's own lanes).")
    return choice, notes


def defaults(factory: Any, choice: str | None, environ: MutableMapping[str, str]) -> tuple[str | None, list[str]]:
    """A demo home keeps to itself unless asked otherwise: Ask Rihma answers from the map, and its lanes and
    Console working copies live in the home unless ``GF_LANES`` is set already. Returns the choice and what was
    said; a real home (a stray marker too) is unchanged."""
    if not of(factory):
        return choice, []
    said = []
    if choice is None:
        choice = "map"
        said.append("A demo home: the assistant answers from the cockpit map (--assistant gnomon to ask Gnomon).")
    if not environ.get(LANES_ENV):
        environ[LANES_ENV] = str(Path(factory.home) / "lanes")
        said.append(f"A demo home: its lanes and Console working copies are in {environ[LANES_ENV]} "
                    f"(set {LANES_ENV} to use others).")
    return choice, said


def retire(factory: Any, *, person: str | None, persona: str | None) -> dict[str, Any]:
    """Retire a stray demo marker: ``demo.json`` is renamed ``demo.retired.json`` (never deleted), signed and
    recorded in Rihma's own ledger. Refused for a home that is still a demo, or has no marker."""
    from kernel.canon import DecisionRefused
    from kernel.learn import factory_project
    from kernel.people import is_person

    if not is_person(person):
        raise DecisionRefused(f"refused: {person!r} is not a person; retiring the demo marker is signed by a person")
    if persona not in RETIRERS:
        raise DecisionRefused(f"refused: the demo marker is retired by the {', '.join(RETIRERS)} persona, "
                              f"not {persona}")
    home = Path(factory.home)
    marker = home / MARKER
    if not marker.is_file():
        raise FileNotFoundError(f"no demo marker in {home}: nothing to retire")
    if of(factory):
        raise DecisionRefused(f"refused: {home} is still a demo (it holds only what the demo built): its marker "
                              "keeps it apart from this machine's lanes and models")
    retired = home / RETIRED
    marker.replace(retired)
    factory_project(factory).log("demo_marker_retired", {"marker": MARKER, "kept_as": RETIRED, "person": person,
                                                         "persona": persona})
    return {"retired": str(retired), "home": str(home), "person": person, "persona": persona}


def add_parsers(demo: argparse.ArgumentParser) -> None:
    """``rihmasto --home <home> demo retire --person P --persona it``: the ``demo`` command builds a demo when it
    names nothing more. --person and --persona are there only when given, so building a demo is signed as before."""
    demo.add_argument("demo_action", nargs="?", choices=("retire",), metavar="retire",
                      help="retire a stray demo marker from the home (--home before the command), signed")
    demo.add_argument("--person", default=argparse.SUPPRESS, help="retire: the person who signs it")
    demo.add_argument("--persona", default=argparse.SUPPRESS, help=f"retire: {', '.join(RETIRERS)}")


def command(factory: Any, args: argparse.Namespace, show: Callable[[Any], None]) -> None:
    """``demo retire`` on the factory the command line opened (its home is named before the command, so access is
    checked and the write signed in that home)."""
    named = getattr(args, "demo_home", None)
    if named and Path(named).resolve() != Path(factory.home).resolve():
        raise ValueError(f"name the home before the command: `{retire_command(named)}`")
    show(retire(factory, person=getattr(args, "person", None), persona=getattr(args, "persona", None)))


__all__ = ["MARKER", "RETIRED", "add_parsers", "command", "contain", "defaults", "is_demo", "of", "retire",
           "retire_command", "stray", "stray_note"]
