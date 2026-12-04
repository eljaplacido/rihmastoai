"""Reading development on another machine: pulled over the person's own ssh, or imported by hand (FR-DEV3).

``pull`` pipes the probe (kernel/devprobe.py, its own text) to a constant interpreter there through
kernel/machine_ssh.py ``run_remote``, the one place that builds an ssh command line: batch mode, an unknown host key
refused, known_hosts never rewritten, no shared connection, no forwarding, the address after ``--``. The remote
command is a constant of ``INTERPRETER`` (``python3 -I -``); the probe's parameters (since, folders, harnesses)
travel inside the script as a JSON string literal the probe decodes, so a folder named ``'; import os #`` stays a
string. Nothing is installed or written there; the probe opens files read-only and runs git read-only.

A failed read keeps what was read before and says why: exit 255 is ssh's own verdict (kernel/reach.py), a missing
interpreter is ``no_python`` and anything else the probe said is ``probe_error``, each with its fix and a drafted ask
sent only on Confirm. Only ``_factory/devlive/pulls.json`` (when, verdict, counts) is kept besides the events; a read
writes no ledger record. ``import_lines`` takes the probe's ``--print`` file for a machine reached by hand: signed,
recorded with its counts only (``dev_imported``).
"""

from __future__ import annotations

import datetime as dt
import json
import re
import time
from pathlib import Path
from typing import Any

from kernel import devlive_contract as contract
from kernel import devlive_reading, devlive_store, devprobe, machine_ssh, machines
from kernel.canon import DecisionRefused

INTERPRETER = {"python3": ("python3", "-I", "-"), "python": ("python", "-I", "-"), "py": ("py", "-3", "-I", "-")}
TIMEOUT_S = 25
CACHE_S = 60
PULLS = "devlive/pulls.json"
PLACEHOLDER = "PARAMS_JSON = None"
IMPORTED = "dev_imported"
MAX_IMPORT = 1 << 20
NO_PYTHON = re.compile(r"command not found|is not recognized|Python was not found|No such file or directory|"
                       r"not found", re.IGNORECASE)
VERDICTS = {"no_python": "the machine answers, but the chosen Python is not there (3.8 or later is needed)",
            "probe_error": "the probe ran there and stopped with an error",
            "reading_off": "reading development on that machine is not turned on"}
FIXES = {"no_python": ["Install Python 3.8 or later for the account Rihmasto connects as",
                       "Or choose another interpreter there (python3, python, py -3) in Turn on reading",
                       "Or set up the relay there, or import a reading by hand"],
         "probe_error": ["Download the probe and run it there by hand (python devprobe.py --print) to see its error",
                         "Then Read now again, or import its output"]}


def script(params: dict[str, Any]) -> bytes:
    """The probe's own text with its one ``PARAMS_JSON = None`` line holding ``params`` as a JSON string literal."""
    text = Path(devprobe.__file__).read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    hits = [i for i, line in enumerate(lines) if line.startswith(PLACEHOLDER + " ") or line.rstrip() == PLACEHOLDER]
    if len(hits) != 1:
        raise RuntimeError("the probe's parameters line is not there exactly once")
    literal = json.dumps(json.dumps(params, ensure_ascii=True), ensure_ascii=True)
    lines[hits[0]] = f"PARAMS_JSON = {literal}\n"
    return "".join(lines).encode("utf-8")


def last_pull(factory: Any, name: str) -> dict[str, Any] | None:
    from kernel.store import read_json

    own = devlive_store.own(factory, False)
    doc = read_json(own.path(PULLS), {}) if own is not None else {}
    row = doc.get(str(name or "").lower()) if isinstance(doc, dict) else None
    return row if isinstance(row, dict) else None


def _keep(factory: Any, name: str, row: dict[str, Any]) -> None:
    from kernel.store import updating_json

    with updating_json(devlive_store.own(factory, True).path(PULLS), {}) as doc:
        doc[name] = row


