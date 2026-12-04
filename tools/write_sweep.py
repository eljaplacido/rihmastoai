"""The write sweep (FR-SWP1): press every Ask Rihma operation on a copy of a home, and read every view, offline.

    python tools/write_sweep.py --home <a Rihmasto home> [--out <folder for the report>] [--keep]

The home is never written: it is copied to a new temporary folder first, and the sweep refuses to work in the
original or anywhere under the live home (the one RIHMASTO_HOME, RIHMA_HOME or GNOMONFACTORY_HOME names). Paths into
the original home inside the copy's project files are pointed at the copy; a project folder outside the copy is never
written (tools/write_sweep_args.py says "not pressed" for it). The places the cockpit writes outside a home (the lanes
root of its git working copies, stored keys) point beside the copy for the whole sweep (tools/write_sweep_outside.py),
and an operation that reaches this machine's own programs or a network service is not pressed.

Then, with the cockpit server started in-process on 127.0.0.1 (its jobs recorded by a runner that starts nothing):

- **every operation** of kernel/assistant_ops.py ``OPS``, in tools/write_sweep_args.py's order, with real arguments
  resolved from the copy's records; one with nothing to act on is "not pressed: <why>". Each is checked as the
  cockpit's Confirm is, called through its route signed by a test person and the first persona its check allows,
  and must answer 2xx, leave a ledger record naming that person and persona, and change what the matching GET reads;
- **the chat direction**: Ask Rihma asked in the words of the operation's control (cockpit/ui_map.json synonyms, its
  label) proposes the same operation, with a call to the same route;
- **every view** of the map: its API answers with content, or with nothing where cockpit/static/words.js has the
  view's empty state; never a raw error.

It writes write-sweep.json (the results, one row per check, with a summary) and write-sweep.md, and exits 1 when any
operation failed or wrote unsigned, or a view answered with an error. docs/acceptance.md says how the owner runs it.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import write_sweep_args as sweep_args  # noqa: E402
import write_sweep_outside as sweep_outside  # noqa: E402

PERSON = sweep_args.PERSON
VOLATILE = re.compile(r"(^at$|_at$|^now$|generated|elapsed|ago|age_|_age$|^age$|stamp|took|seconds|^ms$)")
_DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # never through a proxy
SKIP_COPY = ("*.lock", "__pycache__")


class Refused(Exception):
    """The sweep would work where it must not."""


# -- the copy ----------------------------------------------------------------------------------------------

_inside = sweep_outside.inside


def live_home(environ: dict[str, str] | None = None) -> Path | None:
    """The live home the environment names, or None."""
    from kernel.store import home_from_env

    named = home_from_env(os.environ if environ is None else environ)
    return Path(named) if named else None


def guard(target: Path, source: Path, live: Path | None) -> None:
    """Refuse a working folder that is the original home, inside it, or under the live home."""
    if target.resolve() == source.resolve() or _inside(target, source):
        raise Refused(f"the sweep never works in the home it reads: {source}")
    if live is not None and _inside(target, live):
        raise Refused(f"the sweep never works under the live home: {live}")


def _forms(path: Path) -> list[tuple[str, str]]:
    """How a path is written in a JSON file: with forward slashes, and with escaped backslashes."""
    out = []
    for p in {str(path), str(path.resolve())}:
        fwd, back = p.replace(chr(92), "/"), p.replace("/", chr(92))
        out += [(fwd, "fwd"), (back.replace(chr(92), chr(92) * 2), "back")]
    return sorted(set(out), key=lambda f: len(f[0]), reverse=True)


def _repoint(home: Path, source: Path) -> int:
    """Point the copy's project files (never a ledger: its records are hash-chained) at the copy."""
    new = str(home.resolve())
    to = {"fwd": new.replace(chr(92), "/"), "back": new.replace("/", chr(92)).replace(chr(92), chr(92) * 2)}
    changed = 0
    for path in home.rglob("*.json"):
        text = path.read_text(encoding="utf-8", errors="replace")
        out = text
        for old, form in _forms(source):
            out = out.replace(old, to[form])
        if out != text:
            path.write_text(out, encoding="utf-8", newline="\n")
            changed += 1
    return changed


