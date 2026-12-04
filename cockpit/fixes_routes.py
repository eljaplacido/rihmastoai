"""The cockpit's routes for fixes and batch apply (F2, FR-FIX1; kernel/fixes.py, kernel/fixes_hub.py).

- GET /api/fixes (``?project=<pid>``, ``?limit=<n>``) reads the suggestion hub: every area's fixes, one per project
  and cause, most important first, each with its impact and evidence. It writes nothing.
- GET /api/fixes/queue (``?persona=``, ``?project=``, ``?limit=``) is the same fixes as one persona's queue
  (kernel/fix_queue.py, FR-FIX1-AC-9): ranked by impact, set up vs fix, who may confirm each, the persona's own first.
- POST /api/fixes/apply ``{fixes: [id], projects?: [pid], skip?: [{fix, project}], person, persona,
  background?}`` applies them, signed once. Each project's operation runs as a click on its own route would: the
  same module and archive checks and the same route, signed with the persona that route needs among those the
  person holds on that project (cockpit/solo_routes.py), so a person's rights are checked project by project. A
  refusal on one project is said and the others go on. Its progress is live under the factory's "fixes" job
  (kernel/progress.py), listed on Jobs (kernel/batch_jobs.py).
  With ``background: true`` the person, the fixes and the plan are checked at once (a refusal is a 400 or 403
  then), and the batch runs behind: 202 ``{batch, said}``, followed on Jobs. A second batch is refused (409) while
  one runs. Each item holds the cockpit's write lock while it runs, never the whole batch, so other writes go on.
- POST /api/fixes/dismiss ``{fixes, projects?, skip?, person, persona}`` dismisses a suggestion on every project it
  fits (or those named), signed once, each project through the fix's own dismiss operation (kernel/fixes_dismiss.py).
"""

from __future__ import annotations

import contextlib
import threading
from collections.abc import Iterator
from typing import Any

from kernel import batch_jobs, fixes_hub
from kernel import fixes as kfixes
from kernel import progress as kprogress
from kernel.learn import FACTORY_PID, factory_project

ROUTES = [
    ("GET", r"/api/fixes", "get_fixes"),
    ("GET", r"/api/fixes/queue", "get_fixes_queue"),   # the fix queue per persona (FR-FIX1-AC-9)
    ("POST", r"/api/fixes/apply", "post_fixes_apply"),
    ("POST", r"/api/fixes/dismiss", "post_fixes_dismiss"),
]
# A batch holds the write lock item by item (``_held``), never across the batch: cockpit/server.py runs these
# outside its write lock.
UNLOCKED = {"post_fixes_apply", "post_fixes_dismiss"}
Reply = tuple[int, dict[str, Any]]
MAX_FIXES = 50
RUNNING = "a batch of fixes is running: follow it on Jobs, and {verb} this again when it ends"
_STARTING = threading.Lock()


def _words(value: Any, name: str, limit: int = 200) -> list[str] | None:
    """A list of short words as sent, or None when not sent; anything else is refused."""
    if value is None:
        return None
    if not isinstance(value, list) or len(value) > limit or not all(isinstance(v, str) for v in value):
        from cockpit import server

        raise server.ApiError(400, f"{name} is a list of ids")
    return [v.strip() for v in value if v.strip()]


def _n(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 'es' if word.endswith('x') else 's'}"


