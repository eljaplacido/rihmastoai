"""The factory's data, as one view (FR-CTX1, D-0024 item 2): what the factory home keeps, how large, whether its
ledgers hold, how long each store is kept, and what can be cleaned safely.

- **Stores**: every folder and file of the factory home, named (projects, the holdout custody, job logs,
  snapshots of adopted folders, exports, the relay, the cockpit's layouts, ...), with bytes and files; the lanes
  folder too, which lives outside the home. The holdout custody shows its size only.
- **Integrity**: every ledger's hash chain verified now: each project's, Rihma's own and the relay's deliveries.
- **Retention**: what each store keeps and for how long. Records (ledgers, canon, specs, contracts, the custody)
  are kept for as long as the project is; nothing here ever proposes to remove them.
- **Clean-up**: what can go safely, by rule: job logs older than RETAIN_DAYS, and snapshots of adopted folders no
  project names any more and older than RETAIN_DAYS. A clean-up is a proposal a named person signs
  (``propose_cleanup``, in Rihma's own ledger), and it is carried out only when a person with the IT or operations
  persona applies it (``apply_cleanup``): each item is checked unchanged first, and what was removed is recorded.
"""

from __future__ import annotations

import datetime as dt
import shutil
import time
from pathlib import Path
from typing import Any

from kernel import demo_home
from kernel.canon import DecisionRefused
from kernel.context_map import ledger_state, size_of
from kernel.data_sources import plural as _n
from kernel.ledgerstore import LedgerStore
from kernel.people import PERSONAS, is_person
from kernel.store import read_json, write_json

RETAIN_DAYS = 30
CLEANERS = ("it", "operations")
CLEANUP_DIR = "_data/cleanup"
STORE_INFO: dict[str, tuple[str, str]] = {
    "projects": ("Projects", "each project's records, ledger and repository: kept as long as the project"),
    "holdouts": ("Holdout custody", "the hidden scenarios: kept as long as the project; sizes only here"),
    "jobs": ("Job logs", f"the cockpit's job logs: older than {RETAIN_DAYS} days may be cleaned"),
    "snapshots": ("Snapshots of adopted folders", f"baselines of folders adopted without git: one no project names "
                                                  f"and older than {RETAIN_DAYS} days may be cleaned"),
    "exports": ("Exports", "evidence packs and outputs a person exported: kept until a person removes them"),
    "scans": ("Scans", "folder scans shown before anything is sent"),
    "relay": ("Relay", "deliveries to the systems the factory reaches, hash-chained"),
    "_cockpit": ("Cockpit layouts and kept views", "each person's layout, and the slow views kept between restarts "
                                                    "(kept.json: written every 10 minutes, measured again at start)"),
    "cockpit": ("Cockpit state", "the cockpit's heads"),
    "automations": ("Automations", "what runs on its own, and its history"),
    "review": ("Review digests", "since you last looked"), "factory": ("Factory settings", "default checks"),
    "_shape": ("Shape it in chat", "conversations that shape a need"),
    "_walkthroughs": ("Walkthroughs", "walkthroughs in progress"), "hooks": ("Hooks", "incoming hook settings"),
    "_data": ("Clean-up proposals", "each proposal and what it removed"),
    "paved_roads.json": ("Paved roads", "IT's road settings"),
    "itdata": ("Connection checks", "each connection's last check and the rotation reminders, replaced as they change"),
    # FR-DAT1: every entry of a real home is named, so none reads "not named" (FB-0018)
    "heal": ("Incidents and feedback", "each incident and each piece of feedback with what was done: kept until "
                                      "a person removes it"),
    "existing": ("Brought-in folders", "copies of folders brought in as a whole, as they were: kept with their "
                                       "project"),
    "lanes": ("Lanes (inside the home)", "the agents' working copies, one per run: prepared again when needed"),
    "_archived": ("Archived projects", "projects put away with their records and ledgers: kept until restored or "
                                       "removed"),
    "_journeys": ("Guided journeys", "where each person is in a guided journey"),
    "bin": ("The rihmasto command", "the command that knows this home, for hooks and shells"),
    "demo.json": ("Demo marker", "says this home was built as a demo: models show as the demo model and lanes stay "
                                 "inside the home"),
    "demo.retired.json": ("Retired demo marker", "the demo marker a person retired when this home became a real "
                                                 "one (rihmasto demo retire): kept as it was, read by nothing"),
    "README.md": ("About this home", "what this folder is"),
}
TOP = 10     # a store's largest entries shown in its drawer
SIZE_TTL = 300    # seconds a large folder's count is reused: walking tens of thousands of files on every read is slow
BIG = 5000        # a folder with fewer files is always counted afresh
_SIZES: dict[str, tuple[float, tuple[int, int], str]] = {}


