"""The machines a person works across (FR-XAG1): where their agents and working copies are, and how each is reached.

The owner (2026-11-27), relaying setup steps, a public key and error output between agents on two computers by
copy-paste: "this back and forth that I'm now doing and copy pasting from a place to another will be helped by
Rihmasto". A machine is the other end of that back-and-forth. Each has:

- a ``name`` (``laptop``, ``build-server``): lower-case letters, digits, dots and hyphens;
- how it is ``reach``ed: ``ssh`` (an alias or ``user@host`` this machine's ssh knows, ``address``), ``https`` (an
  address in front of a cockpit or an agent, ``address``), or ``hand`` (nothing connects: asks go by copy and paste);
- its ``os`` (``windows``, ``linux``, ``macos`` or ``unknown``), so a fix is said for that system;
- the ``agents`` that run there (``claude-code``, ``codex``), which asks name;
- the other names it goes by (``aliases``: an ssh alias or host name a repository's address uses, such as the
  ``build-server`` in ``build-server:tools``) and the CI ``labels`` of the self-hosted runner on it (the
  ``build-box`` in ``runs-on: [self-hosted, windows, build-box]``), so kernel/project_origin.py can say
  which machine a repository, a folder or a CI job lives on. ``resolve`` finds a machine by any of these.

The list is platform-wide (one per Rihmasto home), kept with Rihmasto's own records (``_factory/machines.json``)
and changed by a named person: the developer or IT (IT alone once a team shares the home). Each change is recorded
in Rihmasto's own ledger with the machine's name and what changed, never an address. Nothing here connects
anywhere: kernel/reach.py tests a machine when a person asks it to.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import teams
from kernel.canon import DecisionRefused
from kernel.learn import factory_project
from kernel.people import PERSONAS, is_person
from kernel.store import Factory, read_json, updating_json

FILE = "machines.json"
REACH = ("ssh", "https", "hand")
SYSTEMS = ("windows", "linux", "macos", "unknown")
SOLO_EDITORS = ("developer", "it")          # alone, the developer may keep the list; in a team, IT keeps it
TEAM_EDITORS = ("it",)
MAX_MACHINES = 50
MAX_AGENTS = 12
MAX_NAMES = 12
# Labels every self-hosted runner has: they name a kind of machine, never one machine.
GENERIC_LABELS = frozenset({"self-hosted", "linux", "windows", "macos", "x64", "x86", "arm", "arm64"})
NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,40}\Z")
SSH_ADDRESS = re.compile(
    r"(?:[A-Za-z0-9][A-Za-z0-9._-]{0,31}(?:\\[A-Za-z0-9][A-Za-z0-9._-]{0,31})?@)?"
    r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}\Z"
)
HTTPS_ADDRESS = re.compile(r"https://[A-Za-z0-9.-]{1,190}(?::\d{1,5})?(?:/[A-Za-z0-9._~/-]{0,200})?\Z")
NOTE_LIMIT = 300
ADDED, CHANGED, REMOVED = "machine_added", "machine_changed", "machine_removed"


class MachineRefused(ValueError):
    """A machine the list does not take, with the reason."""


def _path(factory: Factory) -> Any:
    return factory_project(factory).path(FILE)


def listed(factory: Factory) -> list[dict[str, Any]]:
    """Every machine, by name. Reading creates nothing: with no records of Rihmasto's own yet, there are none."""
    own = factory_project(factory, create=False)
    if own is None:
        return []
    return sorted(read_json(own.path(FILE), {"machines": []}).get("machines") or [], key=lambda m: m["name"])


def get(factory: Factory, name: str) -> dict[str, Any] | None:
    key = str(name or "").strip().lower()
    return next((m for m in listed(factory) if m["name"] == key), None)


def editors(factory: Factory) -> tuple[str, ...]:
    return SOLO_EDITORS if teams.is_solo(factory) else TEAM_EDITORS


def describe(factory: Factory) -> dict[str, Any]:
    """The list as the cockpit shows it, with its scope and who may change it."""
    rows = listed(factory)
    return {"machines": rows, "scope": "platform", "editors": list(editors(factory)), "reach": list(REACH),
            "systems": list(SYSTEMS),
            "said": (f"{len(rows)} machine(s): " + ", ".join(m["name"] for m in rows)) if rows else
            "No machines yet: add the computers where your agents and working copies are, so Rihmasto can test "
            "them and carry asks to their agents."}