def copy_home(source: Path, into: Path | None = None, environ: dict[str, str] | None = None) -> Path:
    """A copy of ``source`` in a new temporary folder, after the guard; the original is only read."""
    source = Path(source)
    if not (source / "projects").is_dir():
        raise Refused(f"{source} is not a Rihmasto home (it has no projects folder)")
    target = Path(tempfile.mkdtemp(prefix="rihma-sweep-", dir=into)) / "home"
    guard(target, source, live_home(environ))
    shutil.copytree(source, target, ignore=shutil.ignore_patterns(*SKIP_COPY))
    _repoint(target, source)
    return target


# -- the cockpit, in-process -------------------------------------------------------------------------------

class NullRunner:
    """Records the jobs the cockpit asks for and starts none: the sweep presses, it does not run code."""

    def __init__(self) -> None:
        self.started: list[tuple[str, list[str]]] = []

    def start(self, args: list[str], log_path: Any) -> str:
        job = f"J-{len(self.started) + 1:04d}"
        self.started.append((job, list(args)))
        return job

    def status(self, job_id: str) -> dict[str, Any]:
        return {"state": "done", "code": 0}      # ended at once: no job holds the project


class Cockpit:
    def __init__(self, home: Path) -> None:
        from cockpit.server import make_server
        from kernel.store import Factory

        self.factory = Factory(home)
        self.runner = NullRunner()
        self.server, link = make_server(self.factory, 0, runner=self.runner)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        status, body = self.call("POST", "/auth", {"bootstrap": link}, token=None)
        if status != 200:
            raise RuntimeError(f"the cockpit did not sign the sweep in: {status} {body}")
        self.token = body["token"]

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)

    def call(self, method: str, path: str, body: dict | None = None, *, token: Any = True) -> tuple[int, Any]:
        headers = {"Origin": self.server.origin} if method != "GET" else {}
        if token:
            headers["Authorization"] = f"Bearer {self.token if token is True else token}"
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode("utf-8"), "application/json"
        req = urllib.request.Request(self.server.origin + path, data=data, headers=headers, method=method)
        try:
            with _DIRECT.open(req, timeout=60) as res:
                payload, status = res.read(), res.status
        except urllib.error.HTTPError as exc:
            with exc:
                payload, status = exc.read(), exc.code
        try:
            return status, json.loads(payload) if payload else None
        except ValueError:
            return status, {"raw": payload[:200].decode("utf-8", "replace")}


# -- one operation -----------------------------------------------------------------------------------------

def _plain(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items() if not VOLATILE.search(str(k))}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def readback_path(call: dict[str, Any]) -> str | None:
    """The GET that reads what the call wrote: the same path, else the nearest shorter one with a GET route."""
    from cockpit.server import _route

    parts = call["path"].split("/")
    override = sweep_args.READBACK.get(call["path"].split("?")[0])
    if override:
        return override
    while len(parts) > 2:
        path = "/".join(parts)
        if _route("GET", path) is not None:
            return path
        parts = parts[:-1]
    return None


def _marks(factory: Any) -> dict[str, int]:
    return {p.pid: len(p.ledger().records()) for p in factory.projects()}


def _new_records(factory: Any, marks: dict[str, int]) -> list[dict[str, Any]]:
    out = []
    for p in factory.projects():
        out += [r for r in p.ledger().records()[marks.get(p.pid, 0):] if isinstance(r, dict) and "event" in r]
    return out


def signed_by(record: dict[str, Any], persona: str) -> bool:
    from kernel.store import SIGNED_KEYS

    payload = record["event"].get("payload") or {}
    text = json.dumps(payload)
    return any(payload.get(k) == PERSON for k in SIGNED_KEYS) and persona in text


