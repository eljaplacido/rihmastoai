"""Which Gnomon release is newest, read from where Gnomon is released (FR-TM3-AC-9).

Rihmasto tracks Gnomon's latest release. Its doctor (kernel/doctor.py) used to recommend a fixed version; now the
recommendation is the newest release tag of Gnomon's public release repository, read with ``git ls-remote --tags``
(no clone, no credentials), with the shipped ``RECOMMENDED_GNOMON`` as its floor.

- The source is a platform-wide setting: ``RIHMASTO_GNOMON_RELEASES`` when set, else the ``source`` kept in the
  home's ``_gnomon/latest.json``, else Gnomon's public release repository (``DEFAULT_SOURCE``);
- the answer is kept in the factory home (``_gnomon/latest.json``: version, read_at, source) and read again by
  itself once it is a day old, when the cockpit or Ask Rihma reads it (``latest(refresh=True)``), or at once when a
  person presses Check now (``check``);
- offline, or a source that cannot be read, is **not measured**: the last value read is said with when it was
  read, never a failure and never a guess.

``compare`` says whether the installed Gnomon is the latest; ``behind`` names the projects whose recorded Gnomon
runs (``gnomon_run`` in their ledgers) used an older release. Reading the cache writes nothing; only a read of the
releases writes the cache, and never a ledger record (a public tag is no decision).
"""

from __future__ import annotations

import datetime as dt
import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel.store import read_json, write_json

SOURCE_ENV = "RIHMASTO_GNOMON_RELEASES"
DEFAULT_SOURCE = "https://github.com/eljaplacido/gnomonharness"
FILE = Path("_gnomon") / "latest.json"
MAX_AGE_HOURS = 24
RETRY_HOURS = 1        # a read that failed (offline) is tried again after an hour, not on every read
TIMEOUT = 15
Fetch = Callable[[str], str]


def _path(home: Any) -> Path:
    return Path(home) / FILE


def cached(home: Any) -> dict[str, Any]:
    """The last value read (version, read_at, source), or {} when none was read here. Reads only."""
    try:
        got = read_json(_path(home), {})
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def source(home: Any) -> str:
    """Where the newest release is read: the variable, the home's setting, else Gnomon's public repository."""
    return os.environ.get(SOURCE_ENV) or str(cached(home).get("source_setting") or "") or DEFAULT_SOURCE


