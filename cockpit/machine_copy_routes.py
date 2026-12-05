"""The cockpit's routes for a project's official copy on another machine (FR-MCH1, FR-MCH2; kernel/machine_copy.py).

- ``GET /api/projects/<pid>/copy``: where the official copy is, how and when it was read, who may move it and the
  ssh machines it may move to (names and systems, never an address);
- ``POST /api/projects/<pid>/copy/read``: Read now, signed by any persona held (it reads, and writes only
  Rihmasto's own records): ``machine_copy_read_asked`` on record, then a job runs ``rihmasto official-copy read``,
  whose step lines the card shows live; 409 while a job runs for the project;
- ``POST /api/projects/<pid>/copy`` ``{machine: name or "this", path, why}``: move the official copy, signed by a
  developer or IT; checked read-only first, refused with why;
- ``POST /api/machines/<name>/probe`` ``{path}``: check a folder on a machine, read-only (the New project dialog's
  Check and the card's Check it), by a developer or IT (C14: it reads with this computer's ssh keys). The check is on
  record with who asked, the machine and a short hash of the path (never the path).

``GET /api/projects/<pid>/wip`` (cockpit/landing_routes.py) returns the kept machine reading: a GET never runs ssh.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"     # as cockpit/server.py's PID
NAME = r"(?P<name>[a-z0-9][a-z0-9._-]{0,40})"
ROUTES = [
    ("GET", rf"/api/projects/{PID}/copy", "get_copy"),
    ("POST", rf"/api/projects/{PID}/copy/read", "post_copy_read"),
    ("POST", rf"/api/projects/{PID}/copy", "post_copy_set"),
    ("POST", rf"/api/machines/{NAME}/probe", "post_machine_probe"),
]
UNLOCKED = {"post_machine_probe"}       # a read of another machine: it never waits for another write
PROBED = "machine_copy_probed"           # the factory's ledger: who checked which machine's folder
Reply = tuple[int, dict[str, Any]]


def _text(body: dict[str, Any], key: str, limit: int) -> str:
    value = body.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{key} is text of at most {limit} characters")
    return value.strip()


class MachineCopyRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``server``, ``_project`` and ``_who``."""

    factory: Any
    server: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_copy(self, pid: str, **_: Any) -> Reply:
        from kernel import machine_copy

        return 200, machine_copy.describe(self._project(pid))

    def post_copy_read(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        from cockpit.server import ApiError, _require_person
        from kernel import machine_copy, machine_fetch

        project = self._project(pid)
        person, persona = self._who(body, pid)
        _require_person(person, persona)          # the job signs with them: a named person only
        copy = machine_copy.on_machine(project)
        if copy is None:
            raise ValueError(f"{project.meta.get('title') or pid}'s official copy is on this computer: its work in "
                             "progress is read there, nothing to read over ssh")
        running = self.server.running_job(pid)
        if running is not None:
            raise ApiError(409, f"job {running['id']} is still running for {pid}")
        project.log(machine_fetch.ASKED, {"machine": copy["machine"], "person": person, "persona": persona})
        args = ["-m", "kernel.cli", "official-copy", "read", pid, "--person", person, "--persona", persona,
                "--asked-on-record"]
        job = self.server.start_job("copy-read", pid, args, {"person": person, "persona": persona})
        return 201, {"job": self.server.job_view(job), "steps": list(machine_fetch.STEPS.values())}

    def post_copy_set(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        from cockpit.server import _require_person
        from kernel import machine_copy
        from kernel.canon import DecisionRefused

        project = self._project(pid)
        person, persona = self._who(body, pid)
        _require_person(person, persona)
        if persona not in machine_copy.MOVERS:
            raise DecisionRefused(f"a developer or IT moves a project's official copy, not {persona}: switch persona, "
                                  "or ask one of them")
        machine = _text(body, "machine", 41).lower()
        path = _text(body, "path", 300)
        if not path:
            raise ValueError("name the folder of the official copy (on that machine, or on this computer)")
        if machine in ("", "this"):        # a folder here: read only where the cockpit may read for this person
            from kernel import source_guard

            path = source_guard.check_folder(path, persona, self.factory.home).as_posix()
        return 200, machine_copy.set_official(project, None if machine in ("", "this") else machine, path,
                                              person=person, persona=persona, why=_text(body, "why", 300))

    def post_machine_probe(self, name: str, body: dict[str, Any], **_: Any) -> Reply:
        from cockpit.server import _require_person
        from kernel import machine_copy, machine_source, machine_ssh
        from kernel.canon import DecisionRefused
        from kernel.learn import factory_project

        person, persona = self._who(body, FACTORY_PID)
        _require_person(person, persona)          # the check is on record with who asked
        if not machine_ssh.may_use(persona):      # C14: it reads over ssh with this computer's keys
            raise DecisionRefused(f"checking a folder on {name} reads it over ssh: a developer or IT does that, not "
                                  f"{persona.replace('_', ' ')}. Switch persona, or ask one of them")
        path = _text(body, "path", 300)
        if not path:
            raise ValueError("name the folder on that machine to check")
        got = machine_source.probe(self.factory, name, path)
        factory_project(self.factory).log(PROBED, {"machine": name, "path_sha": machine_copy.path_sha(
            got.get("path") or path), "verdict": got["verdict"], "person": person, "persona": persona})
        return 200, got


__all__ = ["MachineCopyRoutes", "ROUTES", "UNLOCKED"]
