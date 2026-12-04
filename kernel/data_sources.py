"""Where Rihmasto's knowledge of each project comes from, and how fresh it is (FR-DAT1, the Data and context area).

The owner (2026-11-30, FB-0018): the data tables "cannot be clicked or traced" and "do not say what they tell me".
This module reads, for one project, every source its knowledge rests on and says of each, in numbers:

- **what it is** (``label``, and ``plain`` for a business reader), the **file** it is kept in (relative to the
  project's folder) and what it holds now (``detail``: "19 tasks, 66 architecture notes, 7 CI files ...");
- **when it was read** (``at``: the source's own time, else the ledger event that read it, else the file's time)
  and the ledger record of that reading (``seq``), so a drawer can show the trail;
- **how fresh it is** (``level``): ``high`` when read within a day, ``medium`` within a week, ``low`` beyond, and
  ``none`` when it was never read (the freshness rule of the owner's own status spine);
- **whether the code moved on since** (``behind``): an adopted project's upstream was synced at a newer revision
  than the one the source was read from;
- **its state on the scorecard** (``state``: ok, look, gap or failing, kernel/scorecard.py) and **the fix** when it
  is old, behind or missing (``fix``: the id of a fix of kernel/data_fixes.py; ``reread``: the signed cockpit
  operation that reads it again now, for the drawer's button).

``SOURCES`` lists them; a source that does not apply to a project (an own-plans reader on a project built here) is
left out. Reading writes nothing and runs nothing: no scan, only the project's own records (and the agent rules of a
project's parts, read as its AI tools view reads them, kernel/data_conventions.py).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HIGH_DAYS = 1      # read within a day: high
MEDIUM_DAYS = 7    # within a week: medium; beyond: low
LEVELS = {"high": "fresh", "medium": "recent", "low": "old", "none": "never read"}
LEVEL_RANK = {"none": 0, "low": 1, "medium": 2, "high": 3}


@dataclass(frozen=True)
class Source:
    """One kind of source: its id, its technical and plain names, the scorecard column it is (or not), the ledger
    events that read it, and how it is read from a project."""

    id: str
    label: str
    plain: str
    column: bool
    reads: tuple[str, ...]
    applies: Callable[[Any], bool]
    read: Callable[[Any, dict[str, Any]], dict[str, Any]]
    ages: bool = True


# -- reading the records -------------------------------------------------------------------------------------------

def index(records: list[Any]) -> dict[str, tuple[int, str | None]]:
    """The last (seq, at) of each event kind in a ledger."""
    out: dict[str, tuple[int, str | None]] = {}
    for r in records:
        ev = r.get("event") if isinstance(r, dict) else None
        if isinstance(ev, dict):
            out[str(ev.get("kind"))] = (int(r.get("seq", 0) or 0), ev.get("at"))
    return out


def _last(idx: dict[str, tuple[int, str | None]], kinds: tuple[str, ...]) -> tuple[int, str | None]:
    return max((idx[k] for k in kinds if k in idx), default=(-1, None))


def _mtime(path: Path) -> str | None:
    try:
        stamp = dt.datetime.fromtimestamp(path.stat().st_mtime, dt.UTC).replace(microsecond=0)
    except OSError:
        return None
    return stamp.isoformat().replace("+00:00", "Z")


def _adopted(project: Any) -> dict[str, Any]:
    doc = project.read("adopted.json", None)
    return doc if isinstance(doc, dict) else {}


def _is_adopted(project: Any) -> bool:
    return project.meta.get("source_kind") in ("adopted", "attached") or bool(_adopted(project))


def _short(rev: Any) -> str:
    return str(rev or "")[:12]


def _n(n: int, one: str, many: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else (many or one + 's')}"


def _origin(project: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    a = _adopted(project)
    if a:
        intent = f" to {a['intent']}" if a.get("intent") else ""
        remote = f"; its remote is {a['origin']}" if a.get("origin") and a.get("origin") != a.get("source") else ""
        return {"present": True, "file": "adopted.json", "at": a.get("at"), "revision": a.get("baseline"),
                "detail": f"brought in{intent} from {a.get('source') or 'a folder'} at {_short(a.get('baseline'))}"
                          f"{remote}"}
    src = project.read("source.json", None) or {}
    if src:
        cut = f" (cut from {src['cut_from']:,})" if src.get("cut_from") else ""
        return {"present": bool(src.get("text")), "file": "source.json", "at": _last(ctx["idx"], ("intake_done",
                "request_replaced"))[1] or _mtime(project.path("source.json")),
                "detail": f"a {src.get('kind', 'written')} request of {len(src.get('text') or ''):,} characters{cut}"}
    return {"present": False, "file": "source.json", "detail": "nothing says what this project is for yet",
            "how": "Say what is needed on the project's Overview: Rihma asks the questions that follow."}


def _repository(project: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    a = _adopted(project)
    if not a:
        seq, at = _last(ctx["idx"], ("merged", "repo_created"))
        return {"present": True, "file": "repo.git", "at": at, "seq": seq, "built_here": True,
                "detail": "built here by Rihmasto's agents" + (f"; last merged {at[:10]}" if at else "")}
    sync = a.get("last_sync") or {}
    at = sync.get("at") or a.get("at")
    if sync.get("verdict") == "not measured":
        detail = f"the last sync could not read the upstream: {sync.get('reason') or 'no reason recorded'}"
    elif sync:
        card = f"; change card {sync['card']}" if sync.get("card") else ""
        detail = (f"synced {str(sync.get('at') or '')[:10]} at {_short(sync.get('upstream'))}: "
                  f"{_n(int(sync.get('new_commits') or 0), 'new commit')} since it was brought in, "
                  f"{_n(int(sync.get('files_changed') or 0), 'file')} changed{card}")
    else:
        detail = f"not synced since it was brought in on {str(a.get('at') or '')[:10]} at {_short(a.get('baseline'))}"
    seq = _last(ctx["idx"], ("upstream_synced", "adopted"))[0]
    at, detail, stale = _from_origin(project, at, detail)
    return {"present": True, "file": "adopted.json, repo.git", "at": at, "seq": seq, "stale": stale,
            "revision": a.get("last_upstream") or a.get("baseline"), "detail": detail}


def _from_origin(project: Any, at: str | None, detail: str) -> tuple[str | None, str, bool]:
    """Its code read from an origin elsewhere (kernel/adopt_origin.py): as old as its last fetch from there, never
    as fresh as a look at the local copy alone (stale: a look for a person), and said."""
    from kernel import adopt_origin

    origin = adopt_origin.said(project) or __import__("kernel.machine_fetch", fromlist=["x"]).said_as_origin(project)
    if origin is None:
        return at, detail, False
    stale = origin["state"] != "fetched"
    return (origin.get("at") if stale else at), f"{detail}; {origin['line'].rstrip('.')}", stale


def _material(project: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    mp = project.read("material.json", None)
    if not isinstance(mp, dict):
        return {"present": False, "file": "material.json", "detail": "no folder was read for this project"}
    t = mp.get("totals") or {}
    cut = len(mp.get("cut") or [])
    seq, at = _last(ctx["idx"], ("material_scanned", "material_added", "adopted"))
    inv = project.read("inventory.json", None) or {}
    return {"present": True, "file": "material.json", "at": at or _mtime(project.path("material.json")), "seq": seq,
            "revision": inv.get("revision") if isinstance(inv, dict) else None, "taken_once": True,
            "detail": f"{_n(int(t.get('files') or 0), 'file')}: {t.get('read', 0)} read, {t.get('summarised', 0)} "
                      f"summarised, {t.get('listed', 0)} listed, {t.get('skipped', 0)} skipped, "
                      f"{t.get('secrets', 0)} that may hold secrets never read"
                      + (f"; {cut:,} cut to fit" if cut else "")}


def _conventions(project: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    from kernel.data_conventions import conventions

    return conventions(project, ctx)


def _structure(project: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    scan = project.read("alignment/scan.json", None)
    if not isinstance(scan, dict):
        return {"present": False, "file": "alignment/scan.json",
                "detail": "its code was never read for specs, tasks, tests and CI"}
    st = shape if isinstance(shape := scan.get("structure"), dict) else {}
    proposed = (scan.get("proposal") or {}).get("items") if isinstance(scan.get("proposal"), dict) else None
    items = proposed if isinstance(proposed, list) else listed if isinstance(listed := scan.get("items"), list) else []
    def size(v: Any) -> int:
        return len(v) if isinstance(v, (list, dict)) else v if isinstance(v, int) and not isinstance(v, bool) else 0

    said = ", ".join(_n(size(st.get(k)), w) for k, w in (("tasks", "task"), ("architecture", "architecture note"),
                                                          ("ci", "CI file"), ("contracts", "contract"),
                                                          ("tests", "test place"), ("conventions", "convention"))
                     if size(st.get(k)))
    seq = _last(ctx["idx"], ("repo_alignment_scanned", "alignment_scanned"))[0]
    return {"present": True, "file": "alignment/scan.json", "at": scan.get("at"), "seq": seq,
            "revision": scan.get("revision"), "count": len(items),
            "detail": f"{said or 'nothing recognised'}; {_n(len(items), 'item')} proposed"}


def _own_plans(project: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    book = project.read("native_sources.json", None) or {}
    mapped = [s for s in book.get("sources") or [] if isinstance(s, dict) and s.get("state") == "mapped"]
    if not mapped:
        return {"present": False, "file": "native_sources.json", "unmapped": True,
                "detail": "none of its own plans, findings or test results is mapped yet"}
    read = project.read("native_read.json", None) or {}
    counts = {k: len(read.get(k) or []) for k in ("requirements", "findings", "tasks", "results")}
    said = ", ".join(_n(v, k[:-1]) for k, v in counts.items() if v) or "nothing read from them yet"
    seq = _last(ctx["idx"], ("native_sources_read",))[0]
    return {"present": bool(read), "file": "native_sources.json, native_read.json", "at": read.get("at"), "seq": seq,
            "revision": read.get("revision"), "count": sum(counts.values()),
            "detail": f"{_n(len(mapped), 'source')} mapped: {said}"}


def _assessment(project: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    idx = project.read("assessments/index.json", None)
    runs = idx if isinstance(idx, list) else []
    if not runs:
        return {"present": False, "file": "assessments/", "detail": "its code was never assessed"}
    last = runs[-1] if isinstance(runs[-1], dict) else {}
    c = last.get("counts") or {}
    sev = c.get("by_severity") or {}
    worst = ", ".join(f"{sev[k]} {k}" for k in ("critical", "high", "medium") if sev.get(k))
    seq = _last(ctx["idx"], ("assessment_recorded",))[0]
    return {"present": True, "file": f"assessments/{last.get('id', 'AS-?')}.json", "at": last.get("at"), "seq": seq,
            "revision": last.get("revision"), "ref": last.get("id"), "count": int(c.get("findings") or 0),
            "detail": f"{last.get('id', 'the last')} of {_n(len(runs), 'assessment')}: "
                      f"{_n(int(c.get('findings') or 0), 'finding')}" + (f" ({worst})" if worst else "")
                      + f", {c.get('proposed', 0)} proposed as changes"}


def _inventory(project: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    inv = project.read("inventory.json", None)
    if not isinstance(inv, dict):
        return {"present": False, "file": "inventory.json", "detail": "no inventory of its files was taken"}
    langs = ", ".join(str(x.get("language") if isinstance(x, dict) else x) for x in (inv.get("languages") or [])[:3])
    seq, at = _last(ctx["idx"], ("inventory_taken", "adopted"))
    return {"present": True, "file": "inventory.json", "at": at or _mtime(project.path("inventory.json")), "seq": seq,
            "revision": inv.get("revision"), "taken_once": True,
            "detail": f"{_n(int(inv.get('files') or 0), 'file')}" + (f" in {langs}" if langs else "")
                      + f", {_n(int(inv.get('http_routes') or 0), 'web route')}"}


def _channel(project: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    doc = project.read("agent_channel.json", None)
    posts = ((doc.get("messages") or doc.get("posts")) if isinstance(doc, dict)
             else doc if isinstance(doc, list) else None)
    if not posts:
        return {"present": False, "file": "agent_channel.json", "ages": False,
                "detail": "no message between Rihma and a coding agent yet"}
    ats = [at for p in posts if isinstance(p, dict) and (at := p.get("at"))]
    return {"present": True, "file": "agent_channel.json", "at": max(ats) if ats else None, "count": len(posts),
            "detail": f"{_n(len(posts), 'message')} between Rihma and coding agents"}


def _ledger(project: Any, ctx: dict[str, Any]) -> dict[str, Any]:
    from kernel.ledger import verify

    records = ctx["records"]
    check = verify(records)
    ats = [r["event"].get("at") for r in records if isinstance(r, dict) and isinstance(r.get("event"), dict)]
    last = next((a for a in reversed(ats) if a), None)
    broken = "" if check.intact else f"; the chain is broken at record {check.broken_seq}"
    return {"present": bool(records), "file": "ledger.jsonl", "at": last, "seq": len(records) - 1,
            "intact": check.intact, "broken_seq": check.broken_seq, "count": len(records), "activity": True,
            "detail": f"{_n(len(records), 'record')}, the chain {'intact' if check.intact else 'broken'}{broken}"}


def _adopted_only(project: Any) -> bool:
    return _is_adopted(project)


SOURCES: tuple[Source, ...] = (
    Source("origin", "Origin", "Where it came from", True, ("adopted", "intake_done", "request_replaced"),
           lambda p: True, _origin, ages=False),
    Source("repository", "Repository", "Its code", True, ("upstream_synced", "adopted", "merged"),
           lambda p: _is_adopted(p) or p.path("repo.git").exists(), _repository),
    Source("structure", "Structure scan", "What its code holds", True,
           ("repo_alignment_scanned", "alignment_scanned"), _adopted_only, _structure),
    Source("own_plans", "Own plans and results", "Its own plans", True, ("native_sources_read", "native_source_mapped"),
           _adopted_only, _own_plans),
    Source("assessment", "Assessment", "Code review", True, ("assessment_recorded",), _adopted_only, _assessment),
    Source("ledger", "Ledger", "Its record of events", True, (), lambda p: True, _ledger, ages=False),
    Source("material", "Folder map", "What was read of its folder", False, ("material_scanned", "material_added"),
           lambda p: p.path("material.json").exists(), _material),
    Source("conventions", "AI tool conventions", "Its rules for AI tools", False, ("agent_context_read",),
           _adopted_only, _conventions),
    Source("inventory", "Inventory", "Its files", False, ("inventory_taken",), _adopted_only, _inventory),
    Source("channel", "Agent channel", "Messages with coding agents", False, ("channel_posted",),
           lambda p: p.path("agent_channel.json").exists(), _channel, ages=False),
)
BY_ID = {s.id: s for s in SOURCES}
# The signed operation that reads a source again now, its words and what it reads (kernel/data_reread.py).
from kernel.data_reread import BEHIND_ONLY, REREAD  # noqa: E402

# -- freshness ------------------------------------------------------------------------------------------------------

def age_days(at: str | None, now: dt.datetime) -> float | None:
    if not at:
        return None
    try:
        return max(0.0, (now - dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))).total_seconds() / 86400)
    except ValueError:
        return None


def level(age: float | None) -> str:
    """high within a day, medium within a week, low beyond, none never."""
    if age is None:
        return "none"
    return "high" if age < HIGH_DAYS else "medium" if age < MEDIUM_DAYS else "low"


def age_said(age: float | None) -> str:
    if age is None:
        return "never"
    days = int(age)
    return "today" if days == 0 else "yesterday" if days == 1 else f"{days} days ago"


def _behind(row: dict[str, Any], sync: dict[str, Any]) -> str | None:
    """Why the source is behind the code: it was read before the last sync that brought new code, at another
    revision than the one synced; else None (a project never synced since it was brought in is never behind)."""
    rev, upstream = str(row.get("revision") or ""), str(sync.get("upstream") or "")
    raw = sync.get("new_commits")
    moved = raw if isinstance(raw, int) and not isinstance(raw, bool) else 0
    if row["id"] in ("repository", "origin", "ledger") or not upstream or not moved or not row.get("at") \
            or str(row["at"]) >= str(sync.get("at") or ""):
        return None
    if rev and (upstream.startswith(rev[:12]) or rev.startswith(upstream[:12])):
        return None
    at = f"at {rev[:12]} " if rev else ""
    return (f"read {at}on {str(row['at'])[:10]}; the code was synced after, on {str(sync.get('at'))[:10]} at "
            f"{upstream[:12]} ({_n(moved, 'new commit')} since it was brought in)")


def _state(src: Source, row: dict[str, Any]) -> tuple[str, str]:
    """The scorecard state and the cell's few words."""
    if row["id"] == "ledger":
        if not row["present"]:
            return "not_measured", "empty"
        return ("ok", f"{row['count']:,} records") if row.get("intact") else ("failing", "broken")
    if not row["present"]:
        if row.get("unmapped"):
            return "not_measured", "none mapped"
        return ("gap", "missing") if src.column else ("na", "none")
    if row.get("built_here") or not src.ages:
        return "ok", "built here" if row.get("built_here") else "recorded"
    if row.get("behind") and not row.get("taken_once"):
        return "look", "behind"
    return _aged(row)


