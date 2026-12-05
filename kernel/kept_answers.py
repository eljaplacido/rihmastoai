"""Answers kept while what they were read from stands, per project (FR-PRF1).

The owner's real home has sixteen projects: measuring every area on every one took 15 to 70 seconds, and the
scorecard, the suggested fixes, Context health and Connections each measured again after a minute, or after any
project's ledger changed. This module keeps an answer with the **mark** of what it was read from, so one project's
write measures that project again and no other:

- ``project_mark(project)``: the size and time of every file and folder at the top of the project's folder (a
  signed write appends to its ledger; a record is written atomically, which touches its folder), the commit its
  mirror's default branch is at and the commit its main folder is at (read from git's own files, no git process),
  with the home's own settings (``home_mark``: the top of the home and of the factory's own records, but the
  folders and the ledger that change on every minute's tick, automation run, signed write or sign-in);
- ``Kept.get(key, mark, make)``: the kept answer when its mark is the same and it is younger than ``fresh_s``;
  a kept answer with the same mark but older is served when the caller allows (``stale_ok``) and measured again in
  the background, so the next read has it; a different mark, an answer older than ``max_s`` or ``fresh`` measures
  now. Two readers asking for the same thing at once wait for one measure (never two);
- each answer says when it was measured (``Got.measured_at``), so a page shows how old it is and never shows an
  older answer as fresh.

What changes outside Rihmasto and touches none of these (a file edited in a folder, a CI run on GitHub) shows
within ``fresh_s``. Reading only: nothing here writes a file.
"""

from __future__ import annotations

import queue
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FRESH_S = 300.0
MAX_S = 3600.0
WAIT_S = 600.0
# The home's folders that change without any setting changing: the automations' minute tick, sign-ins, jobs,
# exports and the ledgers' tamper-evident heads (cockpit/heads.json, written on every signed write). A change there
# is read by the areas within FRESH_S, never by measuring every project again. Which automations are set is a
# setting (AUTOMATIONS, never their minute's tick): setting, editing or pausing one changes what the scorecard's
# areas, the fixes and Insights say, so those answers take it into their mark (``home_mark(automations=True)``).
QUIET = {"projects", "_cockpit", "cockpit", "automations", "jobs", "snapshots", "exports", "lanes", "worktrees",
         "heal"}
AUTOMATIONS = ("automations", "automations.json")


def _stats(folder: Path, skip: set[str] | frozenset[str] = frozenset()) -> tuple[Any, ...]:
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return ()
    out = []
    for e in entries:
        if e.name in skip or e.name.endswith((".lock", ".tmp")):
            continue
        try:
            st = e.stat()
        except OSError:
            continue
        out.append((e.name, st.st_mtime_ns, st.st_size))
    return tuple(out)


def _ref(git: Path, ref: str) -> str | None:
    try:
        return (git / ref).read_text(encoding="utf-8").strip()
    except OSError:
        pass
    try:
        lines = (git / "packed-refs").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    return next((line.split()[0] for line in lines if line.endswith(" " + ref)), None)


def _git_dirs(folder: Path) -> tuple[Path, Path]:
    """(the folder holding HEAD, the folder holding the refs): a checkout's .git, a worktree's own and its common
    folder, or a bare mirror itself."""
    dot = folder / ".git"
    if dot.is_file():
        try:
            own = Path(dot.read_text(encoding="utf-8").strip().removeprefix("gitdir:").strip())
            common = own / (own / "commondir").read_text(encoding="utf-8").strip()
        except OSError:
            return dot, dot
        return own, common
    git = dot if dot.is_dir() else folder
    return git, git