def ls_remote(src: str) -> str:
    """``git ls-remote --tags <src>``'s output; an OSError when git cannot read it."""
    try:
        proc = subprocess.run(["git", "ls-remote", "--tags", src], capture_output=True, text=True, timeout=TIMEOUT,
                              encoding="utf-8", errors="replace",
                              env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": ""})
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise OSError(f"git ls-remote could not run: {exc}") from None
    if proc.returncode != 0:
        raise OSError((proc.stderr or "").strip()[:200] or f"git ls-remote exited {proc.returncode}")
    return proc.stdout or ""


def newest(listing: str) -> str | None:
    """The newest release version among the tags a listing names (a pre-release never counts as the latest)."""
    from kernel.doctor import parse_version, version_key

    found = []
    for line in (listing or "").splitlines():
        ref = line.split("\t")[-1].strip().removesuffix("^{}")
        if not ref.startswith("refs/tags/"):
            continue
        parsed = parse_version(ref.removeprefix("refs/tags/"))
        if parsed and not parsed["prerelease"]:
            found.append(parsed["version"])
    return max(found, key=version_key) if found else None


def _age_hours(stamp: Any, now: dt.datetime) -> float | None:
    try:
        at = dt.datetime.fromisoformat(str(stamp or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return (now - at).total_seconds() / 3600


def due(kept: dict[str, Any], now: dt.datetime) -> bool:
    """Whether the releases are read again: never read, or the value is older than a day, and no try in the last
    hour (offline is not retried on every read)."""
    tried = _age_hours(kept.get("tried_at"), now)
    if tried is not None and tried < RETRY_HOURS:
        return False
    read = _age_hours(kept.get("read_at"), now)
    return not kept.get("version") or read is None or read > MAX_AGE_HOURS


def latest(factory: Any, fetch: Fetch | None = None, *, refresh: bool = False) -> dict[str, Any]:
    """The newest Gnomon release, as kept. With ``refresh`` (the cockpit's read, Ask Rihma) the source is read again
    when the kept value is a day old or was never read (``due``); Check now (``check``) reads it always. Without
    ``refresh`` nothing is read and nothing written."""
    kept = cached(factory.home)
    if refresh and due(kept, factory.clock.now()):
        return check(factory, fetch)
    return _said(kept, source(factory.home))


def check(factory: Any, fetch: Fetch | None = None) -> dict[str, Any]:
    """Read the source now (Check now) and keep what it says; offline keeps the last value and says not measured."""
    kept, src = cached(factory.home), source(factory.home)
    try:
        version = newest((fetch or ls_remote)(src))
        why = None if version else f"{src} lists no release tag"
    except OSError as exc:
        version, why = None, f"{src} could not be read from here: {exc}"
    stamp = factory.clock.stamp()
    if version:
        kept = {**kept, "version": version, "read_at": stamp, "source": src, "why": None}
    else:
        kept = {**kept, "tried_at": stamp, "why": why, "source": kept.get("source") or src}
    write_json(_path(factory.home), kept)
    return _said(kept, src)


def _said(kept: dict[str, Any], src: str) -> dict[str, Any]:
    version, at = kept.get("version"), kept.get("read_at")
    measured = bool(version) and not kept.get("why")
    if version and measured:
        line = f"Gnomon's latest release is {version} (read {at} from {kept.get('source') or src})."
    elif version:
        line = (f"Not measured just now ({kept.get('why')}); the last value read is {version}, on {at}.")
    else:
        line = ("Not measured: " + (kept.get("why") or "the latest release was never read here") +
                ". Check now reads it.")
    return {"version": version, "read_at": at, "source": kept.get("source") or src, "measured": measured,
            "tried_at": kept.get("tried_at"), "why": kept.get("why"), "line": line, "scope": "platform"}


def compare(installed: str | None, newest_version: str | None) -> dict[str, Any]:
    """Whether the installed Gnomon is the latest: up_to_date, behind, ahead, or not measured."""
    from kernel.doctor import version_key

    if not installed or not newest_version:
        return {"state": "not_measured", "said": "not measured: " + ("Gnomon's version is not known here" if
                                                                    not installed else "the latest is not known")}
    a, b = version_key(installed), version_key(newest_version)
    if a < b:
        return {"state": "behind", "said": f"Gnomon {installed} is installed; {newest_version} is the latest"}
    if a > b:
        return {"state": "ahead", "said": f"Gnomon {installed} is newer than the latest release read"}
    return {"state": "up_to_date", "said": f"Gnomon {installed} is the latest release"}


def behind(factory: Any, newest_version: str | None) -> list[dict[str, Any]]:
    """The projects whose most recent recorded Gnomon run used an older release than ``newest_version``."""
    from kernel.doctor import parse_version, version_key

    if not newest_version:
        return []
    out = []
    for p in factory.projects():
        if str(p.pid).startswith("_"):
            continue
        try:
            runs = p.ledger().of_kind("gnomon_run")
        except (OSError, ValueError):
            continue
        build = next((str((r["event"].get("payload") or {}).get("harness") or "") for r in reversed(runs)
                      if (r["event"].get("payload") or {}).get("harness")), "")
        parsed = parse_version(build)
        if parsed and version_key(parsed["version"]) < version_key(newest_version):
            out.append({"project": p.pid, "title": p.meta.get("title") or p.pid, "ran": parsed["version"]})
    return out


def standing(factory: Any, got: dict[str, Any]) -> dict[str, Any]:
    """The latest read beside the Gnomon installed here, and the projects that ran an older one: platform-wide."""
    from kernel.doctor import gnomon_version

    installed = gnomon_version(timeout=10).get("version")
    return {"latest": got, "installed": installed, "compare": compare(installed, got["version"]),
            "behind": behind(factory, got["version"]), "scope": "platform"}


def recommended(home: Any, floor: str) -> tuple[str, dict[str, Any]]:
    """The version the doctor recommends: the newest release read here, never below ``floor``; with its reading."""
    from kernel.doctor import version_key

    kept = cached(home)
    version = kept.get("version")
    try:
        best = version if version and version_key(version) > version_key(floor) else floor
    except ValueError:
        best = floor
    return best, {"latest": version, "read_at": kept.get("read_at"), "source": kept.get("source") or source(home),
                  "floor": floor, "measured": bool(version)}


__all__ = ["DEFAULT_SOURCE", "behind", "cached", "check", "compare", "latest", "due", "newest", "recommended", "source"]
