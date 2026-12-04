"""The cockpit's routes that act on the Square's signals and themes (FR-SGA1), every one signed by a named person and
logged in the project's ledger:

- ``POST /api/projects/{pid}/signals/told`` ``{signal, how}``: the person who reported it was told, and how;
- ``POST /api/projects/{pid}/signals/reopen`` ``{signal, why}``: a fixed or closed signal still happens;
- ``POST /api/projects/{pid}/signals/unmark`` ``{signal, why}``: a signal marked noise is not noise after all
  (kernel/signal_marks.py);
- ``POST /api/projects/{pid}/signal-themes/rename`` ``{theme, label}``, ``.../merge`` ``{theme, into}`` and
  ``.../noise`` ``{theme, reason, undo?}``: a theme renamed, merged or marked noise (kernel/signal_theme_edits.py);
- ``POST /api/projects/{pid}/signal-themes/change-all`` ``{themes?}``: one change per open theme, in one batch
  (kernel/signal_theme_all.py);
- ``POST /api/projects/{pid}/try/verdict`` ``{signal, build, verdict: confirm|reopen, words?}``: a tester's verdict
  on a fix in a build (kernel/signal_try_verdict.py).

An unknown signal is 404; what the records refuse (nothing to reopen, a theme covered by an open change, an item not
fixed in that build) is 409 with why.
"""

from __future__ import annotations

from typing import Any, Callable

from kernel import signal_marks
from kernel import signal_sources as ss
from kernel import signal_theme_all, signal_theme_edits
from kernel import signal_try_verdict as tv

PID = r"(?P<pid>_factory|[a-z0-9][a-z0-9-]{0,80})"   # as the server's own (cockpit/server.py PID)
ROUTES = [
    ("POST", rf"/api/projects/{PID}/signals/told", "post_signal_told"),
    ("POST", rf"/api/projects/{PID}/signals/reopen", "post_signal_reopen"),
    ("POST", rf"/api/projects/{PID}/signals/unmark", "post_signal_unmark"),
    ("POST", rf"/api/projects/{PID}/signal-themes/rename", "post_signal_theme_rename"),
    ("POST", rf"/api/projects/{PID}/signal-themes/merge", "post_signal_theme_merge"),
    ("POST", rf"/api/projects/{PID}/signal-themes/noise", "post_signal_theme_noise"),
    ("POST", rf"/api/projects/{PID}/signal-themes/change-all", "post_signal_themes_change_all"),
    ("POST", rf"/api/projects/{PID}/try/verdict", "post_try_verdict"),
]
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _word(body: dict[str, Any], key: str, limit: int = 200) -> str:
    v = body.get(key)
    return v.strip()[:limit] if isinstance(v, str) else ""


def _named(body: dict[str, Any], key: str, what: str, limit: int = 200) -> str:
    got = _word(body, key, limit)
    if not got:
        raise _error(400, f"name the {what} ({key})")
    return got


def _run(act: Callable[[], dict[str, Any]], status: int = 200) -> Reply:
    try:
        return status, act()
    except KeyError as exc:
        raise _error(404, str(exc.args[0])) from None
    except ss.SignalRefused as exc:
        raise _error(409, str(exc)) from None


class SignalActRoutes:
    """Mixed into the Square's routes (cockpit/signal_routes.py): it has ``factory``, ``_product`` and
    ``_signal_signer``."""

    factory: Any
    _product: Callable[[str], Any]
    _signal_signer: Callable[[dict[str, Any], str], tuple[str, str]]

    def _acting(self, pid: str, body: dict[str, Any]) -> tuple[Any, str, str]:
        p = self._product(pid)
        person, persona = self._signal_signer(body, pid)
        return p, person, persona

    def post_signal_told(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        p, person, persona = self._acting(pid, body)
        ref = _named(body, "signal", "signal the person was told about")
        return _run(lambda: signal_marks.told(self.factory, p, ref, person=person, persona=persona,
                                              how=_word(body, "how", 400)))

    def post_signal_reopen(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        p, person, persona = self._acting(pid, body)
        ref = _named(body, "signal", "signal that still happens")
        return _run(lambda: signal_marks.reopen(self.factory, p, ref, person=person, persona=persona,
                                                why=_word(body, "why", 300)))

    def post_signal_unmark(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        p, person, persona = self._acting(pid, body)
        ref = _named(body, "signal", "signal that is not noise")
        return _run(lambda: signal_marks.unmark_noise(self.factory, p, ref, person=person, persona=persona,
                                                      why=_word(body, "why", 300)))

    def post_signal_theme_rename(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        p, person, persona = self._acting(pid, body)
        theme = _named(body, "theme", "theme to rename", 140)
        return _run(lambda: signal_theme_edits.rename(self.factory, p, theme, _word(body, "label", 120),
                                                      person=person, persona=persona))

    def post_signal_theme_merge(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        p, person, persona = self._acting(pid, body)
        theme, into = _named(body, "theme", "theme to merge", 140), _named(body, "into", "theme to merge into", 140)
        return _run(lambda: signal_theme_edits.merge(self.factory, p, theme, into, person=person, persona=persona))

    def post_signal_theme_noise(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        p, person, persona = self._acting(pid, body)
        theme = _named(body, "theme", "theme that is noise", 140)
        if body.get("undo") is True:
            return _run(lambda: signal_theme_edits.unmark(self.factory, p, theme, person=person, persona=persona))
        return _run(lambda: signal_theme_edits.mark_noise(self.factory, p, theme, person=person, persona=persona,
                                                          reason=_word(body, "reason", 300)))

    def post_signal_themes_change_all(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        p, person, persona = self._acting(pid, body)
        named = body.get("themes")
        keys = [str(k)[:140] for k in named][:40] if isinstance(named, list) else None
        return _run(lambda: signal_theme_all.to_changes(self.factory, p, person=person, persona=persona, keys=keys),
                    201)

    def post_try_verdict(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        p, person, persona = self._acting(pid, body)
        ref, build = _named(body, "signal", "report you tried"), _named(body, "build", "build you tried", 40)
        verdict = _word(body, "verdict", 20)
        if verdict == "confirm":
            return _run(lambda: tv.confirm(self.factory, p, ref, build=build, person=person, persona=persona))
        if verdict == "reopen":
            return _run(lambda: tv.reopen(self.factory, p, ref, build=build, person=person, persona=persona,
                                          words=_word(body, "words", 1000)), 201)
        raise _error(400, "the verdict is confirm (it works now) or reopen (still broken, in your words)")


__all__ = ["ROUTES", "SignalActRoutes"]