def _aged(row: dict[str, Any]) -> tuple[str, str]:
    """The state by age: old is a look (as taken, for a source taken once), and code whose origin elsewhere was not
    read is a look too, never as fresh as the local copy's look."""
    if row.get("stale"):
        return "look", LEVELS[row["level"]] if row.get("at") else "only a local copy"
    if row["level"] == "low":
        return ("ok", "as taken") if row.get("taken_once") else ("look", "old")
    return "ok", LEVELS[row["level"]]


def _why(src: Source, row: dict[str, Any], title: str) -> str:
    when = f"read {age_said(row['age_days'])}" if row.get("at") else "never read"
    out = f"{title}, {src.plain[0].lower() + src.plain[1:]}: {row['detail']}"
    if src.ages and row["present"] and not row.get("built_here"):
        out += f"; {when} ({LEVELS[row['level']]})"
    if row.get("behind"):
        out += f"; behind: {row['behind']}"
    return out


def _fix_of(src: Source, row: dict[str, Any], project: Any) -> str | None:
    """The fix id when the source should be read again: missing, old or behind, and a signed operation reads it."""
    if src.id not in REREAD or row.get("built_here") or row.get("unmapped"):
        return None
    if src.id == "repository" and not _adopted(project):
        return None
    if src.id in BEHIND_ONLY:            # taken once: read again only when the code moved on since (FR-DAT2-AC-1)
        return f"data.{src.id}" if row["present"] and row.get("behind") else None
    if not row["present"]:
        return f"data.{src.id}.missing"
    if row["level"] in ("low", "none") or row.get("behind"):
        return f"data.{src.id}"
    return None