def _params(factory: Any, m: dict[str, Any], reading: dict[str, Any]) -> dict[str, Any]:
    folders = []
    for p in factory.projects():
        try:
            folders += [f["path"] for f in devlive_reading.remote_folders(p) if f["machine"] == m["name"]]
        except (OSError, ValueError, KeyError):
            continue
    return {"since": _since(factory), "folders": sorted(set(folders))[:devprobe.MAX_FOLDERS],
            "harnesses": reading.get("harnesses") or list(devlive_reading.HARNESSES),
            "words": reading.get("words") or "summary", "deadline": devprobe.DEADLINE_S}


def _since(factory: Any) -> str:

    return contract.stamp(dt.datetime.now(dt.UTC) - dt.timedelta(days=contract.KEEP_DAYS))


def _verdict(got: dict[str, Any]) -> str:
    """A failed read's verdict: ssh's own (exit 255), no_python, or probe_error."""
    verdict = str(got.get("verdict"))
    if verdict in machine_ssh.NOT_ANSWERED or verdict in ("too_large", "host_key", "auth_denied", "session_reset"):
        return verdict
    if got.get("code") in (127, 9009) or NO_PYTHON.search(str(got.get("why") or "")):
        return "no_python"
    return "probe_error"


def fix(verdict: str, system: str, address: str = "") -> list[str]:
    return list(FIXES.get(verdict) or machine_ssh.fix(verdict, system, address))


def words(verdict: str) -> str:
    return VERDICTS.get(verdict) or machine_ssh.words(verdict)


def draft(m: dict[str, Any], verdict: str, steps: list[str]) -> dict[str, Any]:
    """The ask Rihma offers the agent there, sent only when the person confirms it."""
    agent = (m.get("agents") or ["agent"])[0]
    lines = "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))
    return {"to": agent, "machine": m["name"],
            "text": f"Rihmasto cannot read the development on {m['name']}: {words(verdict)}. Please, on "
                    f"{m['name']}:\n{lines}",
            "why": f"so Rihmasto can follow the work on {m['name']}", "expects": "done, or the error you see",
            "source": {"reach": verdict, "machine": m["name"]}}


def parse(out: bytes, *, name: str, person: str | None, now: float, words_kept: str,
          source: str = "ssh") -> dict[str, Any]:
    """The probe's JSON lines as stored records: ``{records, refused: [{line, why}], partial, error}``."""
    records, refused, partial, error = [], [], False, None
    for n, line in enumerate(out.decode("utf-8", "replace").splitlines(), 1):
        if not line.strip():
            continue
        try:
            raw = json.loads(line)
        except ValueError:
            refused.append({"line": n, "why": "not JSON"})
            continue
        if isinstance(raw, dict) and raw.get("partial") is True:
            partial = True
        elif isinstance(raw, dict) and "error" in raw and "v" not in raw:
            error = str(raw["error"])[:200]
        else:
            try:
                records.append(contract.normalise(raw, machine=name, person=person, source=source, now=now,
                                                  words=words_kept))
            except contract.Refused as exc:
                refused.append({"line": n, "why": str(exc)})
    return {"records": records, "refused": refused, "partial": partial, "error": error}


def _refuse_unless_on(factory: Any, name: str) -> tuple[dict[str, Any], dict[str, Any]]:
    m = machines.get(factory, name)
    if m is None:
        raise DecisionRefused(f"there is no machine {name!r}: add it in Settings, Machines first")
    reading = devlive_reading.reading_of(factory, m["name"])
    if m.get("reach") != "ssh":
        raise DecisionRefused(f"{m['name']} is not reached over ssh: set up the relay there, or import a reading")
    if not reading.get("on"):
        raise DecisionRefused(f"reading development on {m['name']} is not turned on: turn on reading first")
    return m, reading


