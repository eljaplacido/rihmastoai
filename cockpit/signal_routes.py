"""The cockpit's routes for the Square's signals (FR-SIG1, FB-0015): where each project's users talk, what is
collected, what it is about, and the loop from report to running.

- ``GET /api/square/signals`` (``?project=&family=&week=&state=&theme=``): the Square's read model
  (kernel/signal_view.py): finds and sources per project, Rihma's proposals, gaps, weekly volume, themes, flow, the
  newest signals. Reading writes nothing.
- ``GET /api/square/loop``: each report about Rihmasto (kernel/feedback_loop.py) with its loop from report to running
  (kernel/signal_loop.py), for Your feedback.
- ``GET /api/projects/{pid}/signal-sources``: the project's finds joined with its connected sources and their reads.
- ``POST /api/projects/{pid}/signal-sources`` ``{source}``: connect a find (its key), set its collecting automation
  and read it once, signed (kernel/signal_sources.py ``connect``).
- ``POST /api/projects/{pid}/signal-sources/{source}/read`` and ``.../stop`` ``{reason}``: read it now, or stop it.
- ``POST /api/projects/{pid}/signal-themes/change`` ``{theme}``: one change from a theme, signed.
- ``GET /api/projects/{pid}/signals/trace?ref=``: one signal in depth, its loop included.
- ``GET /api/projects/{pid}/try/build?build=``: Try it for testers, per build (kernel/signal_try.py).
- ``POST /api/signals/mark`` ``{signal, verdict, project?, to?, reason}``: a held signal (``S-<n>``) marked noise
  or about a project (``to``), or a collected one (``project`` it is on) marked noise, or moved (verdict ``move``,
  to the project ``to``, kernel/signal_move.py, FR-SIG1-AC-14); signed;
- ``GET /api/projects/{pid}/signal-sources?fresh=1``: Look again: the finds read afresh, with what is new and gone
  since the last look (a read: nothing is written); ``POST .../signal-sources/dismiss`` ``{source, reason}``: Not
  here, signed (kernel/signal_find_dismiss.py, FR-SIG1-AC-12);
- webhook sources, a project's Telegram feedback chat and its doorbells: cockpit/hook_source_routes.py, mixed in.
- acting on a signal or a theme (told, reopen, not noise, rename, merge, theme noise, every theme to a change, a
  tester's verdict): cockpit/signal_act_routes.py (FR-SGA1), mixed in here.
"""

from __future__ import annotations

from typing import Any

from cockpit.hook_source_routes import ROUTES as HOOK_ROUTES
from cockpit.hook_source_routes import HookSourceRoutes
from cockpit.signal_act_routes import ROUTES as ACT_ROUTES
from cockpit.signal_act_routes import SignalActRoutes
from kernel import signal_scorecard  # noqa: F401  (registers the signals area's fixes, FR-SIG1)
from kernel import signal_sources as ss
from kernel import signal_themes as st
from kernel import signal_try, signal_view
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"   # as the server's own (cockpit/server.py PID)
SRC = r"(?P<source>[A-Z]{2,4}-\d{1,5})"
ROUTES = [
    ("GET", r"/api/square/signals", "get_square_signals"),
    ("GET", r"/api/square/loop", "get_square_loop"),
    ("GET", rf"/api/projects/{PID}/signal-sources", "get_signal_sources"),
    ("POST", rf"/api/projects/{PID}/signal-sources", "post_signal_source"),
    ("POST", rf"/api/projects/{PID}/signal-sources/{SRC}/read", "post_signal_source_read"),
    ("POST", rf"/api/projects/{PID}/signal-sources/{SRC}/stop", "post_signal_source_stop"),
    ("POST", rf"/api/projects/{PID}/signal-themes/change", "post_signal_theme_change"),
    ("GET", rf"/api/projects/{PID}/signals/trace", "get_signal_trace"),
    ("GET", rf"/api/projects/{PID}/try/build", "get_try_build"),
    ("POST", r"/api/signals/mark", "post_signal_mark"),
    ("POST", rf"/api/projects/{PID}/signal-sources/dismiss", "post_signal_find_dismiss"),   # Not here (SIG1-AC-12)
    *HOOK_ROUTES,   # webhook sources, a project's feedback chat and doorbells (FR-SIG1-AC-11, AC-15, AC-16)
    *ACT_ROUTES,   # told, reopen, not noise, theme edits, every theme to a change, a tester's verdict (FR-SGA1)
]
# Connecting and reading read a repository or the GitHub command line: they keep their records under their own file
# locks, outside the write lock, so a slow read never holds up a decision.
UNLOCKED = {"post_signal_source", "post_signal_source_read"}
FILTERS = ("family", "week", "state", "theme")
OWN_RECORDS = "Rihmasto's own records have no signal sources: its users are heard on Rihmasto's own project"
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _word(body: dict[str, Any], key: str, limit: int = 200) -> str:
    v = body.get(key)
    return v.strip()[:limit] if isinstance(v, str) else ""


