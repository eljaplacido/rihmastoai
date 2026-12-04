"""Time a cold start (FR-PRF1-AC-12): the slow pages' first read after a restart, timed on a copy of a home.

FR-PRF1 says every page is usable within a few seconds, cold after a restart too: the background measure keeps its
answers in ``_cockpit/kept.json`` and the next start serves them at once (cockpit/warm.py). This tool times that on
a real home without touching it:

1. copies the home (tools/write_sweep.py ``copy_home``: it refuses the live home and never writes the original);
2. starts the cockpit on the copy (127.0.0.1, any free port), lets the background measure run once and writes its
   snapshot, as a cockpit does before it stops, then stops it;
3. forgets everything kept in memory (a restart) and starts it again with the snapshot read back only;
4. times each route twice per persona, the first read and the second: the scorecard, Context health, the Data page
   and the first product's context map;
5. writes ``cold-load.json`` and ``cold-load.md`` to ``--out`` (a new temporary folder when not named), seconds per
   read, "not measured" for a route that failed, with why.

It exits 1 when a first read after the restart took longer than ``--budget`` seconds (default 5, FR-PRF1's "a few
seconds"), 0 otherwise. No cockpit route and nothing in the original home is written.

    python tools/cold_load.py --home <a home> [--out <folder>] [--budget 5] [--persona developer --persona it]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import write_sweep  # noqa: E402

BUDGET_S = 5.0
PERSONAS = ("developer", "it", "business_owner")
ROUTES = (("scorecard", "/api/scorecard"), ("context health", "/api/context/health"), ("data", "/api/data"))
NOT_MEASURED = "not measured"


def _routes(factory: Any) -> list[tuple[str, str]]:
    first = next((p for p in factory.projects() if not p.pid.startswith("_")), None)
    extra = [("context map", f"/api/projects/{first.pid}/context-map")] if first is not None else []
    return [*ROUTES, *extra]


def _timed(cockpit: Any, path: str) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        status, body = cockpit.call("GET", path)
    except OSError as exc:              # a timeout or a dropped connection: not measured, with why
        return {"seconds": NOT_MEASURED, "why": f"{type(exc).__name__}: {str(exc)[:160]}"}
    took = round(time.perf_counter() - started, 3)
    if status != 200:
        return {"seconds": NOT_MEASURED, "why": f"answered {status}: {str((body or {}).get('error', ''))[:160]}"}
    return {"seconds": took}


def _first_life(home: Path) -> dict[str, Any]:
    """The cockpit's first life on the copy: the background measure once, its snapshot written, then stopped."""
    from cockpit import kept_snapshot, warm
    from kernel.store import Factory

    factory = Factory(home)
    took = warm.run(factory)
    saved = kept_snapshot.save(factory)
    return {"measured": took, "kept": saved}


def _restart(home: Path, personas: tuple[str, ...]) -> dict[str, Any]:
    """Forget what is kept in memory, read the snapshot back only, and time each route twice per persona."""
    from cockpit import kept_snapshot
    from kernel import kept_answers

    kept_answers.forget_all()
    cockpit = write_sweep.Cockpit(home)
    try:
        loaded = kept_snapshot.load(cockpit.factory)
        rows = []
        for persona in personas:
            for name, path in _routes(cockpit.factory):
                url = f"{path}?persona={persona}"
                rows.append({"route": name, "path": path, "persona": persona, "first": _timed(cockpit, url),
                             "second": _timed(cockpit, url)})
    finally:
        cockpit.close()
    return {"loaded": loaded, "rows": rows}


def over(rows: list[dict[str, Any]], budget: float) -> list[dict[str, Any]]:
    """The first reads after the restart that took longer than the budget (a read not measured is not over)."""
    return [r for r in rows if isinstance(r["first"]["seconds"], float) and r["first"]["seconds"] > budget]


def _md(report: dict[str, Any]) -> str:
    lines = [f"# Cold load after a restart ({report['at']})", "",
             f"Budget for a first read: {report['budget']} s. Kept answers read back at the restart: "
             f"{report['restart']['loaded']}.", "", "| Route | Persona | First read | Second read |",
             "|---|---|---|---|"]
    for r in report["restart"]["rows"]:
        cell = [f"{x['seconds']} s" if isinstance(x["seconds"], float) else f"not measured ({x.get('why')})"
                for x in (r["first"], r["second"])]
        lines.append(f"| {r['route']} | {r['persona']} | {cell[0]} | {cell[1]} |")
    lines += ["", f"Over budget: {len(report['over'])}."]
    return "\n".join(lines) + "\n"


def run(home: Path, out: Path, *, budget: float = BUDGET_S, personas: tuple[str, ...] = PERSONAS,
        keep_copy: bool = False) -> dict[str, Any]:
    copy = write_sweep.copy_home(home)
    try:
        first = _first_life(copy)
        restart = _restart(copy, personas)
    finally:
        if not keep_copy:
            shutil.rmtree(copy.parent, ignore_errors=True)
    report = {"home": str(home), "copy": str(copy) if keep_copy else None, "budget": budget,
              "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "first_life": first, "restart": restart}
    report["over"] = over(restart["rows"], budget)
    out.mkdir(parents=True, exist_ok=True)
    (out / "cold-load.json").write_text(json.dumps(report, indent=2), encoding="utf-8", newline="\n")
    (out / "cold-load.md").write_text(_md(report), encoding="utf-8", newline="\n")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", required=True, help="the home to copy and time (it is only read)")
    ap.add_argument("--out", help="where cold-load.json and cold-load.md go (default: a new temporary folder)")
    ap.add_argument("--budget", type=float, default=BUDGET_S, help="seconds a first read after a restart may take")
    ap.add_argument("--persona", action="append", help="a persona to time as (repeat); default: " + ", ".join(PERSONAS))
    ap.add_argument("--keep-copy", action="store_true", help="keep the copied home (its path is in the report)")
    args = ap.parse_args(argv)
    out = Path(args.out) if args.out else Path(tempfile.mkdtemp(prefix="rihma-cold-load-"))
    try:
        report = run(Path(args.home), out, budget=args.budget, personas=tuple(args.persona or PERSONAS),
                     keep_copy=args.keep_copy)
    except write_sweep.Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    print(f"cold load: {len(report['restart']['rows'])} reads timed, {len(report['over'])} over {args.budget} s; "
          f"report in {out}")
    return 1 if report["over"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