def _check_who(factory: Factory, person: str, persona: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: the machine list is changed by a named person")
    if persona not in PERSONAS:
        raise DecisionRefused(f"{persona!r} is not a persona")
    allowed = editors(factory)
    if persona not in allowed:
        raise DecisionRefused(f"the machine list is kept by {' or '.join(allowed)}; {persona} cannot change it")


def _names(value: Any, what: str, limit: int) -> list[str]:
    """A list of lower-case names given as a list or a comma-separated line, or why not."""
    items = value if isinstance(value, list) else re.split(r"[,\s]+", str(value or ""))
    out = []
    for a in (str(x).strip().lower() for x in items):
        if not a:
            continue
        if not NAME.match(a):
            raise MachineRefused(f"{a!r} is not {what} (lower-case letters, digits, dots and hyphens)")
        if a not in out:
            out.append(a)
    if len(out) > limit:
        raise MachineRefused(f"at most {limit} of them on one machine: {what}")
    return out


def _agents(value: Any) -> list[str]:
    return _names(value, "an agent's name", MAX_AGENTS)


def _labels(value: Any) -> list[str]:
    out = _names(value, "a runner label", MAX_NAMES)
    generic = sorted(set(out) & GENERIC_LABELS)
    if generic:
        raise MachineRefused(f"{', '.join(generic)} is on every runner of that kind, so it names no one machine: "
                             "give the label only this machine's runner has")
    return out


def _address(reach: str, address: Any) -> str | None:
    text = str(address or "").strip()
    if reach == "hand":
        return None
    if reach == "ssh" and not SSH_ADDRESS.match(text):
        raise MachineRefused("an ssh machine is reached by an alias this computer's ssh knows, or user@host "
                             "(laptop, me@build-server)")
    if reach == "https" and not HTTPS_ADDRESS.match(text):
        raise MachineRefused("an https machine is reached at an https:// address with a host")
    return text


def checked(fields: dict[str, Any], before: dict[str, Any] | None = None) -> dict[str, Any]:
    """A machine's fields as kept, the ones not given taken from ``before``; or why not."""
    base = dict(before or {})
    name = str(fields.get("name", base.get("name")) or "").strip().lower()
    if not NAME.match(name):
        raise MachineRefused("a machine's name is lower-case letters, digits, dots and hyphens (laptop, build-server)")
    reach = str(fields.get("reach", base.get("reach")) or "hand").strip().lower()
    if reach not in REACH:
        raise MachineRefused(f"a machine is reached by one of {', '.join(REACH)}")
    system = str(fields.get("os", base.get("os")) or "unknown").strip().lower()
    if system not in SYSTEMS:
        raise MachineRefused(f"a machine's system is one of {', '.join(SYSTEMS)}")
    note = str(fields.get("note", base.get("note")) or "").strip()
    if len(note) > NOTE_LIMIT:
        raise MachineRefused(f"a note is at most {NOTE_LIMIT} characters")
    address = fields.get("address", base.get("address"))
    out = {"name": name, "reach": reach, "address": _address(reach, address), "os": system,
           "agents": _agents(fields.get("agents", base.get("agents") or [])), "note": note} | _also(fields, base, name)
    kept = {k: v for k, v in out.items() if v not in (None, "", [])}
    return kept | {"agents": out["agents"]}


def _also(fields: dict[str, Any], base: dict[str, Any], name: str) -> dict[str, list[str]]:
    """The other names a machine goes by (never its own name again) and its runner labels."""
    aliases = _names(fields.get("aliases", base.get("aliases") or []), "a machine's other name", MAX_NAMES)
    return {"aliases": [a for a in aliases if a != name], "labels": _labels(fields.get("labels", base.get("labels")
                                                                                     or []))}


def _clash(rows: list[dict[str, Any]], row: dict[str, Any]) -> None:
    """An alias or label another machine already answers to would make ``resolve`` guess: refused, with which."""
    mine = {row["name"], *row.get("aliases", []), *row.get("labels", [])}
    for other in rows:
        if other["name"] == row["name"]:
            continue
        taken = mine & {other["name"], *other.get("aliases", []), *other.get("labels", [])}
        if taken:
            raise MachineRefused(f"{', '.join(sorted(taken))} already names the machine {other['name']}")


def add(factory: Factory, fields: dict[str, Any], *, person: str, persona: str) -> dict[str, Any]:
    """Add a machine, or change the one of that name (only the fields given change)."""
    _check_who(factory, person, persona)
    name = str(fields.get("name") or "").strip().lower()
    with updating_json(_path(factory), {"machines": []}) as doc:
        rows = doc.setdefault("machines", [])
        before = next((m for m in rows if m["name"] == name), None)
        row = checked(fields, before)
        _clash(rows, row)
        if before is None and len(rows) >= MAX_MACHINES:
            raise MachineRefused(f"at most {MAX_MACHINES} machines")
        row["updated"] = factory.clock.stamp()
        row["by"] = person
        if before is not None:
            rows[rows.index(before)] = row
        else:
            rows.append(row)
    changed = sorted(k for k in ("reach", "address", "os", "agents", "note", "aliases", "labels")
                     if (before or {}).get(k) != row.get(k))
    if before is not None and {"reach", "address"} & set(changed):
        forget_test(factory, name)         # a result for the old address is not this machine's
    factory_project(factory).log(CHANGED if before else ADDED,
                                 {"machine": row["name"], "reach": row["reach"], "changed": changed,
                                  "person": person, "persona": persona})
    return {"machine": row, "added": before is None,
            "said": f"Machine {row['name']} {'changed' if before else 'added'} ({row['reach']})."}


def remove(factory: Factory, name: str, *, person: str, persona: str) -> dict[str, Any]:
    _check_who(factory, person, persona)
    key = str(name or "").strip().lower()
    with updating_json(_path(factory), {"machines": []}) as doc:
        rows = doc.setdefault("machines", [])
        row = next((m for m in rows if m["name"] == key), None)
        if row is None:
            raise MachineRefused(f"there is no machine {key!r}")
        held = __import__("kernel.machine_copy", fromlist=["held_by"]).held_by(factory).get(key)   # FR-MCH1
        if held:
            raise MachineRefused(f"{key} holds the official copy of {', '.join(h['title'] for h in held)}: move "
                                 "each official copy first (its Overview, Official copy, Change)")
        rows.remove(row)
    forget_test(factory, key)               # a machine added again under this name is not tested yet
    factory_project(factory).log(REMOVED, {"machine": key, "person": person, "persona": persona})
    return {"removed": key, "said": f"Machine {key} removed; asks already sent to it keep their record."}


def forget_test(factory: Factory, name: str) -> None:
    """Drop the last reach test of a machine (``itdata/health.json``, ``machine:<name>``): after it is removed, or
    its address or way of reaching it changes, it reads "not tested yet" until it is tested again."""
    from kernel import connect_needs, itdata

    path = itdata.state_path(factory, "health.json")
    if path.exists():
        with updating_json(path, {}) as kept:
            kept.pop(f"machine:{name}", None)
    connect_needs.forget()


def _host(address: str | None) -> str:
    """The host an ssh address names (``me@build-server`` -> ``build-server``), lower-case."""
    return str(address or "").rsplit("@", 1)[-1].strip().lower()


def resolve(factory: Factory, word: str | None, *, rows: list[dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """The machine a word names: its name, one of its aliases or labels, or the host of its ssh address.

    ``rows`` is the list already read, so one caller resolving many words reads the file once."""
    key = str(word or "").strip().lower()
    if not key or key in GENERIC_LABELS:
        return None
    rows = listed(factory) if rows is None else rows
    for m in rows:
        if key == m["name"] or key in (m.get("aliases") or []) or key in (m.get("labels") or []):
            return m
    return next((m for m in rows if m.get("reach") == "ssh" and _host(m.get("address")) == key), None)


def agent_on(factory: Factory, agent: str) -> list[str]:
    """The machines an agent runs on, by name."""
    a = str(agent or "").strip().lower()
    return [m["name"] for m in listed(factory) if a in (m.get("agents") or [])]
