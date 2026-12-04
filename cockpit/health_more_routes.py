"""More of Health's routes (FR-HLT2), chained from cockpit/health_routes.py: the 30-day timeline, a folder left out of
a check, and checks run again as one job on Jobs.

- ``GET /api/projects/{pid}/health/trend?days=30`` (1 to 90) and ``GET /api/checks/trend?days=30``: the project's
  Health per day and what moved it, and every project's real problems per day (kernel/health_timeline.py); reads.
- ``POST /api/projects/{pid}/checks/{key}/exclude`` ``{folder, reason, remove?, person, persona}``: one folder left
  out of the check (or read again), signed with why (kernel/check_exclude.py).
- ``POST /api/checks/run`` ``{cause? | failing? | project? | projects? (+ checks?) | pairs?, enable_recommended?,
  wait?, person, persona}``: the checks run again as one batch (kernel/checks_batch.py). Every project is signed on
  before anything runs; the batch runs behind (202 with its id and progress address) unless ``wait`` is true. 409
  while a checks batch runs. ``GET /api/checks/run/progress?since=`` follows it; Stop is Jobs' own
  ``POST /api/jobs/batches/cancel``.
"""

from __future__ import annotations

import contextvars
import threading
from typing import Any
from urllib.parse import unquote

from cockpit.console_routes import PID
from kernel import progress as kprogress

KEY = r"(?P<key>[a-z_]{2,20}(?::|%3[Aa])?[a-z0-9-]{0,31})"
ROUTES = [
    ("GET", rf"/api/projects/{PID}/health/trend", "get_health_trend"),
    ("GET", r"/api/checks/trend", "get_checks_trend"),
    ("POST", rf"/api/projects/{PID}/checks/{KEY}/exclude", "post_check_exclude"),
    ("POST", r"/api/checks/run", "post_checks_run"),
    ("GET", r"/api/checks/run/progress", "get_checks_run_progress"),
]
UNLOCKED = {"post_checks_run"}       # checks keep their own records under their own file locks
Reply = tuple[int, dict[str, Any]]
_STARTING = threading.Lock()
RUNNING = "a batch of checks is running: follow it on Jobs, and run this again when it ends"


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _days(query: dict[str, Any] | None) -> int:
    raw = str((query or {}).get("days") or "30")
    if not raw.isdigit() or not 1 <= int(raw) <= 90:
        raise _error(400, "days is a whole number from 1 to 90")
    return int(raw)


def _words(value: Any, name: str) -> list[str] | None:
    if value is None:
        return None
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list) or len(value) > 200 or not all(isinstance(v, str) and len(v) < 120 for v in value):
        raise _error(400, f"{name} is a list of ids")
    return [v.strip() for v in value if v.strip()]


def _pairs(value: Any) -> list[list[str]] | None:
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > 200 or not all(
            isinstance(p, list) and len(p) == 2 and all(isinstance(x, str) for x in p) for p in value):
        raise _error(400, "pairs is a list of [project, check]")
    return value


