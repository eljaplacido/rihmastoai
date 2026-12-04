"""Followed deployments (FR-DPL1): places a project already runs that Rihmasto did not put there, read read-only.

A person follows each one: a name, an environment, its address (optional), and one to four readers that say which
version runs there (kernel/deploy_readers.py). They are kept per project in ``<project>/deployments.json``::

    {"followed": [{"name": "web-prod", "environment": "production", "label": "Website",
                   "url": "https://www.example.org/", "private": false, "expect_status": 200, "max_ms": 2000,
                   "readers": [{"kind": "gh_deployments", "repo": "owner/name", "environment": "production"}],
                   "branch": "main", "max_behind": 0, "every": "15m", "note": "", "added": ..., "by": ...}]}

Following one enables its Health check ``deployment:<name>`` (kernel/checks/deployment.py), signed by the person, on
its schedule: from then on the check reads it, opens an incident when it fails and closes it when it recovers.

Who: following is a developer's, IT's, operations' or the product owner's write (``FOLLOWERS``, a subset of the
checks' enablers); an SSH reader runs a command on a registered machine, so only a developer or IT adds one
(``machine_ssh.may_use``). Reading needs no approval and following none either: it only reads.

Never in the ledger: the address, a path, the repository, a token. ``deployment_followed``, ``_changed`` and
``_unfollowed`` name the deployment, its environment and tier, the readers' kinds and the person.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import machine_ssh
from kernel.canon import DecisionRefused
from kernel.deploy_readers import NO_CREDENTIALS, SECRETISH, DeploymentRefused, checked_url
from kernel.deploy_readers import validate as validate_reader
from kernel.people import is_person
from kernel.store import updating_json

FILE = "deployments.json"
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,30}\Z")       # the name part of kernel/checks/store.py KEY
ENV = re.compile(r"[a-z0-9][a-z0-9._-]{0,39}\Z")
BRANCH = re.compile(r"(?!.*\.\.)[A-Za-z0-9][A-Za-z0-9._/-]{0,99}\Z")
PLAIN = re.compile(r"[^\x00-\x1f]*\Z")
FOLLOWERS = ("developer", "it", "operations", "product_owner")
MACHINE_READERS = machine_ssh.USERS
MAX_FOLLOWED, MAX_READERS, NOTE_LIMIT, LABEL_LIMIT = 20, 4, 300, 60
EVERY = ("5m", "15m", "1h", "6h", "1d", None)
FOLLOWED, CHANGED, UNFOLLOWED = "deployment_followed", "deployment_changed", "deployment_unfollowed"
FIELDS = ("name", "environment", "label", "url", "private", "expect_status", "max_ms", "readers", "branch",
          "max_behind", "every", "note")
DEFAULTS: dict[str, Any] = {"label": "", "url": None, "private": False, "expect_status": 200, "max_ms": 2000,
                            "readers": [], "branch": "main", "max_behind": 0, "every": "15m", "note": ""}
TIER_WORD = {"dev": "development", "test": "test", "prod": "production"}

__all__ = ["DeploymentRefused", "FOLLOWERS", "MACHINE_READERS", "checked", "describe", "follow", "get", "listed",
           "tier", "unfollow"]


class FollowNotAllowed(DecisionRefused):
    """A person or persona that may not follow or stop following (403)."""


def listed(project: Any) -> list[dict[str, Any]]:
    """The project's followed deployments; reading creates nothing."""
    doc = project.read(FILE, {}) or {}
    rows = doc.get("followed") if isinstance(doc, dict) else None
    return [r for r in rows or [] if isinstance(r, dict) and NAME.match(str(r.get("name") or ""))]


def get(project: Any, name: str) -> dict[str, Any] | None:
    return next((r for r in listed(project) if r["name"] == name), None)


def tier(project: Any, environment: str) -> dict[str, Any]:
    """Where an environment's name lands (kernel/enforcement_places.py): dev, test or prod, and the words when an
    unknown name is held as production."""
    from kernel import enforcement

    placed = enforcement.place(project.factory, project, environment)
    return {"tier": placed["env"], "says": placed.get("says")}


