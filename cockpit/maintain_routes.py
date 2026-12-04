"""The cockpit's routes for a project in service (FR-STG8) and the causal layer's reads (FR-CAU1, FR-CAU2).

Reads, no approval:
- ``GET /api/projects/<pid>/maintain``: stage-8 health (kernel/stage8.py): incidents, updates, changes, the last
  release's age and evidence, maintenance automations, the steps by rule, and whether it is due to enter maintain;
- ``GET /api/projects/<pid>/effect``: did the newest release help (``?release=N`` for another): the paired effect on
  the production probe's failure rates and the decision ladder (kernel/causal_effects.py);
- ``GET /api/projects/<pid>/canary``: each release's canary decision with the confidence sequence read beside it in
  shadow (kernel/canary_cs.py), and where its mode is set;
- ``POST /api/projects/<pid>/claim-check`` ``{text}``: the claim check on a text (kernel/claim_check.py); it records
  nothing, so it needs no lock and no signer.

Writes, signed by a person and persona (the kernel checks who may):
- ``POST /api/projects/<pid>/maintain/enter`` ``{reason}``: Move to maintain (kernel/maintain_stage.py ``enter``);
- ``POST /api/projects/<pid>/retire`` ``{reason}``: retire it, archived with its records (kernel/stage8.py);
- ``POST /api/incidents/<iid>/cause`` ``{cause}``: a cause of one incident, recorded only as a hypothesis.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"   # as cockpit/server.py PID
IID = r"(?P<iid>I-\d{4,9})"
ROUTES = [
    ("GET", rf"/api/projects/{PID}/maintain", "get_maintain"),
    ("GET", rf"/api/projects/{PID}/effect", "get_release_effect"),
    ("GET", rf"/api/projects/{PID}/canary", "get_canary_sequence"),
    ("POST", rf"/api/projects/{PID}/claim-check", "post_claim_check"),
    ("POST", rf"/api/projects/{PID}/maintain/enter", "post_maintain_enter"),
    ("POST", rf"/api/projects/{PID}/retire", "post_project_retire"),
    ("POST", rf"/api/incidents/{IID}/cause", "post_incident_cause"),
]
UNLOCKED = {"post_claim_check"}     # it reads the records and writes nothing
Reply = tuple[int, dict[str, Any]]
MAX_TEXT = 20000


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _text(body: dict[str, Any], key: str, limit: int) -> str:
    value = body.get(key)
    if not isinstance(value, str) or not value.strip():
        raise _error(400, f"{key} is required, in words")
    if len(value) > limit:
        raise _error(400, f"{key} is at most {limit} characters")
    return value


class MaintainRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def get_maintain(self, pid: str, **_: object) -> Reply:
        from kernel import stage8

        return 200, stage8.maintain_health(self.factory, self._project(pid))

    def get_release_effect(self, pid: str, query: dict[str, Any] | None = None, **_: object) -> Reply:
        from kernel.causal_effects import release_effect

        raw = str((query or {}).get("release") or "")
        return 200, release_effect(self._project(pid), int(raw) if raw.isdigit() and len(raw) < 7 else None)

    def get_canary_sequence(self, pid: str, **_: object) -> Reply:
        from kernel import canary_cs
        from kernel.maintain_stage import canary_records

        project = self._project(pid)
        rows = [{"release": r.get("release"), "environment": r.get("environment"), "at": r.get("at"),
                 "decision": r.get("decision"), "reason": r.get("reason"), "sequence": r.get("canary_sequence")}
                for r in canary_records(project)]
        return 200, {"project": project.pid, "rows": rows, "mode": canary_cs.mode(project)}

    def post_claim_check(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import claim_check

        return 200, claim_check.check(self.factory, self._project(pid), _text(body, "text", MAX_TEXT))

    def post_maintain_enter(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import maintain_stage

        project = self._project(pid)
        person, persona = self._who(body, pid)      # a refusal is the kernel's: 403 with its reason
        return 200, maintain_stage.enter(project, person=person, persona=persona, reason=str(body.get("reason") or ""))

    def post_project_retire(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import stage8

        project = self._project(pid)
        person, persona = self._who(body, pid)
        return 200, stage8.retire(self.factory, project, person=person, persona=persona,
                                  reason=str(body.get("reason") or ""))

    def post_incident_cause(self, iid: str, body: dict[str, Any], **_: object) -> Reply:
        from cockpit import server
        from kernel import incidents

        try:
            doc = incidents.get(self.factory, iid)
        except KeyError:
            raise _error(404, f"no incident {iid}") from None
        person, persona = self._who(body, doc.get("project") or FACTORY_PID)
        server._require_person(person, persona)
        out = incidents.state_cause(self.factory, iid, cause=_text(body, "cause", 300), person=person, persona=persona)
        return 200, incidents.public(out, full=False)