def head(repo: Path | str | None) -> str | None:
    """The commit a repository's HEAD is at, read from git's files (a checkout, a worktree, or a bare mirror)."""
    if not repo:
        return None
    own, common = _git_dirs(Path(repo))
    try:
        text = (own / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not text.startswith("ref:"):
        return text or None
    ref = text[5:].strip()
    return _ref(own, ref) or _ref(common, ref)


def _main_folder(project: Any) -> str | None:
    try:
        meta = project.meta
        if meta.get("source_kind") == "attached":
            return (meta.get("attached") or {}).get("repo")
        adopted = project.read("adopted.json", {}) or {}
        return adopted.get("source") or meta.get("upstream")
    except (OSError, ValueError, AttributeError):
        return None


def home_mark(factory: Any, *, automations: bool = False) -> tuple[Any, ...]:
    """The home's own settings: the top of the home (but its quiet folders), the factory's own records (but its
    ledger: every automation's run is logged there, and what it changed is in the project's own records), IT's
    data, the automations set when the answer reads them, and the day (what is judged by its age in days, a scan a
    week old, is judged again the next day)."""
    home = Path(factory.home)
    return (_stats(home, QUIET), _stats(home / "projects" / "_factory", {"ledger.jsonl"}), _stats(home / "itdata"),
            _stat(home.joinpath(*AUTOMATIONS)) if automations else None, str(factory.clock.stamp())[:10])


def _stat(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def project_mark(project: Any, home: tuple[Any, ...] | None = None) -> tuple[Any, ...]:
    """What a project's answers are read from (see the module's notes), with the home's own settings."""
    main = _main_folder(project)
    return (_stats(project.dir), head(project.path("repo.git")),
            head(main) if main and "://" not in str(main) else None,
            home_mark(project.factory) if home is None else home)


def stamp_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


@dataclass(frozen=True)
class Got:
    """A kept answer: its value, its mark, when it was measured (monotonic, and as a UTC stamp) and whether it is
    older than its fresh time (served while a new measure runs in the background)."""

    value: Any
    mark: Hashable
    at: float
    measured_at: str
    stale: bool = False


class Kept:
    """Answers by key, each kept with its mark (see the module's notes)."""

    def __init__(self, name: str, *, fresh_s: float = FRESH_S, max_s: float = MAX_S, size: int = 2048) -> None:
        self.name, self.fresh_s, self.max_s, self.size = name, fresh_s, max_s, size
        self._kept: OrderedDict[Hashable, Got] = OrderedDict()
        self._making: dict[Hashable, threading.Event] = {}
        self._lock = threading.Lock()
        _ALL.append(self)

    def peek(self, key: Hashable) -> Got | None:
        with self._lock:
            return self._kept.get(key)

    def _usable(self, got: Got | None, mark: Hashable, stale_ok: bool) -> Got | None:
        if got is None or got.mark != mark:
            return None
        age = time.monotonic() - got.at
        if age <= self.fresh_s:
            return got
        return Got(got.value, got.mark, got.at, got.measured_at, stale=True) if stale_ok and age <= self.max_s else None

    def get(self, key: Hashable, mark: Hashable, make: Callable[[], Any], *, fresh: bool = False,
            stale_ok: bool = False) -> Got:
        """The answer for ``key`` under ``mark``: kept, kept and refreshed in the background, or measured now."""
        if not fresh:
            got = self._usable(self.peek(key), mark, stale_ok)
            if got is not None:
                if got.stale:
                    refresh(self, key, mark, make)
                return got
        return self._make(key, mark, make, fresh)

    def serve(self, key: Hashable, mark: Hashable, make: Callable[[], Any], *, also: tuple[Hashable, ...] = ()) -> Got:
        """Stale while it is measured again: the answer for ``key`` under ``mark`` as ``get`` serves it (stale
        allowed); else the newest kept answer for ``key``, or for the first of ``also`` that has one, under any mark
        and of any age, served stale (with when it was measured) while ``key`` is measured again in the background.
        Measured now only when nothing at all is kept."""
        got = self._usable(self.peek(key), mark, True)
        if got is not None:
            if got.stale:
                refresh(self, key, mark, make)
            return got
        last = next((g for g in map(self.peek, (key, *also)) if g is not None), None)
        if last is None:
            return self._make(key, mark, make, False)
        refresh(self, key, mark, make)
        return Got(last.value, last.mark, last.at, last.measured_at, stale=True)

    def _make(self, key: Hashable, mark: Hashable, make: Callable[[], Any], fresh: bool) -> Got:
        with self._lock:
            waiting = self._making.get(key)
            if waiting is None:
                self._making[key] = threading.Event()
        if waiting is not None:            # another reader measures it now: its answer is this one's
            waiting.wait(WAIT_S)
            got = self.peek(key)
            if got is not None and got.mark == mark and (not fresh or time.monotonic() - got.at <= 1.0):
                return got
            return self.put(key, mark, make())
        try:
            return self.put(key, mark, make())
        finally:
            with self._lock:
                done = self._making.pop(key, None)
            if done is not None:
                done.set()

    def put(self, key: Hashable, mark: Hashable, value: Any) -> Got:
        got = Got(value, mark, time.monotonic(), stamp_now())
        with self._lock:
            self._kept[key] = got
            self._kept.move_to_end(key)
            while len(self._kept) > self.size:
                self._kept.popitem(last=False)
        return got

    def rows(self) -> list[tuple[Hashable, Got]]:
        """Every kept answer with its key (a snapshot, cockpit/kept_snapshot.py)."""
        with self._lock:
            return list(self._kept.items())

    def restore(self, key: Hashable, mark: Hashable, value: Any, measured_at: str) -> None:
        """Keep an answer read back from a snapshot: it says the time it was measured and is past its fresh time,
        so it is served at once and measured again; one already kept here is never replaced."""
        got = Got(value, mark, time.monotonic() - self.fresh_s - 1.0, measured_at)
        with self._lock:
            self._kept.setdefault(key, got)

    def keep(self, key: Hashable, mark: Hashable, value: Any, since: Got) -> Got:
        """Keep a value patched from an older answer under a new mark: it keeps that answer's time (never shown as
        measured now) and reads as stale until it is measured whole again."""
        got = Got(value, mark, since.at, since.measured_at, stale=True)
        with self._lock:
            self._kept[key] = got
            self._kept.move_to_end(key)
        return got

    def busy(self, key: Hashable) -> bool:
        with self._lock:
            return key in self._making

    def forget(self) -> None:
        with self._lock:
            self._kept.clear()


_ALL: list[Kept] = []
_queue: queue.Queue[tuple[Kept, Hashable, Hashable, Callable[[], Any]]] = queue.Queue()
_pending: set[tuple[int, Hashable]] = set()
_pending_lock = threading.Lock()
_worker: threading.Thread | None = None


def refresh(kept: Kept, key: Hashable, mark: Hashable, make: Callable[[], Any]) -> None:
    """Measure ``key`` again in the background (once, however often it is asked for meanwhile)."""
    global _worker
    with _pending_lock:
        if (id(kept), key) in _pending:
            return
        _pending.add((id(kept), key))
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_work, name="rihmasto-kept-refresh", daemon=True)
            _worker.start()
    _queue.put((kept, key, mark, make))


def _work() -> None:
    while True:
        kept, key, mark, make = _queue.get()
        try:
            kept._make(key, mark, make, True)
        except Exception:   # noqa: BLE001 - a failed refresh keeps the answer it had; the next read measures again
            pass
        finally:
            with _pending_lock:
                _pending.discard((id(kept), key))


def idle(timeout: float = 30.0) -> bool:
    """Whether every background refresh is done (tests wait on it)."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        with _pending_lock:
            if not _pending:
                return True
        time.sleep(0.02)
    return False


def forget_all() -> None:
    """Drop every kept answer (tests, or after a change Rihmasto cannot see)."""
    for kept in _ALL:
        kept.forget()


__all__ = ["FRESH_S", "Got", "Kept", "MAX_S", "forget_all", "head", "home_mark", "idle", "project_mark", "refresh",
           "stamp_now"]