def _reread(src: Source, row: dict[str, Any], project: Any) -> dict[str, Any] | None:
    """The signed request that reads the source again now (its own cockpit route), for the drawer's button."""
    from kernel import assistant_ops

    if src.id not in REREAD or row.get("built_here") or row.get("unmapped"):
        return None
    if src.id == "repository" and not _adopted(project):
        return None
    op, label = REREAD[src.id]
    if op not in assistant_ops.OPS:
        return None
    req = assistant_ops.call(op, {}, project.pid)
    from kernel.data_reread import describe  # what the confirmation says: what is read, from where, what is written

    return {"op": op, "label": label, "method": req["method"], "path": req["path"],
            "control": assistant_ops.control(op), **describe(src.id, project)}


def context(project: Any) -> dict[str, Any]:
    """What every source reads from: the ledger and its index (read once per project)."""
    records = project.ledger().records()
    return {"records": records, "idx": index(records)}


def sources(project: Any, *, only: str | None = None, ctx: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Every source that applies to the project (or the one named ``only``), each with what it holds, when it was
    read, how fresh it is, whether the code moved on since, its scorecard state and its fix."""
    ctx = ctx or context(project)
    now = project.factory.clock.now()
    a = _adopted(project)
    sync = (a.get("last_sync") or {}) if a else {}
    title = project.meta.get("title") or project.pid
    rows = []
    for src in SOURCES:
        if (only and src.id != only) or not src.applies(project):
            continue
        got = src.read(project, ctx)
        row = {"id": src.id, "label": src.label, "plain": src.plain, "column": src.column, "present": False,
               "at": None, "seq": None, "revision": None, **got}
        row["age_days"] = age_days(row["at"], now) if row["present"] else None
        row["level"] = level(row["age_days"]) if row["present"] else "none"
        row["level_word"] = LEVELS[row["level"]]
        row["age_said"] = age_said(row["age_days"])
        row["behind"] = _behind(row, sync) if row["present"] else None
        row["state"], row["cell"] = _state(src, row)
        row["why"] = _why(src, row, title)
        row["fix"] = _fix_of(src, row, project)
        row["reread"] = _reread(src, row, project)
        row["seq"] = row["seq"] if isinstance(row.get("seq"), int) and row["seq"] >= 0 else None
        rows.append(row)
    return rows


def one(project: Any, sid: str) -> dict[str, Any]:
    """One source of the project; KeyError when it has no such source (or it does not apply there)."""
    if sid not in BY_ID:
        raise KeyError(f"no data source {sid!r}; the sources are {', '.join(BY_ID)}")
    rows = sources(project, only=sid)
    if not rows:
        raise KeyError(f"{BY_ID[sid].label} does not apply to {project.meta.get('title') or project.pid}")
    return rows[0]


def worst_level(rows: list[dict[str, Any]]) -> str | None:
    """The freshness of the project as a whole: the worst level among the sources that are read again over time
    (its code, what its code holds, its own plans, the code review); None when it has none of them (a project
    built here, or one with no code yet). A missing one counts as never read."""
    aged = [r["level"] for r in rows if r["column"] and BY_ID[r["id"]].ages and not r.get("built_here")
            and not r.get("unmapped")]
    return min(aged, key=lambda lv: LEVEL_RANK[lv], default=None)


def summary(factory: Any) -> dict[str, Any]:
    """Every visible project's sources in short: freshness, what is old or missing, and the sentence a person reads
    first (what this tells, and what to do)."""
    out = [_in_short(p) for p in factory.projects() if not p.pid.startswith("_")]
    counts = {lv: sum(1 for r in out if r["level"] == lv) for lv in LEVELS}
    counts["nothing"] = sum(1 for r in out if r["level"] is None)
    return {"projects": out, "levels": counts, "with_problems": sum(1 for r in out if r["problems"]),
            "fixable": sum(1 for r in out if r["fixes"]), **explain(out, counts)}


def _in_short(project: Any) -> dict[str, Any]:
    """One project's sources in short: its freshness, the columns that are old, behind, missing or failing, its fixes."""
    rows = sources(project)
    bad = [r for r in rows if r["column"] and r["state"] in ("look", "gap", "failing")]
    keep = ("id", "plain", "label", "state", "cell", "fix")
    return {"project": project.pid, "title": project.meta.get("title") or project.pid, "level": worst_level(rows),
            "problems": [{k: r[k] for k in keep} for r in bad], "fixes": sorted({r["fix"] for r in rows if r["fix"]})}


def explain(rows: list[dict[str, Any]], counts: dict[str, int]) -> dict[str, str]:
    """What the sources grid tells a person and what to do, in plain words built from its own numbers."""
    n = len(rows)
    if not n:
        return {"tells": "No project is here yet, so Rihma knows nothing to show.",
                "do": "Bring in a project: its sources and their freshness appear here."}
    bad = [r for r in rows if r["problems"]]
    worst = sorted(bad, key=lambda r: -len(r["problems"]))[:3]
    named = "; ".join(f"{r['title']}: " + ", ".join(f"{x['plain'].lower()} {x['cell']}" for x in r["problems"][:3])
                      for r in worst)
    tells = (f"Where Rihma's knowledge of your {_n(n, 'project')} comes from and how fresh it is: "
             f"{counts['high']} fresh today, {counts['medium']} read this week, {counts['low']} older than a week, "
             f"{counts['none']} with something never read"
             + (f", {counts['nothing']} with nothing to read again (built here, or no code yet)"
                if counts.get("nothing") else "") + ".")
    if not bad:
        return {"tells": tells, "do": "Nothing is old or missing: no action needed."}
    fixable = sum(1 for r in rows if r["fixes"])
    do = (f"{_n(len(bad), 'project')} have something old or missing ({named}). "
          + (f"Rihma can read {_n(fixable, 'project')} again for you: press a cell, or apply its suggestion to all "
             "at once." if fixable else "Press a cell to see why and what to do."))
    return {"tells": tells, "do": do}


plural = _n

__all__ = ["BY_ID", "LEVELS", "REREAD", "SOURCES", "age_days", "explain", "level", "one", "sources", "summary"]