# -- validation ---------------------------------------------------------------------------------------------------

def _words(value: Any, what: str, limit: int) -> str:
    text = str(value or "").strip()
    if len(text) > limit or not PLAIN.match(text):
        raise DeploymentRefused(f"{what} is plain words of at most {limit} characters")
    if "://" in text or "@" in text or "?" in text:
        raise DeploymentRefused(f"{what} is plain words: no address, @ or query (it may reach the record of events)")
    return text


def _number(value: Any, what: str, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise DeploymentRefused(f"{what} is a whole number from {low} to {high}") from None
    if isinstance(value, bool) or not low <= number <= high:
        raise DeploymentRefused(f"{what} is a whole number from {low} to {high}")
    return number


def _every(value: Any) -> str | None:
    text = None if value in (None, "", "off", "none") else str(value)
    if text not in EVERY:
        raise DeploymentRefused("read it every 5m, 15m, 1h, 6h or 1d, or off (only when asked)")
    return text


def _readers(value: Any, project: Any, persona: str, private: bool) -> list[dict[str, Any]]:
    if value in (None, ""):
        return []
    if not isinstance(value, list) or len(value) > MAX_READERS:
        raise DeploymentRefused(f"readers is a list of at most {MAX_READERS}")
    return [validate_reader(r, project=project, persona=persona, private=private) for r in value]


def _known_fields(fields: dict[str, Any]) -> None:
    for name in fields:
        if any(word in str(name).lower() for word in SECRETISH):
            raise DeploymentRefused(NO_CREDENTIALS)
    unknown = sorted(k for k in fields if k not in FIELDS)
    if unknown:
        raise DeploymentRefused(f"a followed deployment takes {', '.join(FIELDS)}, not {', '.join(unknown)}")


def checked(fields: dict[str, Any], before: dict[str, Any] | None = None, *, persona: str,
            project: Any = None) -> dict[str, Any]:
    """The fields validated and normalised, those not given taken from ``before``; DeploymentRefused with words a
    person can act on. Nothing is written."""
    if not isinstance(fields, dict):
        raise DeploymentRefused("a followed deployment is an object of its fields")
    _known_fields(fields)
    given = {k: v for k, v in fields.items() if v is not None}
    row = {**DEFAULTS, **(before or {}), **given}
    name, env = str(row.get("name") or "").strip(), str(row.get("environment") or "").strip().lower()
    if not NAME.match(name):
        raise DeploymentRefused("a name is lower-case letters, digits and -, at most 31, such as web-prod")
    if not ENV.match(env):
        raise DeploymentRefused("an environment is a lower-case name such as production, staging, preview or pages")
    private = row.get("private") is True or str(row.get("private")).lower() == "true"
    branch = str(row.get("branch") or "main").strip()
    if not BRANCH.match(branch):
        raise DeploymentRefused("the code line is a branch name, such as main")
    out: dict[str, Any] = {"name": name, "environment": env, "label": _words(row.get("label"), "a label", LABEL_LIMIT),
           "url": checked_url(row["url"], private) if row.get("url") else None, "private": private,
           "expect_status": _number(row.get("expect_status"), "the expected status", 100, 599),
           "max_ms": _number(row.get("max_ms"), "the slowest answer in ms", 100, 60000),
           "readers": _readers(row.get("readers"), project, persona, private),
           "branch": branch,
           "max_behind": _number(row.get("max_behind"), "fail when behind more than", 0, 1000),
           "every": _every(row.get("every")), "note": _words(row.get("note"), "a note", NOTE_LIMIT)}
    if not out["url"] and not out["readers"]:
        raise DeploymentRefused("give a way to read it: its address, or a reader of which version runs there")
    return out


# -- writes -------------------------------------------------------------------------------------------------------

def _may(person: str, persona: str) -> None:
    if not is_person(person):
        raise FollowNotAllowed(f"{person!r} is not a person: following is signed by a named person")
    if persona not in FOLLOWERS:
        names = ", ".join(p.replace("_", " ") for p in FOLLOWERS)
        raise FollowNotAllowed(f"following a deployment is for the {names} persona, not "
                               f"{str(persona).replace('_', ' ')}")


def _payload(project: Any, row: dict[str, Any], changed: list[str], person: str, persona: str) -> dict[str, Any]:
    machines = sorted({r["machine"] for r in row["readers"] if r.get("kind") == "ssh"})
    return {"deployment": row["name"], "environment": row["environment"],
            "tier": tier(project, row["environment"])["tier"], "readers": [r["kind"] for r in row["readers"]],
            "has_url": bool(row["url"]), "private": row["private"], "machine": machines[0] if machines else None,
            "changed": changed, "person": person, "persona": persona}


def _kept(project: Any, row: dict[str, Any], before: dict[str, Any] | None, person: str) -> dict[str, Any]:
    """Write the row into ``deployments.json`` (at most MAX_FOLLOWED); the row as kept."""
    stamp = project.factory.clock.stamp()
    with updating_json(project.path(FILE), {"followed": []}) as doc:
        rows = [r for r in doc.get("followed") or [] if isinstance(r, dict)]
        if before is None and len(rows) >= MAX_FOLLOWED:
            raise DeploymentRefused(f"a project follows at most {MAX_FOLLOWED} deployments: stop following one first")
        kept = {**row, "added": (before or {}).get("added") or stamp, "updated": stamp, "by": person}
        doc["followed"] = [r for r in rows if r.get("name") != row["name"]] + [kept]
    return kept


def follow(project: Any, fields: dict[str, Any], *, person: str, persona: str) -> dict[str, Any]:
    """Follow a deployment, or change one (only the fields given change), signed; its check is enabled."""
    from kernel.checks import store

    _may(person, persona)
    name = str((fields or {}).get("name") or "").strip()
    before = get(project, name)
    row = checked(fields, before, persona=persona, project=project)
    key = f"deployment:{row['name']}"
    store.may(project, key, person, persona)
    changed = sorted(k for k in FIELDS if before is not None and before.get(k) != row.get(k))
    kept = _kept(project, row, before, person)
    if {"url", "readers"} & set(changed):
        from kernel import deploy_events

        deploy_events.reset(project, row["name"])
    store.enable(project, key, person=person, persona=persona, config={"deployment": row["name"]},
                 every=row["every"])
    project.log(CHANGED if before else FOLLOWED, _payload(project, row, changed, person, persona))
    return {"deployment": kept, "check": key, "followed": before is None}


def unfollow(project: Any, name: str, *, person: str, persona: str) -> dict[str, Any]:
    """Stop following: the row goes and its check is disabled; past results and incidents keep their record."""
    from kernel.checks import store

    _may(person, persona)
    row = get(project, str(name or ""))
    if row is None:
        raise DeploymentRefused(f"{project.pid} follows no deployment named {name!r}")
    with updating_json(project.path(FILE), {"followed": []}) as doc:
        doc["followed"] = [r for r in doc.get("followed") or [] if r.get("name") != row["name"]]
    key = f"deployment:{row['name']}"
    if key in store.enabled(project):
        store.disable(project, key, person=person, persona=persona)
    project.log(UNFOLLOWED, {"deployment": row["name"], "environment": row["environment"], "person": person,
                             "persona": persona})
    return {"deployment": row["name"], "followed": False}


def describe(project: Any) -> dict[str, Any]:
    """What the Follow form and Ask Rihma need: the rows, the scope, who may, the readers and the ssh machines."""
    from kernel import deploy_readers, machines

    rows = listed(project)
    ssh = [m["name"] for m in machines.listed(project.factory) if m.get("reach") == "ssh"]
    said = (f"{project.pid} follows {len(rows)} deployment" + ("s" if len(rows) != 1 else "")) if rows else \
        f"{project.pid} follows no deployment yet"
    return {"followed": rows, "scope": "project", "editors": list(FOLLOWERS),
            "machine_editors": list(MACHINE_READERS), "readers": deploy_readers.catalogue(), "machines": ssh,
            "every": [e or "off" for e in EVERY], "said": said}
