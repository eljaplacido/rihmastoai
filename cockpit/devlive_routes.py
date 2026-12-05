"""The cockpit's routes for development as it happens on every machine (FR-DEV3, FR-DEV4).

Reads (no approval, nothing recorded):
- ``GET /api/devlive?window=`` the top page (kernel/devlive_across.py); ``GET /api/projects/<pid>/devlive?window=``
  a project's view (kernel/devlive_view.py); ``GET /api/devlive/machines`` each machine's level;
- ``GET /api/devlive/contract`` dev-event/1 as a JSON Schema and the OpenTelemetry mapping;
  ``GET /api/devlive/probe`` the probe's file, to run on another machine;
- ``GET /api/devlive/tokens`` the relay tokens (a developer or IT only);
- ``GET /api/devlive/pull?machine=`` Read now: the machine read over ssh at once (a read, like Test connection).

Writes, each signed by a person and a persona (cockpit/solo_routes_areas.py NEEDS) and recorded without an address:
``POST /api/devlive/reading``, ``/api/devlive/tokens`` (the token shown once), ``/api/devlive/tokens/revoke``,
``/api/devlive/import``, ``/api/devlive/forget`` and ``/api/projects/<pid>/devlive/folder``.
``POST /api/projects/<pid>/devlive/report`` is ``rihma_dev_report``'s write route (kernel/devlive_report.py): an agent's
own step kept in this computer's buffer for the project, signed by any persona held there, never in a ledger.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from cockpit.ask_routes import PID
from kernel.canon import DecisionRefused
from kernel.learn import FACTORY_PID

ROUTES = [
    ("GET", r"/api/devlive", "get_devlive"),
    ("GET", rf"/api/projects/{PID}/devlive", "get_project_devlive"),
    ("GET", r"/api/devlive/machines", "get_devlive_machines"),
    ("GET", r"/api/devlive/contract", "get_devlive_contract"),
    ("GET", r"/api/devlive/probe", "get_devlive_probe"),
    ("GET", r"/api/devlive/tokens", "get_devlive_tokens"),
    ("GET", r"/api/devlive/pull", "get_devlive_pull"),
    ("POST", r"/api/devlive/reading", "post_devlive_reading"),
    ("POST", r"/api/devlive/tokens", "post_devlive_token"),
    ("POST", r"/api/devlive/tokens/revoke", "post_devlive_token_revoke"),
    ("POST", r"/api/devlive/import", "post_devlive_import"),
    ("POST", r"/api/devlive/forget", "post_devlive_forget"),
    ("POST", rf"/api/projects/{PID}/devlive/folder", "post_devlive_folder"),
    ("POST", rf"/api/projects/{PID}/devlive/report", "post_devlive_report"),     # rihma_dev_report's route (CO-14)
]
UNLOCKED: set[str] = set()
Reply = tuple[int, dict[str, Any]]
TECHNICAL = ("developer", "it")


def _token_call(fn: Any, *args: Any, **kwargs: Any) -> dict[str, Any]:
    """A relay token's issue or revoke: a refusal of who signs is a 403, as every signed write's."""
    from kernel import scoped_tokens

    try:
        return dict(fn(*args, **kwargs))
    except scoped_tokens.TokenRefused as exc:
        if exc.status == 403:
            raise DecisionRefused(str(exc)) from None
        raise


def _text(body: dict[str, Any], key: str, limit: int, required: bool = True) -> str:
    value = body.get(key)
    if value in (None, "") and not required:
        return ""
    if not isinstance(value, str) or not value or len(value) > limit:
        raise ValueError(f"{key} is text of at most {limit} characters")
    return value


class DevliveRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``server``, ``_project`` and ``_who``."""

    factory: Any
    server: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _front(self) -> str | None:
        return getattr(self.server, "public_origin", None)

    # -- reads ------------------------------------------------------------------------------------------------

    def get_devlive(self, query: dict[str, Any] | None = None, **_: Any) -> Reply:
        from kernel import devlive_across

        q = query or {}
        return 200, devlive_across.across(self.factory, window=q.get("window") or "24h", persona=q.get("persona"),
                                          front=self._front())

    def get_project_devlive(self, pid: str, query: dict[str, Any] | None = None, **_: Any) -> Reply:
        from kernel import devlive_view

        q = query or {}
        return 200, devlive_view.project_view(self._project(pid), window=q.get("window") or "24h",
                                              fresh=bool(q.get("fresh")))

    def get_devlive_machines(self, **_: Any) -> Reply:
        from kernel import devlive

        return 200, {"machines": devlive.machines_view(self.factory)}

    def get_devlive_contract(self, **_: Any) -> Reply:
        from kernel import devlive_contract, devlive_otlp

        return 200, {"schema": devlive_contract.schema(), "events": list(devlive_contract.EVENTS),
                     "otlp": devlive_otlp.OTLP_EVENTS}

    def get_devlive_probe(self, **_: Any) -> Reply:
        from kernel import devprobe

        return 200, {"name": "devprobe.py", "text": Path(devprobe.__file__).read_text(encoding="utf-8"),
                     "run": "python devprobe.py --print > dev.jsonl (then Import a reading), or --post with a "
                            "relay token"}

    def get_devlive_tokens(self, query: dict[str, Any] | None = None, **_: Any) -> Reply:
        from kernel import devlive_across, devlive_tokens

        if (query or {}).get("persona") not in TECHNICAL:
            raise DecisionRefused("relay tokens are listed for a developer or IT")
        return 200, {"tokens": devlive_tokens.listed(self.factory), "intake": devlive_across.intake(self._front())}

    def get_devlive_pull(self, query: dict[str, Any] | None = None, **_: Any) -> Reply:
        from kernel import devlive_remote

        name = str((query or {}).get("machine") or "")
        if not name:
            return 200, {"machine": None, "said": "Name a machine to read now (?machine=build-server)."}
        return 200, devlive_remote.pull(self.factory, name, force=True)

    # -- writes -----------------------------------------------------------------------------------------------

    def post_devlive_reading(self, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import devlive_reading

        person, persona = self._who(body, FACTORY_PID)
        return 200, devlive_reading.set_reading(
            self.factory, _text(body, "machine", 41), on=bool(body.get("on")), person=person, persona=persona,
            harnesses=body.get("harnesses"), words=str(body.get("words") or "summary"),
            whose=_text(body, "whose", 200, False) or None, interpreter=_text(body, "interpreter", 10, False) or None)

    def post_devlive_token(self, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import devlive_tokens

        person, persona = self._who(body, FACTORY_PID)
        days = body.get("days")
        return 200, _token_call(devlive_tokens.issue, self.factory, machine=_text(body, "machine", 41),
                                projects=body.get("projects") or ["*"],
                                days=int(days) if isinstance(days, (int, str)) and str(days).isdigit() else None,
                                person=person, persona=persona, front=self._front())

    def post_devlive_token_revoke(self, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import devlive_tokens

        person, persona = self._who(body, FACTORY_PID)
        return 200, _token_call(devlive_tokens.revoke, self.factory, _text(body, "id", 12), person=person,
                                persona=persona, why=_text(body, "why", 200, False))

    def post_devlive_import(self, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import devlive_remote

        person, persona = self._who(body, FACTORY_PID)
        lines = _text(body, "lines", devlive_remote.MAX_IMPORT)
        return 200, devlive_remote.import_lines(self.factory, _text(body, "machine", 41), lines.encode("utf-8"),
                                                person=person, persona=persona)

    def post_devlive_forget(self, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import devlive_store

        person, persona = self._who(body, FACTORY_PID)
        return 200, devlive_store.forget(self.factory, _text(body, "machine", 41), person=person, persona=persona)

    def post_devlive_folder(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import devlive_reading

        person, persona = self._who(body, pid)
        return 200, devlive_reading.map_folder(self._project(pid), machine=_text(body, "machine", 41),
                                               path=_text(body, "path", 400), person=person, persona=persona,
                                               remove=bool(body.get("remove")))

    def post_devlive_report(self, pid: str, body: dict[str, Any], **_: Any) -> Reply:
        from kernel import devlive_contract, devlive_report

        project = self._project(pid)
        person, _persona = self._who(body, pid)
        fields = {k: body.get(k) for k in ("event", "summary", "files", "test_command", "test_outcome", "session",
                                           "harness")}
        for key, limit in (("summary", 400), ("test_command", 400), ("session", 80), ("harness", 40)):
            _text(body, key, limit, False)
        if not isinstance(fields["files"], (list, str, type(None))):
            raise ValueError("files is a list of paths, or text with commas")
        try:
            return 200, devlive_report.report(self.factory, project, fields, person=person, source="mcp")
        except devlive_contract.Refused as exc:
            raise ValueError(f"refused: {exc}") from None


__all__ = ["ROUTES", "UNLOCKED", "DevliveRoutes"]