def pull(factory: Any, name: str, *, runner: Any = None, now: float | None = None, force: bool = False,
         cached: bool = False) -> dict[str, Any]:
    """Read a machine's development now over ssh (a read: no approval, no record). ``cached``: a pull younger than
    ``CACHE_S`` is answered from pulls.json without ssh."""
    m, reading = _refuse_unless_on(factory, name)
    ts = time.time() if now is None else now
    last = last_pull(factory, m["name"])
    if cached and last and ts - float(last.get("epoch") or 0) < CACHE_S:
        return last | {"machine": m["name"], "cached": True}
    remote = " ".join(INTERPRETER.get(str(reading.get("interpreter")), INTERPRETER["python3"]))
    t0 = time.monotonic()
    got = machine_ssh.run_remote(m, remote, factory=factory, stdin=script(_params(factory, m, reading)),
                                 force=force, runner=runner, timeout=TIMEOUT_S,
                                 max_out=devprobe.MAX_OUT_BYTES + 64 * 1024)
    row: dict[str, Any] = {"at": contract.stamp(dt.datetime.fromtimestamp(ts, dt.UTC)), "epoch": ts,
                           "ms": int((time.monotonic() - t0) * 1000)}
    if got["ok"]:
        read = parse(got["out"], name=m["name"], person=reading.get("whose"), now=ts,
                     words_kept=str(reading.get("words") or "summary"))
        kept = devlive_store.add(factory, m["name"], read["records"], now=ts)
        verdict = "probe_error" if read["error"] and not read["records"] else "ok"
        row.update(verdict=verdict, events=len(read["records"]), accepted=kept["accepted"],
                   refused=len(read["refused"]), partial=read["partial"], why=read["error"])
    else:
        verdict = _verdict(got)
        row.update(verdict=verdict, events=0, accepted=0, refused=0, partial=False,
                   why=got.get("why") or words(verdict))
    if row["verdict"] != "ok":
        row["fix"] = fix(row["verdict"], str(m.get("os") or "unknown"))
        row["draft"] = draft(m, row["verdict"], row["fix"])
    _keep(factory, m["name"], row)
    return row | {"machine": m["name"], "cached": False, "said": said(m["name"], row)}


def said(name: str, row: dict[str, Any]) -> str:
    if row.get("verdict") == "ok":
        part = " (partial: the machine had more than Rihmasto reads at once)" if row.get("partial") else ""
        return f"Read {name}: {row.get('events', 0)} events, {row.get('accepted', 0)} new{part}."
    return f"Could not read {name}: {words(str(row.get('verdict')))}."


def import_lines(factory: Any, name: str, body: bytes, *, person: str, persona: str) -> dict[str, Any]:
    """The probe's ``--print`` output for a machine, imported by a person (developer or IT; in a team IT): validated
    line by line, redacted again, kept for that machine, recorded with its counts only."""
    from kernel.people import is_person

    if not is_person(person):
        raise DecisionRefused("an import is signed by a named person")
    allowed = machines.editors(factory)
    if persona not in allowed:
        raise DecisionRefused(f"a reading is imported by {' or '.join(allowed)}, not {persona}")
    m = machines.get(factory, name)
    if m is None:
        raise DecisionRefused(f"there is no machine {name!r}: add it in Settings, Machines first")
    if len(body) > MAX_IMPORT:
        raise ValueError("an import is at most 1 MB: run the probe with --since-hours 24")
    ts = time.time()
    reading = devlive_reading.reading_of(factory, m["name"])
    read = parse(body, name=m["name"], person=reading.get("whose") or person, now=ts,
                 words_kept=str(reading.get("words") or "summary"), source="import")
    kept = devlive_store.add(factory, m["name"], read["records"], now=ts)
    sessions = len({r["session"] for r in read["records"] if r.get("session")})
    devlive_store.own(factory, True).log(IMPORTED, {"machine": m["name"], "events": kept["accepted"],
                                                    "sessions": sessions, "refused": len(read["refused"]),
                                                    "person": person, "persona": persona})
    return {"machine": m["name"], "accepted": kept["accepted"], "duplicates": kept["duplicates"],
            "sessions": sessions, "refused": read["refused"][:50],
            "said": f"Imported {kept['accepted']} events of {sessions} sessions for {m['name']}"
                    + (f"; {len(read['refused'])} lines refused" if read["refused"] else "") + "."}


__all__ = ["CACHE_S", "INTERPRETER", "TIMEOUT_S", "draft", "fix", "import_lines", "last_pull", "parse", "pull",
           "said", "script", "words"]