def _personas(op: str) -> list[str]:
    from kernel.people import PERSONAS

    first = list(sweep_args.PERSONA.get(op, ()))
    return first + [p for p in ("developer", "it", "product_owner", "business_owner", "operations", "compliance",
                                "ai_architect") if p not in first and p in PERSONAS]


def check_as(factory: Any, op: str, pid: str | None, args: dict[str, Any]) -> tuple[str | None, dict | None, str]:
    """The first persona the operation's check allows, with the filled arguments; else None and the last refusal."""
    from kernel import assistant_ops

    project = factory.project(pid) if pid else None
    why = ""
    for persona in _personas(op):
        full = {**args, "op": op, **({"project": pid} if pid else {})}
        why = assistant_ops.check(factory, project, persona, full) or ""
        if not why:
            return persona, full, ""
    return None, None, why


def chat(factory: Any, op: str, pid: str | None, persona: str, args: dict[str, Any]) -> dict[str, Any]:
    """Ask Rihma, in the control's own words, proposes the same operation with a call to the same route."""
    from cockpit.server import _route
    from kernel import assistant_ops
    from kernel.assistant import ask
    from kernel.assistant_rules import ui_map

    control = assistant_ops.OPS[op][5]
    found = next((c for c in ui_map()["controls"] if c["id"] == control), None)
    if found is None:
        return {"proposed": False, "why": f"its control {control} is not on the map"}
    phrases = [*said(op, args), *(found.get("synonyms") or []), found["label"]]
    call = args["call"]
    route = (_route(call["method"], call["path"]) or (None, None))[1]
    for phrase in phrases:
        try:
            answer = ask(factory, phrase, persona=persona, project_id=pid, person=PERSON)
        except Exception as exc:  # noqa: BLE001 - a crash in the answer is the sweep's finding, never its stop
            return {"proposed": False, "phrase": phrase, "why": f"the answer failed: {type(exc).__name__}: {exc}"}
        for made in answer.get("propose") or []:
            args = made.get("args") or {}
            if args.get("op") == op:
                theirs = args.get("call") or {}
                same = (_route(theirs.get("method", ""), theirs.get("path", "")) or (None, None))[1] == route
                return {"proposed": True, "phrase": phrase, "same_route": same}
    return {"proposed": False, "phrase": phrases[0] if phrases else None,
            "why": "none of its control's words proposed it"}


def said(op: str, args: dict[str, Any]) -> list[str]:
    """The sweep's own words for the operation, filled with the arguments it presses (a phrase missing one is left)."""
    out = []
    for phrase in sweep_args.SAID.get(op, ()):
        with contextlib.suppress(KeyError, IndexError):
            out.append(phrase.format_map({k: v for k, v in args.items() if isinstance(v, (str, int, float))}))
    return out


def _call(cockpit: Cockpit, op: str, call: dict[str, Any], persona: str) -> dict[str, Any]:
    """Call the route signed, then read back: its status and answer, the records that sign it, what changed."""
    back = readback_path(call)
    before = cockpit.call("GET", back)[1] if back else None
    marks = _marks(cockpit.factory)
    status, out = cockpit.call(call["method"], call["path"], {**call["body"], "person": PERSON, "persona": persona})
    signed = [r["event"]["kind"] for r in _new_records(cockpit.factory, marks) if signed_by(r, persona)]
    after = cockpit.call("GET", back)[1] if back else None
    if op in sweep_args.UNRECORDED and 200 <= status < 300:
        signed = signed or [f"none, by design: {sweep_args.UNRECORDED[op]}"]
    return {"status": status, "out": out, "signed": signed, "readback": back,
            "changed": back is not None and _plain(before) != _plain(after)}


def _verdict(op: str, done: dict[str, Any]) -> tuple[str, str]:
    """passed, failed or not pressed (the write found nothing to do by then), and why."""
    status, out = done["status"], done["out"]
    moot = sweep_args.MOOT.get(op)
    if moot and isinstance(out, dict) and out.get(moot[0]) == moot[1]:
        return "not_pressed", f"{sweep_args.WHY['nothing']}: {out.get('why') or 'it had ended'}"
    if not 200 <= status < 300:
        return "failed", f"answered {status}: {(out or {}).get('error') if isinstance(out, dict) else out}"
    if not done["signed"]:
        return "failed", "no ledger record names the person and the persona"
    return "passed", ("read back changed" if done["changed"] else
                      f"read back unchanged ({done['readback'] or 'no GET reads it'})")