def _sized(path: Path) -> tuple[int, int, str | None]:
    """A store's bytes and files. A large one (``BIG`` files or more) is counted at most every ``SIZE_TTL`` seconds
    and says when it was counted (UTC); a small one is counted now (no time given)."""
    key, now = str(path.resolve()), time.monotonic()
    hit = _SIZES.get(key)
    if hit is not None and now - hit[0] <= SIZE_TTL:
        return hit[1][0], hit[1][1], hit[2]
    b, n = size_of(path)
    if n < BIG:
        _SIZES.pop(key, None)
        return b, n, None
    _SIZES[key] = (now, (b, n), dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
    return b, n, _SIZES[key][2]


def forget_sizes() -> None:
    """Count every store afresh on the next read (after a clean-up removed files)."""
    _SIZES.clear()


def kept_sizes(home: Any) -> list[dict[str, Any]]:
    """The large stores' counts under ``home`` (and the lanes beside it), as cockpit/kept_snapshot.py writes them."""
    from kernel.lanes import lanes_root

    roots = (str(Path(home).resolve()), str(lanes_root().resolve()))
    return [{"path": k, "bytes": v[1][0], "files": v[1][1], "counted_at": v[2]} for k, v in list(_SIZES.items())
            if k.startswith(roots)]


def restore_sizes(rows: list[dict[str, Any]]) -> int:
    """Keep the large stores' counts read back after a restart: served, saying when they were counted, and
    counted again once ``SIZE_TTL`` has passed (SW-perf-1: the first Connections walked every file of the home)."""
    now = time.monotonic()
    for r in rows:
        _SIZES.setdefault(str(r["path"]), (now, (int(r["bytes"]), int(r["files"])), str(r["counted_at"])))
    return len(rows)


def _now(factory: Any) -> dt.datetime:
    now: dt.datetime = factory.clock.now()
    return now


def _mtime(path: Path) -> dt.datetime:
    return dt.datetime.fromtimestamp(path.stat().st_mtime, dt.UTC)


def _daily(records: list[Any], now: dt.datetime, days: int = 14) -> list[int]:
    """How many records each of the last ``days`` days holds, oldest first (today last)."""
    counts = [0] * days
    today = now.date()
    for r in records:
        at = r.get("event", {}).get("at") if isinstance(r, dict) and isinstance(r.get("event"), dict) else None
        try:
            day = dt.date.fromisoformat(str(at)[:10])
        except ValueError:
            continue
        back = (today - day).days
        if 0 <= back < days:
            counts[days - 1 - back] += 1
    return counts


def ledgers(factory: Any, archived: bool = True) -> list[dict[str, Any]]:
    """Every ledger of the home, its hash chain verified now; an archived project's too, flagged (its ledger is kept
    and still verified). Each with its records per day over the last two weeks."""
    out = []
    now = _now(factory)
    for p in factory.projects(archived=archived):
        led = p.ledger()
        records = led.records()
        out.append({"ledger": f"projects/{p.pid}/ledger.jsonl", "project": p.pid,
                    "title": p.meta.get("title"), "archived": bool(p.meta.get("archived")),
                    "daily": _daily(records, now)} | ledger_state(led.path, records))
    relay = Path(factory.home) / "relay" / "deliveries.jsonl"
    if relay.exists():
        led = LedgerStore(relay)
        out.append({"ledger": "relay/deliveries.jsonl", "project": None, "title": "Relay deliveries"}
                   | ledger_state(relay, led.records()))
    return out


def _incidents(factory: Any) -> dict[str, int]:
    """The incidents the home keeps (heal/incidents, kernel/incidents.py): all of them, and those still open."""
    from kernel import incidents as kinc

    rows = kinc.incidents(factory, limit=100000)
    return {"total": len(rows), "open": sum(1 for i in rows if i.get("state") not in kinc.DONE)}


def stores(factory: Any, *, outside: bool = True, only: str | None = None) -> list[dict[str, Any]]:
    """Every top-level folder and file of the home, named, with its size; and the lanes folder outside it (unless
    ``outside`` is False). ``only`` sizes that one store alone (a large lanes folder is not walked for another)."""
    from kernel.lanes import lanes_root

    home = Path(factory.home)
    rows = []
    left = leftover_marker(factory)
    for entry in sorted(home.iterdir()) if home.is_dir() else []:
        if only is not None and entry.name != only:
            continue
        b, n, counted = _sized(entry)
        label, keep = STORE_INFO.get(entry.name, (entry.name, "not named yet: kept until a person removes it"))
        if entry.name == demo_home.MARKER and left:   # a real home: the marker no longer says what STORE_INFO says
            label = "Leftover demo marker"
            keep = f"a leftover demo marker: read by nothing; retire it with `{left['retire']}` or on this page"
        rows.append({"store": entry.name, "label": label, "bytes": b, "files": n, "retention": keep,
                     "custody": entry.name == "holdouts", "unnamed": entry.name not in STORE_INFO}
                    | ({"counted_at": counted} if counted else {}))
    lanes = lanes_root()
    demo = demo_home.of(factory)               # a demo home has no lanes of its own (a stray marker: a real home)
    if outside and only in (None, "lanes") and lanes.is_dir() and not (home / "lanes").is_dir() and not demo:
        b, n, counted = _sized(lanes)
        rows.append({"store": "lanes", "label": "Lanes (outside the home)", "bytes": b, "files": n,
                     "retention": "the lanes' working copies: prepared again when needed", "custody": False,
                     "outside": True} | ({"counted_at": counted} if counted else {}))
    return rows


def _named_by_projects(factory: Any) -> str:
    return "\n".join(p.path("project.json").read_text(encoding="utf-8") for p in factory.projects(archived=True)   # archived: restored later
                     if p.path("project.json").exists())


def candidates(factory: Any) -> list[dict[str, Any]]:
    """What can be cleaned safely now, by rule: old job logs and unreferenced old snapshots."""
    home, now = Path(factory.home), _now(factory)
    limit = dt.timedelta(days=RETAIN_DAYS)
    out = []
    for log in sorted((home / "jobs").glob("*.log")) if (home / "jobs").is_dir() else []:
        if now - _mtime(log) > limit:
            out.append({"path": f"jobs/{log.name}", "bytes": log.stat().st_size, "mtime": log.stat().st_mtime,
                        "why": f"a job log older than {RETAIN_DAYS} days"})
    named = _named_by_projects(factory)
    for snap in sorted((home / "snapshots").iterdir()) if (home / "snapshots").is_dir() else []:
        if snap.is_dir() and snap.name not in named and now - _mtime(snap) > limit:
            out.append({"path": f"snapshots/{snap.name}", "bytes": size_of(snap)[0], "mtime": snap.stat().st_mtime,
                        "why": f"a snapshot no project names, older than {RETAIN_DAYS} days"})
    return out


def proposals(factory: Any) -> list[dict[str, Any]]:
    folder = Path(factory.home) / CLEANUP_DIR
    return [read_json(p) for p in sorted(folder.glob("CU-*.json"))] if folder.is_dir() else []


def kb(n: int) -> str:
    """Bytes in the largest unit that keeps them readable."""
    for unit, size in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= size:
            return f"{n / size:.1f} {unit}"
    return f"{n} B"


def explain(d: dict[str, Any]) -> dict[str, dict[str, str]]:
    """For each card of the Data page: what it tells a person and what to do, in plain words from its numbers."""
    rows = sorted(d["stores"], key=lambda r: -r["bytes"])
    big = ", ".join(f"{r['label'].lower()} {kb(r['bytes'])}" for r in rows[:3])
    unnamed = [r["store"] for r in d["stores"] if r.get("unnamed")]
    stores_ = {"tells": f"What this home keeps on disk: {kb(d['bytes'])} in {len(rows)} places; the largest are "
                        f"{big}.",
               "do": (f"{_n(len(unnamed), 'place')} not named yet ({', '.join(unnamed[:4])}): open one to see "
                      "what it holds. " if unnamed else "") + "Press a bar to see what is inside and how long it "
                                                              "is kept."}
    if d.get("demo_marker"):
        left = d["demo_marker"]
        stores_["do"] = f"A {left['said']}: retire it with `{left['retire']}`. " + stores_["do"]
    integ, arch = d["integrity"], sum(1 for c in d["ledgers"] if c.get("archived"))
    ledgers_ = {"tells": f"Whether every project's record of events still holds: {integ['intact']} of "
                         f"{integ['ledgers']} intact" + (f", {arch} of them archived projects'" if arch else "")
                         + ".",
                "do": (f"{len(integ['broken'])} broken: open it to see the record where it breaks, and restore that "
                       "file from a backup." if integ["broken"] else "Nothing to do. Press a row to see its "
                                                                      "latest events.")}
    can = d["cleanable"]
    clean = {"tells": f"What can go safely now: {_n(len(can['items']), 'item')}, {kb(can['bytes'])}. Job logs are kept "
                      f"{d['retain_days']} days; snapshots while a project names them.",
             "do": "Propose a clean-up (IT or operations applies it)." if can["items"] else
                   "Nothing can go safely today: no action needed."}
    inc = d["incidents"]
    incidents = {"tells": f"{_n(inc['total'], 'incident')} recorded, {inc['open']} still open.",
                 "do": "Open Incidents to see each one and what fixes it." if inc["open"] else "Nothing open."}
    return {"stores": stores_, "ledgers": ledgers_, "clean": clean, "incidents": incidents}


def leftover_marker(factory: Any) -> dict[str, Any] | None:
    """A demo marker left over in a home that holds projects of its own: its own reading, with how to retire it
    (signed, recorded in Rihma's own ledger: kernel/demo_home.py ``retire``). None on a demo or a plain home."""
    home = Path(factory.home)
    if not (home / demo_home.MARKER).is_file() or demo_home.of(factory):
        return None
    return {"said": "demo marker left over: this home holds projects of its own, so it runs as a real home "
                    "(its models and lanes are its own)", "retire": demo_home.retire_command(home),
            "retirers": list(demo_home.RETIRERS)}


def view(factory: Any) -> dict[str, Any]:
    """The Data view: stores, ledgers and their integrity, retention, what can be cleaned and the proposals, with
    the sentence each card starts with."""
    rows, chains, can = stores(factory), ledgers(factory), candidates(factory)
    broken = [c["ledger"] for c in chains if not c["intact"]]
    active = [p for p in factory.projects() if not p.pid.startswith("_")]
    out = {"home": "the factory home", "stores": rows, "bytes": sum(r["bytes"] for r in rows if not r.get("outside")),
           "ledgers": chains, "integrity": {"ledgers": len(chains), "intact": len(chains) - len(broken),
                                            "broken": broken},
           "incidents": _incidents(factory), "projects": len(active),
           "archived": sum(1 for c in chains if c.get("archived")),
           "demo": demo_home.of(factory), "demo_marker": leftover_marker(factory),
           "retain_days": RETAIN_DAYS, "cleanable": {"items": can, "bytes": sum(c["bytes"] for c in can)},
           "proposals": proposals(factory), "cleaners": list(CLEANERS),
           "never_cleaned": "ledgers, the canon, specs, contracts, releases and the holdout custody"}
    return out | {"explain": explain(out)}


def store_detail(factory: Any, store: str) -> dict[str, Any]:
    """One store of the home: its largest entries (a project's by its title), its retention, and what of it can be
    cleaned now with why. KeyError for a name that is not a store of the home."""
    from kernel.lanes import lanes_root

    row = next(iter(stores(factory, only=store)), None)
    if row is None:
        raise KeyError(f"no store {store!r} in this home")
    path = lanes_root() if row.get("outside") else Path(factory.home) / row["store"]
    titles = {p.pid: p.meta.get("title") or p.pid for p in factory.projects(archived=True)}
    entries: list[dict[str, Any]] = []
    if path.is_dir() and not row.get("custody"):
        for child in path.iterdir():
            b, n = size_of(child)
            entries.append({"name": child.name, "title": titles.get(child.name), "bytes": b, "files": n,
                            "href": f"#/p/{child.name}/context" if store == "projects" and child.name in titles
                            else None})
    entries.sort(key=lambda e: -e["bytes"])
    can = [c for c in candidates(factory) if c["path"].split("/", 1)[0] == store]
    href = {"heal": "#/incidents", "projects": "#/projects", "_archived": "#/projects"}.get(store)
    return {**row, "entries": entries[:TOP], "more": max(0, len(entries) - TOP), "cleanable": can, "href": href,
            "said": f"{row['label']}: {kb(row['bytes'])} in {_n(row['files'], 'file')}. Kept: {row['retention']}."
                    + (f" {_n(len(can), 'item')} can be cleaned now." if can else " Nothing here can be cleaned now.")}


def _signed(person: str, persona: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"refused: {person!r} is not a person; a clean-up is signed by a named person")
    if persona not in PERSONAS:
        raise DecisionRefused(f"refused: persona must be one of {', '.join(PERSONAS)}")
    if persona not in CLEANERS:
        raise DecisionRefused(f"refused: a clean-up is for the {' or '.join(CLEANERS)} persona, not {persona}")


def propose_cleanup(factory: Any, *, person: str, persona: str) -> dict[str, Any]:
    """A signed proposal of what can be cleaned now, kept in the home and recorded in Rihma's own ledger."""
    from kernel.learn import factory_project

    _signed(person, persona)
    items = candidates(factory)
    folder = Path(factory.home) / CLEANUP_DIR
    folder.mkdir(parents=True, exist_ok=True)
    n = max([int(p.stem[3:]) for p in folder.glob("CU-*.json") if p.stem[3:].isdigit()], default=0) + 1
    doc = {"id": f"CU-{n:04d}", "state": "proposed", "items": items, "bytes": sum(i["bytes"] for i in items),
           "person": person, "persona": persona, "at": factory.clock.stamp(), "retain_days": RETAIN_DAYS}
    write_json(folder / f"{doc['id']}.json", doc)
    factory_project(factory).log("data_cleanup_proposed", {"id": doc["id"], "items": len(items), "bytes": doc["bytes"],
                                                           "person": person, "persona": persona})
    return doc


def apply_cleanup(factory: Any, cid: str, *, person: str, persona: str) -> dict[str, Any]:
    """Carry out a proposal: each item still as proposed (same size and time, still cleanable by rule) is removed;
    any other is kept and named. Recorded in Rihma's own ledger, signed."""
    from kernel.learn import factory_project

    _signed(person, persona)
    path = Path(factory.home) / CLEANUP_DIR / f"{cid}.json"
    doc = read_json(path) if path.name.startswith("CU-") else None
    if not isinstance(doc, dict):
        raise KeyError(f"no clean-up proposal {cid}")
    if doc["state"] != "proposed":
        raise ValueError(f"{cid} was {doc['state']} already")
    now = {c["path"]: c for c in candidates(factory)}
    removed, kept = [], []
    for item in doc["items"]:
        target = Path(factory.home) / item["path"]
        still = now.get(item["path"])
        if still is None or still["mtime"] != item["mtime"] or still["bytes"] != item["bytes"]:
            kept.append({"path": item["path"], "why": "changed since the proposal, or no longer cleanable"})
            continue
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        removed.append(item["path"])
    doc.update(state="applied", applied_by=person, applied_persona=persona, applied_at=factory.clock.stamp(),
               removed=removed, kept=kept)
    write_json(path, doc)
    forget_sizes()
    freed = sum(i["bytes"] for i in doc["items"] if i["path"] in removed)
    factory_project(factory).log("data_cleanup_applied", {"id": cid, "removed": removed,
                                                          "kept": [k["path"] for k in kept], "bytes": freed,
                                                          "person": person, "persona": persona})
    return doc