class SignalRoutes(SignalActRoutes, HookSourceRoutes):
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _signal_signer(self, body: dict[str, Any], pid: str) -> tuple[str, str]:
        from cockpit import server

        person, persona = self._who(body, pid)  # type: ignore[attr-defined]
        server._require_person(person, persona)
        return person, persona

    def _product(self, pid: str) -> Any:
        if pid == FACTORY_PID:
            raise _error(400, "Rihmasto's own records have no signal sources: pick a project")
        return self._project(pid)  # type: ignore[attr-defined]

    def get_square_signals(self, query: dict[str, Any], **_: object) -> Reply:
        pid = str(query.get("project") or "").strip() or None
        if pid:
            self._product(pid)
        filters = {k: str(query[k])[:80] for k in FILTERS if query.get(k)}
        return 200, signal_view.square(self.factory, pid, filters)

    def get_square_loop(self, **_: object) -> Reply:
        from kernel import signal_adapters as sa
        from kernel import signal_found as sf
        from kernel import signal_loop as sl

        # Rihmasto's own project by its tree alone (SW-perf-1: every product's whole detect ran for this)
        own = next((p for p in signal_view.products(self.factory) if sf.own(p)), None)
        recs, _ = sa.rihmasto_feedback(self.factory, own, {})
        git = sl.reader(own, True, recs)          # every record's commits and lines read once
        out = {}
        for r in recs:
            steps = sl.stages(own, r, own=True, git=git)
            out[r["id"]] = {"stages": steps, "summary": sl.summary(steps)}
        return 200, {"project": own.pid if own is not None else None, "items": out}

    def get_signal_sources(self, pid: str, query: dict[str, Any] | None = None, **_: object) -> Reply:
        from kernel import signal_find_dismiss as sfd
        from kernel import signal_found as sf

        if pid == FACTORY_PID:
            return 200, {"project": pid, "finds": [], "sources": [], "applies": {}, "said": OWN_RECORDS}
        p = self._project(pid)  # type: ignore[attr-defined]
        fresh = str((query or {}).get("fresh") or "") in ("1", "true", "yes")   # Look again (FR-SIG1-AC-12)
        got = sfd.look_again(self.factory, p) if fresh else sf.detect(self.factory, p)
        return 200, got | {"sources": signal_view._source_rows(p)}

    def post_signal_find_dismiss(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import signal_find_dismiss as sfd

        p = self._product(pid)
        person, persona = self._signal_signer(body, pid)
        try:
            return 200, sfd.dismiss_find(self.factory, p, _word(body, "source", 400), person=person, persona=persona,
                                         reason=_word(body, "reason", 300))
        except KeyError as exc:
            raise _error(404, str(exc.args[0])) from None
        except ss.SignalRefused as exc:
            raise _error(409, str(exc)) from None

    def post_signal_source(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        p = self._product(pid)
        person, persona = self._signal_signer(body, pid)
        key = _word(body, "source", 400)
        if not key:
            raise _error(400, "name the find to connect (its key, as the Square or Ask Rihma gives it)")
        try:
            return 200, ss.connect(self.factory, p, key, person=person, persona=persona)
        except ss.SignalRefused as exc:
            raise _error(409, str(exc)) from None

    def post_signal_source_read(self, pid: str, source: str, body: dict[str, Any], **_: object) -> Reply:
        p = self._product(pid)
        person, persona = self._signal_signer(body, pid)
        try:
            return 200, ss.read(self.factory, p, source, person=person, persona=persona)
        except KeyError as exc:
            raise _error(404, str(exc.args[0])) from None
        except ss.SignalRefused as exc:
            raise _error(409, str(exc)) from None

    def post_signal_source_stop(self, pid: str, source: str, body: dict[str, Any], **_: object) -> Reply:
        p = self._product(pid)
        person, persona = self._signal_signer(body, pid)
        try:
            return 200, {"source": ss.stop(self.factory, p, source, person=person, persona=persona,
                                           reason=_word(body, "reason", 300))}
        except KeyError as exc:
            raise _error(404, str(exc.args[0])) from None
        except ss.SignalRefused as exc:
            raise _error(409, str(exc)) from None

    def post_signal_theme_change(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        p = self._product(pid)
        person, persona = self._signal_signer(body, pid)
        theme = _word(body, "theme", 140)
        if not theme:
            raise _error(400, "name the theme to make a change from")
        try:
            return 201, st.to_change(self.factory, p, theme, person=person, persona=persona)
        except ss.SignalRefused as exc:
            raise _error(409, str(exc)) from None

    def get_signal_trace(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        ref = str(query.get("ref") or "").strip()[:200]
        if pid == FACTORY_PID or not ref:
            return 200, {"project": pid, "record": None,
                         "said": OWN_RECORDS if pid == FACTORY_PID else "name the signal to follow: ?ref=<source>:<id>"}
        p = self._project(pid)  # type: ignore[attr-defined]
        try:
            return 200, signal_view.trace(self.factory, p, ref)
        except KeyError as exc:
            raise _error(404, str(exc.args[0])) from None

    def get_try_build(self, pid: str, query: dict[str, Any], **_: object) -> Reply:
        if pid == FACTORY_PID:
            return 200, {"project": pid, "builds": [], "test_this": [], "known": [], "yours": [], "said": OWN_RECORDS}
        p = self._project(pid)  # type: ignore[attr-defined]
        person = str(query.get("person") or "").strip()[:200] or None
        return 200, signal_try.view(self.factory, p, str(query.get("build") or "") or None, person)

    def post_signal_mark(self, body: dict[str, Any], **_: object) -> Reply:
        from kernel import signals as ksignals

        ref, verdict = _word(body, "signal"), _word(body, "verdict", 20)
        where = _word(body, "project", 90)
        person, persona = self._signal_signer(body, where or FACTORY_PID)
        try:
            if ref.startswith(("S-", "held:S-")) and verdict in ("project", "move"):   # refused once routed (AC-14)
                from kernel import signal_move

                return 200, signal_move.move_held(self.factory, ref, to=_word(body, "to", 90), person=person,
                                                  persona=persona, why=_word(body, "reason", 300))
            if ref.startswith("S-"):
                return 200, {"signal": ksignals.mark(self.factory, ref, verdict=verdict, person=person,
                                                     persona=persona, reason=_word(body, "reason", 300),
                                                     project=_word(body, "to", 90) or None)}
            if verdict == "move" and where:   # to the project it is about (FR-SIG1-AC-14)
                from kernel import signal_move

                return 200, signal_move.move(self.factory, self._product(where), ref, to=_word(body, "to", 90),
                                             person=person, persona=persona, why=_word(body, "reason", 300))
            if verdict != "noise" or not where:
                raise _error(400, "a collected signal is marked noise or moved, on the project it is on (project)")
            return 200, st.mark_noise(self.factory, self._product(where), ref, person=person, persona=persona,
                                      reason=_word(body, "reason", 300))
        except KeyError as exc:
            raise _error(404, f"no signal {exc.args[0]}") from None
        except ss.SignalRefused as exc:
            raise _error(409, str(exc)) from None
        except ValueError as exc:
            raise _error(400, str(exc)) from None


__all__ = ["ROUTES", "SignalRoutes", "UNLOCKED"]