class FixesRoutes:
    """Mixed into the cockpit's Api: it has ``server``, ``factory``, ``access``, ``identity``, ``_project`` and
    ``_who``."""

    factory: Any
    server: Any
    identity: Any

    def get_fixes(self, query: dict[str, Any], **_: object) -> Reply:
        pid = str(query.get("project") or "").strip()
        project = self._project(pid) if pid and pid != FACTORY_PID else None  # type: ignore[attr-defined]
        raw = str(query.get("limit") or "")
        return 200, fixes_hub.view(self.factory, project, int(raw) if raw.isdigit() and len(raw) < 4 else None)

    def get_fixes_queue(self, query: dict[str, Any], **_: object) -> Reply:
        from cockpit import server
        from kernel import fix_queue
        from kernel.people import PERSONAS

        persona = str(query.get("persona") or "").strip() or None
        if persona is not None and persona not in PERSONAS:
            raise server.ApiError(400, f"persona is one of {', '.join(PERSONAS)}")
        pid = str(query.get("project") or "").strip()
        project = self._project(pid) if pid and pid != FACTORY_PID else None  # type: ignore[attr-defined]
        raw = str(query.get("limit") or "")
        limit = int(raw) if raw.isdigit() and len(raw) < 4 else None
        return 200, fix_queue.queue(self.factory, project, persona, limit)

    def _asked(self, body: dict[str, Any]) -> dict[str, Any]:
        """Who signs, the fixes named, the projects and the items left out, checked."""
        from cockpit import server

        person, persona = self._who(body, None)  # type: ignore[attr-defined]
        server._require_person(person, persona)
        return {"person": person, "persona": persona, "ids": _words(body.get("fixes"), "fixes", MAX_FIXES) or [],
                "projects": _words(body.get("projects"), "projects"),
                "skip": body.get("skip") if isinstance(body.get("skip"), list) else []}

    def post_fixes_apply(self, body: dict[str, Any], **_: object) -> Reply:
        """Apply the fixes named, on their projects (or these), signed once; each project checked on its own."""
        asked = self._asked(body)
        return self._batch(body, asked, asked["ids"], kfixes.APPLIED, "Applying the suggested fixes")

    def post_fixes_dismiss(self, body: dict[str, Any], **_: object) -> Reply:
        """Dismiss the suggestions named on every project they fit (or these), signed once."""
        from kernel import fixes_dismiss

        asked = self._asked(body)
        chosen = fixes_dismiss.dismissals(self.factory, asked["ids"], asked["projects"])
        return self._batch(body, asked, chosen, fixes_dismiss.DISMISSED, "Dismissing Rihma's suggestions")

    def _batch(self, body: dict[str, Any], asked: dict[str, Any], fixes: list[Any], record: tuple[str, str, str],
               title: str) -> Reply:
        """Check the batch, then run it here (200) or behind (202, with ``background: true``)."""
        who = {"person": asked["person"], "persona": asked["persona"]}
        chosen, items, _ = kfixes.prepare(self.factory, fixes, projects=asked["projects"], skip=asked["skip"], **who)
        key = kprogress.key_for(factory_project(self.factory), "fixes")
        verb = "Dismissing" if record[2] == "dismissed" else "Applying"
        rep = self._register(key, title, "dismiss" if record[2] == "dismissed" else "apply")

        def run() -> dict[str, Any]:
            return kfixes.apply(self.factory, chosen, run=self._fix_run, projects=asked["projects"],
                                skip=asked["skip"], progress=rep, guard=self._held, record=record, **who)
        if body.get("background") is not True:
            try:
                return 200, run()
            except BaseException as exc:     # the batch ended here: never left "running" on Jobs
                rep.finish("failed", f"{type(exc).__name__}: {exc}")
                raise
        threading.Thread(target=_behind, args=(run, rep), name="fixes-batch", daemon=True).start()
        n, m = len(items), len({pid for _, pid in items})
        bid = batch_jobs.batch_id(key)
        return 202, {"batch": bid, "kind": "fixes", "items": n,
                     "said": f"{verb} {_n(n, 'fix')} on {_n(m, 'project')} as batch {bid}: it runs on Jobs"}

    def _register(self, key: str, title: str, verb: str) -> Any:
        """The batch's live progress, registered once no other batch of fixes runs (else 409, saying to ``verb``
        this again when it ends)."""
        from cockpit import server

        with _STARTING:
            now = kprogress.live(key)
            if now is not None and now.state == "running":
                raise server.ApiError(409, RUNNING.format(verb=verb))
            return kprogress.register(key, kprogress.Reporter("fixes", title, stamp=self.factory.clock.stamp))

    @contextlib.contextmanager
    def _held(self) -> Iterator[None]:
        """One item of a batch: the cockpit's write lock, signed as the request was, its writes undone together
        on a system failure (as the dispatcher runs a write)."""
        from cockpit import server

        with (self.server.write_lock, server.kaccess.signing(self.identity),
              server.kisolation.serving(self.server.factory), server.kjournal.all_or_nothing()):
            yield

    def _fix_run(self, op: str, pid: str, args: dict[str, Any], person: str, persona: str) -> dict[str, Any]:
        """One operation on one project, through its own route and that route's checks; FixRefused when refused."""
        from cockpit import server
        from kernel import assistant_ops

        if not assistant_ops.needs_project(op):
            args = {**args, "project": pid}
        req = assistant_ops.call(op, args, pid)
        found = server._route(req["method"], req["path"])
        if found is None or req["method"] == "GET" or found[1] in UNLOCKED:
            raise kfixes.FixRefused(f"{op} is not a write a fix can make")
        match, name = found
        groups = match.groupdict()
        body = {**req["body"], "person": person, "persona": persona, "as_needed": True}
        try:
            server.kmodules.require_route(self.factory, name, groups.get("pid"))
            server.refuse_archived(self.factory, name, groups.get("pid"))
            body = server.ksolo_routes.as_needed(self, name, groups, body)
            status, out = getattr(self, name)(body=body, query={}, **groups)
        except server.ApiError as exc:
            raise kfixes.FixRefused(exc.message) from None
        except OSError as exc:
            if exc.errno is not None:      # the system's failure (a full disk): the batch stops, said as such
                raise
            raise kfixes.FixRefused(str(exc)) from None
        if status >= 400:
            raise kfixes.FixRefused(str((out or {}).get("error") or f"refused ({status})"))
        return out if isinstance(out, dict) else {}


def _behind(run: Any, rep: Any) -> None:
    """A batch run in the background: it records its own end; a failure that stopped it is said on Jobs."""
    try:
        run()
    except Exception as exc:  # a failure is said on the batch, never lost in a thread
        rep.finish("failed", f"{type(exc).__name__}: {exc}")


__all__ = ["FixesRoutes", "ROUTES", "UNLOCKED"]