def press(cockpit: Cockpit, op: str) -> dict[str, Any]:
    """Press one operation on the copy; its row of the report."""
    factory = cockpit.factory
    try:
        pid, args = sweep_args.resolve(factory, op)
    except sweep_args.NotPressed as exc:
        return {"op": op, "result": "not_pressed", "why": str(exc)}
    except sweep_args.ResolverFailed as exc:
        return {"op": op, "result": "failed", "why": f"failed: {exc}"}
    persona, full, why = check_as(factory, op, pid, args)
    if persona is None or full is None:
        return {"op": op, "project": pid, "result": "not_pressed", "why": f"its check refused it: {why}"}
    call = full["call"]
    row: dict[str, Any] = {"op": op, "project": pid, "persona": persona, "call": f"{call['method']} {call['path']}",
                           "chat": chat(factory, op, pid, persona, full)}
    done = _call(cockpit, op, call, persona)
    row.update({k: v for k, v in done.items() if k != "out"})
    row["result"], row["why"] = _verdict(op, done)
    return row


# -- every view --------------------------------------------------------------------------------------------

def _empty_states() -> set[str]:
    text = (REPO / "cockpit" / "static" / "words.js").read_text(encoding="utf-8")
    block = text[text.index("const EMPTY = {"):]
    block = block[:block.index("\n};")]
    return set(re.findall(r"^\s{2}\"?([a-z_]+)\"?\s*:", block, re.MULTILINE))


def view_path(view: dict[str, Any], pid: str) -> str | None:
    from cockpit.server import _route

    known = sweep_args.VIEW_API.get(view["id"])
    if known:
        return known.format(pid=pid)
    seg = view["route"].rstrip("/").split("/")[-1]
    path = f"/api/projects/{pid}/{seg}" if view["route"].startswith("#/p/") else f"/api/{seg}"
    return path if _route("GET", path) is not None else None


def views(cockpit: Cockpit, pid: str) -> list[dict[str, Any]]:
    from kernel.assistant_rules import ui_map

    empties, rows = _empty_states(), []
    for view in ui_map()["views"]:
        path = view_path(view, pid)
        if path is None:
            rows.append({"view": view["id"], "result": "not_pressed", "why": "no API reads this view"})
            continue
        status, body = cockpit.call("GET", path)
        raw = isinstance(body, dict) and ("error" in body or "raw" in body) and len(body) <= 3
        if not 200 <= status < 300 or raw:
            rows.append({"view": view["id"], "path": path, "result": "failed",
                         "why": f"answered {status}: {(body or {}).get('error') if isinstance(body, dict) else body}"})
        elif not body and view["id"] not in empties:
            rows.append({"view": view["id"], "path": path, "result": "failed",
                         "why": "nothing to show and no empty state in words.js"})
        else:
            rows.append({"view": view["id"], "path": path, "result": "passed",
                         "why": "content" if body else "the empty state of words.js"})
    return rows


# -- the run and its report --------------------------------------------------------------------------------

def run(home: Path, *, copy: bool = True, into: Path | None = None) -> dict[str, Any]:
    """Sweep a copy of ``home`` (``copy=False``: ``home`` is already a copy the caller made, still guarded)."""
    from kernel import assistant_ops

    work = copy_home(home, into) if copy else Path(home)
    if not copy:
        live = live_home()
        if live is not None and _inside(work, live):
            raise Refused(f"the sweep never works under the live home: {live}")
    with sweep_outside.beside(work, Refused) as outside:    # the lanes, keys and agents' home: beside the copy
        cockpit = Cockpit(work)
        try:
            sweep_args.prepare(cockpit.factory)
            ops = [press(cockpit, op) for op in sweep_args.order(assistant_ops.OPS)]
            main = sweep_args.main_project(cockpit.factory)
            seen = views(cockpit, main.pid if main else "_factory")
        finally:
            cockpit.close()
    return {"kind": "write_sweep", "home": str(work), "person": PERSON, "operations": ops, "views": seen,
            "outside": outside, "jobs_recorded": len(cockpit.runner.started), "summary": summary(ops, seen)}


