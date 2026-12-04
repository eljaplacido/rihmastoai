"""The cockpit's routes for a board kept outside git: its link, its export, and keeping it in step (FR-XBD1,
FR-STA1-AC-18).

Reads, no approval:

- ``GET /api/projects/<pid>/external-board``: the panel in one read: the link, the data model, the last import, the
  snapshot, the plan (deltas, drift, conflicts) and the last pull and push;
- ``GET /api/projects/<pid>/board/link``: the link, which status map applies (this project or every project) and
  the boards the scan found named;
- ``GET /api/projects/<pid>/board/sync``: the plan, the last sync and the drift count (``?progress=1``: the push as
  it goes);
- ``GET /api/projects/<pid>/board/external``: the data model and the last import.

Writes, signed by a person (kernel/board_link.py ``LINKERS``):

- ``PUT /api/projects/<pid>/board/link`` ``{kind, address, token_env, direction, status_map}``; ``{unlink: true}``;
  ``{scope: "platform", status_map, credentials}`` sets every project's defaults;
- ``POST /api/projects/<pid>/board/sync/pull``: read the board now (outside the lock: it reaches the board);
- ``POST /api/projects/<pid>/board/sync`` ``{deltas}``: push the chosen changes, as a job with live progress (its
  start recorded, signed, before the job runs); for a board only an agent reaches, to the agent's outbox;
- ``POST /api/projects/<pid>/board/sync/resolve`` ``{delta, keep}``: a conflict kept ours or theirs, or ignored;
- ``POST /api/projects/<pid>/board/external/import`` ``{data, format, url}``: the board's export imported.
"""

from __future__ import annotations

import contextvars
import re
import threading
from typing import Any

from kernel import progress as kprogress
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"   # as cockpit/server.py PID
ROUTES = [
    ("GET", rf"/api/projects/{PID}/external-board", "get_external_board"),
    ("GET", rf"/api/projects/{PID}/board/link", "get_board_link"),
    ("PUT", rf"/api/projects/{PID}/board/link", "put_board_link"),
    ("GET", rf"/api/projects/{PID}/board/sync", "get_board_sync"),
    ("POST", rf"/api/projects/{PID}/board/sync", "post_board_sync"),
    ("POST", rf"/api/projects/{PID}/board/sync/pull", "post_board_pull"),
    ("POST", rf"/api/projects/{PID}/board/sync/resolve", "post_board_resolve"),
    ("GET", rf"/api/projects/{PID}/board/external", "get_board_external"),
    ("POST", rf"/api/projects/{PID}/board/external/import", "post_board_external_import"),
]
UNLOCKED = {"post_board_pull"}     # it reaches the board over the network: outside the lock (a push runs as a job)
Reply = tuple[int, dict[str, Any]]
NOT_HERE = {"applies": False, "why": "a board kept outside git is a project's: open a project"}
LINK_FIELDS = ("kind", "address", "token_env", "direction", "status_map")


def _cursor(query: dict[str, Any]) -> int:
    raw = str((query or {}).get("since") or "0").strip()
    return int(raw) if raw.isdigit() and len(raw) < 10 else 0


def push_job(project: Any, ids: list[str], rep: kprogress.Reporter, person: str, persona: str) -> None:
    """The push, step by step; a failure of the whole is said on the job, never lost."""
    from kernel import board_sync

    try:
        board_sync.apply(project, ids, person=person, persona=persona, progress=rep)
    except Exception as exc:  # noqa: BLE001 - the job's own failure is said on Jobs, never a silent stop
        rep.finish("failed", why=f"{type(exc).__name__}: {str(exc)[:200]}")


class ExternalBoardRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _mine(self, pid: str) -> Any:
        if pid == FACTORY_PID:
            raise ValueError(NOT_HERE["why"])
        return self._project(pid)

    def get_external_board(self, pid: str, **_: object) -> Reply:
        from kernel import board_sync, external_board

        if pid == FACTORY_PID:
            return 200, {"project": pid, **NOT_HERE}
        project = self._project(pid)
        rep = kprogress.live(kprogress.key_for(project, board_sync.KIND))
        return 200, external_board.view(project) | {"plan": board_sync.plan(project), "applies": True,
                                                    "progress": rep.since(0) if rep is not None else None}

    def get_board_link(self, pid: str, **_: object) -> Reply:
        from kernel import board_link

        if pid == FACTORY_PID:
            return 200, {"project": pid, "platform": board_link.platform(self.factory), **NOT_HERE}
        return 200, board_link.get(self._project(pid))

    def put_board_link(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import board_link

        if str(body.get("scope") or "") == "platform":
            person, persona = self._who(body, FACTORY_PID)
            fields: dict[str, Any] = {k: body[k] for k in ("status_map", "credentials") if k in body}
            return 200, {"platform": board_link.set_defaults(self.factory, fields, person=person, persona=persona)}
        project = self._mine(pid)
        person, persona = self._who(body, pid)
        if body.get("unlink"):
            return 200, board_link.unset(project, person=person, persona=persona)
        return 200, board_link.set_link(project, {k: body[k] for k in LINK_FIELDS if k in body}, person=person,
                                        persona=persona)

    def get_board_sync(self, pid: str, query: dict[str, Any] | None = None, **_: object) -> Reply:
        from kernel import board_sync

        if pid == FACTORY_PID:
            return 200, {"project": pid, **NOT_HERE}
        project = self._project(pid)
        rep = kprogress.live(kprogress.key_for(project, board_sync.KIND))
        out = board_sync.plan(project)
        return 200, out | {"progress": rep.since(_cursor(query or {})) if rep is not None else None}

    def post_board_pull(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import board_sync

        project = self._mine(pid)
        person, persona = self._who(body, pid)
        return 200, board_sync.pull(project, person=person, persona=persona)

    def post_board_sync(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import board_link, board_sync

        project = self._mine(pid)
        person, persona = self._who(body, pid)
        board_link._signed(person, persona)
        ids = [str(x) for x in body.get("deltas") or []] if isinstance(body.get("deltas"), list) else []
        _, picked = board_sync.chosen(project, ids)      # refused here, before anything is recorded or started
        project.log("board_sync_started", {"count": len(picked), "person": person, "persona": persona})
        rep = kprogress.register(kprogress.key_for(project, board_sync.KIND),
                                 kprogress.Reporter(board_sync.KIND, "Keeping the board in step",
                                                    stamp=self.factory.clock.stamp))
        board_sync.plan_steps(rep, picked)
        ctx = contextvars.copy_context()
        threading.Thread(target=ctx.run, args=(push_job, project, [d["id"] for d in picked], rep, person, persona),
                         daemon=True, name=f"board-sync-{pid}").start()
        return 200, {"started": len(picked), "batch": kprogress.key_for(project, board_sync.KIND),
                     "progress": rep.since(0)}

    def post_board_resolve(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import board_sync

        project = self._mine(pid)
        person, persona = self._who(body, pid)
        return 200, board_sync.resolve(project, str(body.get("delta") or ""), str(body.get("keep") or ""),
                                       person=person, persona=persona)

    def get_board_external(self, pid: str, **_: object) -> Reply:
        from kernel import external_board

        if pid == FACTORY_PID:
            return 200, {"project": pid, **NOT_HERE}
        view = external_board.view(self._project(pid))
        return 200, {k: v for k, v in view.items() if k != "items"}

    def post_board_external_import(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import external_board

        project = self._mine(pid)
        person, persona = self._who(body, pid)
        url = str(body.get("url") or "").strip() or None
        return 201, external_board.import_export(project, body.get("data"), str(body.get("format") or ""),
                                                 person=person, persona=persona, url=url)


__all__ = ["ROUTES", "UNLOCKED", "ExternalBoardRoutes"]
