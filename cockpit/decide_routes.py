"""The cockpit's routes for what waits on a decision and for batches across projects (FR-DEC1).

- ``GET /api/decide`` (``?project=<pid>``, ``?persona=``, ``?as=``): everything that waits on a decision, in one
  project or every project, by cause and by how long (kernel/decide_queue.py), for the person asking: each item says
  whether they may decide it and the persona they would sign with. Reading writes nothing.
- ``GET /api/decide/item?project=<pid>&ref=<id>``: one item in depth for the drill drawer: its row, its record, the
  file it is kept in and every ledger record that names it.
- ``POST /api/decide/apply`` ``{project?, keys?, skip?, person, persona}``: Rihma's proposals applied in one batch,
  signed (kernel/decide_apply.py); each item is signed with the persona it needs among those the person holds on its
  project and checked there as a click would be. Its progress is live under the factory's "decide" job.
- ``GET /api/jobs/batches``: the batches the cockpit runs now or ran last (Rihma's fixes, Rihma's decisions, scans,
  assessments), item by item, and the past batches on the factory's ledger (kernel/batch_jobs.py).
- ``POST /api/jobs/batches/cancel`` ``{batch, person, persona}``: ask a running batch to stop between two items.
"""

from __future__ import annotations

from typing import Any

from kernel import batch_jobs, decide_apply, decide_item, decide_queue
from kernel import decide_score  # noqa: F401  (registers the decisions area's fixes, FR-DEC1)
from kernel import progress as kprogress
from kernel import solo as ksolo
from kernel.canon import DecisionRefused
from kernel.learn import factory_project
from kernel.people import PERSONAS

ROUTES = [
    ("GET", r"/api/decide", "get_decide"),
    ("GET", r"/api/decide/item", "get_decide_item"),
    ("POST", r"/api/decide/apply", "post_decide_apply"),
    ("GET", r"/api/jobs/batches", "get_job_batches"),
    ("POST", r"/api/jobs/batches/cancel", "post_job_batch_cancel"),
]
UNLOCKED = {"post_job_batch_cancel"}     # a stop only asks the running batch: it never waits behind its own write
Reply = tuple[int, dict[str, Any]]
MAX_KEYS = 400


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _keys(value: Any, name: str) -> list[str] | None:
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > MAX_KEYS or not all(isinstance(v, str) and len(v) < 200
                                                                         for v in value):
        raise _error(400, f"{name} is a list of item keys such as \"<project>|C-0001\"")
    return [v.strip() for v in value if v.strip()]


class DecideRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``access``, ``identity``, ``_project``, ``_who``, ``_sign``."""

    factory: Any
    access: Any
    identity: Any

    def _holding(self, pid: str) -> tuple[str, ...]:
        return ksolo.held(self.access, self.identity, pid)

    @staticmethod
    def _persona(query: dict[str, Any]) -> str | None:
        p = str(query.get("persona") or "").strip()
        return p if p in PERSONAS else None

    def _lens(self, query: dict[str, Any]) -> tuple[str | None, Any]:
        """The persona asked as, and what the person may decide through it on a project: every persona they hold
        there when viewing everything (``*`` or none), else that one persona when they hold it. Viewing everything,
        ``?as=`` names the persona they act as, preferred where it may decide, as the signed write prefers it (else a
        row would name another persona as its signer than the one that signs it)."""
        persona = self._persona(query)
        if persona is None:
            return self._persona({"persona": query.get("as")}), self._holding
        return persona, lambda pid: (persona,) if persona in self._holding(pid) else ()

    def get_decide(self, query: dict[str, Any], **_: object) -> Reply:
        pid = str(query.get("project") or "").strip()
        project = self._project(pid) if pid else None  # type: ignore[attr-defined]
        persona, holding = self._lens(query)
        return 200, decide_queue.queue(self.factory, project, persona=persona, holding_of=holding)

    def get_decide_item(self, query: dict[str, Any], **_: object) -> Reply:
        pid, ref = str(query.get("project") or "").strip(), str(query.get("ref") or "").strip()
        if not pid or not ref:     # what to ask, as the record trail says with no id
            return 200, {"item": None, "said": "name a project and an item: ?project=<pid>&ref=<id>, as each row of "
                                               "Decide what matters opens it"}
        project = self._project(pid)  # type: ignore[attr-defined]
        persona, holding = self._lens(query)
        try:
            return 200, decide_item.item(self.factory, project, str(query.get("ref") or "").strip(),
                                          persona=persona, holding=holding(project.pid))
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None

    def _signer_for(self, person: str, persona: str) -> decide_apply.Signer:
        """The persona that signs one item on one project: the one sent when it may decide it, else the first that
        may among those the person holds there; checked against the project's grants as a click is."""
        from cockpit import server

        def sign(pid: str, deciders: list[str]) -> str:
            holding = self._holding(pid) if ksolo.chooses(self.access) else (persona,)
            chosen = ksolo.decide_as(deciders or holding, holding, persona)
            if chosen is None:
                who = " or ".join(d.replace("_", " ") for d in deciders) or "a person with a role here"
                raise DecisionRefused(f"you may not decide it here: {who} decides it")
            try:
                return self._sign(person, chosen, pid)[1]  # type: ignore[attr-defined]
            except server.ApiError as exc:
                raise DecisionRefused(exc.message) from None
        return sign

    def post_decide_apply(self, body: dict[str, Any], **_: object) -> Reply:
        """Rihma's proposals (all, one project's, or the keys named, less those skipped), signed once."""
        from cockpit import server

        pid = str(body.get("project") or "").strip() or None
        if pid:
            self._project(pid)  # type: ignore[attr-defined]
        person, persona = self._who(body, pid or "_factory")  # type: ignore[attr-defined]
        server._require_person(person, persona)
        rep = kprogress.register(kprogress.key_for(factory_project(self.factory), "decide"),
                                 kprogress.Reporter("decide", "Settling Rihma's proposed decisions",
                                                    stamp=self.factory.clock.stamp))
        try:
            return 200, decide_apply.apply(self.factory, person=person, persona=persona,
                                           sign=self._signer_for(person, persona), project=pid,
                                           keys=_keys(body.get("keys"), "keys"), skip=_keys(body.get("skip"), "skip")
                                           or (), progress=rep)
        except DecisionRefused as exc:
            rep.finish("failed", str(exc))
            raise _error(403, str(exc)) from None
        except ValueError as exc:
            rep.finish("failed", str(exc))
            raise _error(400, str(exc)) from None

    def get_job_batches(self, **_: object) -> Reply:
        return 200, {"live": batch_jobs.live(self.factory), "past": batch_jobs.past(self.factory)}

    def post_job_batch_cancel(self, body: dict[str, Any], **_: object) -> Reply:
        from cockpit import server

        person, persona = self._who(body, "_factory")  # type: ignore[attr-defined]
        server._require_person(person, persona)
        try:
            return 200, batch_jobs.cancel(self.factory, str(body.get("batch") or "").strip(), person=person,
                                          persona=persona)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None
        except ValueError as exc:
            raise _error(409, str(exc)) from None


__all__ = ["DecideRoutes", "ROUTES", "UNLOCKED"]