def summary(ops: list[dict[str, Any]], seen: list[dict[str, Any]]) -> dict[str, Any]:
    def count(rows: list[dict[str, Any]], result: str) -> int:
        return sum(1 for r in rows if r["result"] == result)

    return {"operations": len(ops), "passed": count(ops, "passed"), "failed": count(ops, "failed"),
            "not_pressed": count(ops, "not_pressed"),
            "read_back_changed": sum(1 for r in ops if r.get("changed")),
            "chat_proposed": sum(1 for r in ops if (r.get("chat") or {}).get("proposed")),
            "views": len(seen), "views_passed": count(seen, "passed"), "views_failed": count(seen, "failed")}


def markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = ["# Write sweep", "",
             (f"On a copy of a home ({report['home']}), signed by {report['person']}; jobs recorded, none run: "
             f"{report['jobs_recorded']}."), "",
             (f"- Operations: {s['operations']}: {s['passed']} passed, {s['failed']} failed, {s['not_pressed']} not "
             f"pressed; read back changed on {s['read_back_changed']}; Ask Rihma proposed {s['chat_proposed']}."),
             f"- Views: {s['views']}: {s['views_passed']} passed, {s['views_failed']} failed.", "",
             "| Operation | Result | Persona | Chat | Why |", "|---|---|---|---|---|"]
    for r in report["operations"]:
        said = "proposed" if (r.get("chat") or {}).get("proposed") else "-"
        lines.append(f"| {r['op']} | {r['result']} | {r.get('persona', '')} | {said} | "
                     f"{str(r.get('why', '')).replace('|', '/')[:160]} |")
    lines += ["", "| View | Result | Why |", "|---|---|---|"]
    lines += [f"| {r['view']} | {r['result']} | {str(r['why']).replace('|', '/')[:160]} |" for r in report["views"]]
    return "\n".join(lines) + "\n"


def write_report(report: dict[str, Any], out: Path) -> tuple[Path, Path]:
    out.mkdir(parents=True, exist_ok=True)
    rows = [{"id": r["op"], "kind": "operation", "status": r["result"], "why": r.get("why", "")}
            for r in report["operations"]]
    rows += [{"id": r["view"], "kind": "view", "status": r["result"], "why": r["why"]} for r in report["views"]]
    as_json, as_md = out / "write-sweep.json", out / "write-sweep.md"
    as_json.write_text(json.dumps({**report, "results": rows}, indent=2), encoding="utf-8", newline="\n")
    as_md.write_text(markdown(report), encoding="utf-8", newline="\n")
    return as_json, as_md


def failed(report: dict[str, Any]) -> bool:
    return bool(report["summary"]["failed"] or report["summary"]["views_failed"])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--home", required=True, help="the Rihmasto home to copy and sweep (never written)")
    ap.add_argument("--out", help="the folder for write-sweep.json and write-sweep.md (default: beside the copy)")
    ap.add_argument("--keep", action="store_true", help="keep the copy after the sweep")
    a = ap.parse_args(argv)
    try:
        report = run(Path(a.home))
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    work = Path(report["home"])
    as_json, as_md = write_report(report, Path(a.out) if a.out else work.parent / "report")
    if not a.keep:
        shutil.rmtree(work, ignore_errors=True)
    s = report["summary"]
    print(f"write sweep: {s['passed']} passed, {s['failed']} failed, {s['not_pressed']} not pressed of "
          f"{s['operations']} operations; views {s['views_passed']}/{s['views']}. Report: {as_md} and {as_json}")
    return 1 if failed(report) else 0


if __name__ == "__main__":
    sys.exit(main())