class HealthMoreRoutes:
    """Mixed into the cockpit's Api (through HealthRoutes): it has ``factory``, ``_who`` and ``_health_project``."""

    factory: Any

    def get_health_trend(self, pid: str, query: dict[str, Any] | None = None, **_: object) -> Reply:
        from kernel import health_timeline

        project = self._health_project(pid)  # type: ignore[attr-defined]
        return 200, health_timeline.series(project, _days(query))

    def get_checks_trend(self, query: dict[str, Any] | None = None, **_: object) -> Reply:
        from kernel import health_timeline

        return 200, health_timeline.factory_series(self.factory, _days(query))

    def post_check_exclude(self, pid: str, key: str, body: dict[str, Any], **_: object) -> Reply:
        """Leave one folder out of the check, or read it again (``remove``), signed with why."""
        from kernel import check_exclude

        project = self._health_project(pid)  # type: ignore[attr-defined]
        person, persona = self._who(body, pid)  # type: ignore[attr-defined]
        act = check_exclude.remove if body.get("remove") is True else check_exclude.add
        try:
            row = act(project, unquote(key), body.get("folder"), reason=body.get("reason"), person=person,
                      persona=persona)
        except KeyError as exc:
            raise _error(404, str(exc.args[0] if exc.args else exc)) from None
        return 200, {"excluded": row, "listed": check_exclude.listed(project, unquote(key)),
                     "said": f"{row['path']} {'is read again' if row['state'] != 'active' else 'is left out'} from "
                             "the next run: run it again to see"}

    def _batch_pairs(self, body: dict[str, Any], person: str, persona: str) -> tuple[list[Any], dict[str, Any]]:
        from kernel import checks_batch

        projects = _words(body.get("projects"), "projects") or _words(body.get("project"), "project")
        enabled = (checks_batch.enable_ready(self.factory, projects or [], person=person, persona=persona)
                   if body.get("enable_recommended") is True and projects else {"enabled": [], "refused": []})
        pairs = checks_batch.pairs_for(self.factory, cause=str(body.get("cause") or "") or None,
                                       failing=body.get("failing") is True, projects=projects,
                                       checks=_words(body.get("checks"), "checks"), pairs=_pairs(body.get("pairs")))
        return pairs, enabled

    def post_checks_run(self, body: dict[str, Any], **_: object) -> Reply:
        """The checks run again as one batch on Jobs, every project signed on first."""
        from cockpit import server
        from kernel import batch_jobs, checks_batch
        from kernel.learn import factory_project

        person, persona = self._who(body, None)  # type: ignore[attr-defined]  (each project signed on below)
        server._require_person(person, persona)
        key = kprogress.key_for(factory_project(self.factory), checks_batch.KIND)
        with _STARTING:
            now = kprogress.live(key)
            if now is not None and now.state == "running":
                raise _error(409, RUNNING)
            pairs, enabled = self._batch_pairs(body, person, persona)
            refused = checks_batch.authorise(self.factory, pairs, person, persona)
            rep = kprogress.register(key, kprogress.Reporter(checks_batch.KIND, checks_batch.summary(pairs),
                                                             stamp=self.factory.clock.stamp))
        checks_batch.plan(self.factory, rep, pairs)
        run = (self.factory, pairs)
        how = {"person": person, "persona": persona, "progress": rep, "refused": refused,
               "cause": str(body.get("cause") or "") or None}
        said = {"batch": batch_jobs.batch_id(key), "total": len(pairs), "progress_url": "/api/checks/run/progress",
                "enabled": enabled, "refused": len(refused), "said": checks_batch.summary(pairs) + " as one job"}
        ctx = contextvars.copy_context()

        def behind(here: bool = True) -> dict[str, Any] | None:
            try:
                out: dict[str, Any] = ctx.run(checks_batch.run, *run, **how)
                return out
            except BaseException as exc:  # noqa: BLE001 - the batch ended: never left "running" on Jobs
                rep.finish("failed", f"{type(exc).__name__}: {exc}")
                if here:
                    raise
                return None
        if body.get("wait") is True:
            return 200, said | {"result": behind()}
        threading.Thread(target=behind, args=(False,), name="checks-batch", daemon=True).start()
        return 202, said

    def get_checks_run_progress(self, query: dict[str, Any] | None = None, **_: object) -> Reply:
        from kernel import checks_batch
        from kernel.learn import factory_project

        rep = kprogress.live(kprogress.key_for(factory_project(self.factory), checks_batch.KIND))
        if rep is None:
            return 200, {"progress": None, "said": "no batch of checks has run since the cockpit started"}
        raw = str((query or {}).get("since") or "0")
        return 200, {"progress": rep.since(int(raw) if raw.isdigit() else 0)}


__all__ = ["HealthMoreRoutes", "ROUTES", "UNLOCKED"]
