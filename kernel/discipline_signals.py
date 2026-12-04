"""The discipline board's signals (FR-STA2-AC-3..5, for kernel/discipline_board.py): needs between disciplines, a
heartbeat per discipline and each discipline's handbook, read by rule from the project's folders where they are.

Files read (in every folder of the project on this computer, at its top or under ``docs/``):

- ``NEEDS.md``: one need per line, "<From> needs <what> from <To> [by YYYY-MM-DD] [(since YYYY-MM-DD)]", a ticked
  box ("- [x]") or "(met)" being met; ``needs.json``: ``[{from, to, what, due, since, state}]``;
- ``UPDATES.md`` (the updates feed): "YYYY-MM-DD <Discipline>: what happened"; a line with a question that says
  "waiting on <Discipline>" is a need from the line's discipline to that one.

Nothing here writes; git is read without locks (kernel/material_git.py).
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import re
from pathlib import Path
from typing import Any

NEED_KEYS = ("needs", "depends_on", "dependencies", "blocked_by", "waiting_on", "waits_on", "requires")
DUE_KEYS = ("due", "due_date", "deadline", "needed_by", "need_by")
FIELD_KEYS = ("discipline", "team", "department", "role", "label", "labels", "area", "track", "craft")
NEED_FILES = ("NEEDS.md", "needs.md", "docs/NEEDS.md", "docs/needs.md", "Production/NEEDS.md")
NEED_JSON = ("needs.json", "docs/needs.json", "Production/needs.json")
UPDATE_FILES = ("UPDATES.md", "updates.md", "docs/UPDATES.md", "Production/UPDATES.md")
DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
NEED_LINE = re.compile(r"^\s*(?:[-*+]\s*)?(?:\[(?P<box>[ xX])\]\s*)?(?P<from>[A-Za-z][\w/ -]{0,30}?)\s+needs?\s+"
                       r"(?P<what>.+?)\s+from\s+(?P<to>[A-Za-z][\w/ -]{0,30}?)(?:\s+by\s+(?P<due>\d{4}-\d{2}-\d{2}))?"
                       r"(?P<rest>\s*\(.*\))?\s*\.?\s*$", re.I)
UPDATE_LINE = re.compile(
    r"^\s*(?:[-*+]\s*)?(?P<date>\d{4}-\d{2}-\d{2})?\s*[:\-–]?\s*(?P<who>[A-Za-z][\w/ -]{0,30}?)\s*:\s*(?P<text>.+)$")
WAITING = re.compile(r"\bwaiting on\s+(?:the\s+)?(?P<to>[A-Za-z][\w/-]{0,30})", re.I)
MAX_WALK = 2000
CHIP = {"high": "fresh", "medium": "medium", "low": "stale", "none": "not_measured"}


def fields_of(rec: dict[str, Any]) -> dict[str, Any]:
    """An item's discipline words, the codes it needs and its due date, from its own fields."""
    words: list[str] = []
    for k in FIELD_KEYS:
        v = rec.get(k)
        words += [str(x) for x in v] if isinstance(v, list) else [str(v)] if v not in (None, "") else []
    needs: list[str] = []
    for k in NEED_KEYS:
        v = rec.get(k)
        needs += [str(x).strip().upper() for x in (v if isinstance(v, list) else [v] if v else [])
                  if isinstance(x, (str, int)) and str(x).strip()]
    due = next((str(rec[k])[:10] for k in DUE_KEYS if rec.get(k)), None)
    return {"words": words[:12], "needs": needs[:20], "due": due if due and DATE.fullmatch(due) else None}


def _day(text: Any) -> dt.datetime | None:
    m = DATE.search(str(text or ""))
    if not m:
        return None
    try:
        return dt.datetime.fromisoformat(m.group(1)).replace(tzinfo=dt.UTC)
    except ValueError:
        return None


def _when(stamp: Any) -> dt.datetime | None:
    if not stamp:
        return None
    try:
        t = dt.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return _day(stamp)
    return t if t.tzinfo else t.replace(tzinfo=dt.UTC)


def _lines(rts: list[dict[str, Any]], names: tuple[str, ...]) -> list[tuple[str, int, str, str]]:
    """(root label, line number, line, relative path) of the first of ``names`` found in each folder."""
    out = []
    for r in rts:
        for rel in names:
            p = Path(r["path"]) / rel
            if p.is_file():
                try:
                    text = p.read_text(encoding="utf-8", errors="replace")[:256 * 1024]
                except OSError:
                    continue
                out += [(r["label"], i, line, rel) for i, line in enumerate(text.splitlines(), 1)]
                break
    return out


def _disc(words: str, disc: list[dict[str, Any]]) -> str | None:
    from kernel.discipline_board import _match

    return _match(words, disc)


def _edge(src: str, to: str, what: str, state: str, where: str, since: dt.datetime | None, now: dt.datetime,
          kind: str, due: str | None = None, item: str | None = None) -> dict[str, Any]:
    days = (now - since).days if since else None
    return {"from": src, "to": to, "what": what[:200], "state": state, "source": where, "kind": kind, "due": due,
            "item": item, "since": since.date().isoformat() if since else None, "open_days": days,
            "open_said": "not measured" if days is None or state == "met" else f"open {days} day{'s' * (days != 1)}"}


def _state(met: bool, due: str | None, now: dt.datetime) -> str:
    if met:
        return "met"
    d = _day(due)
    return "late" if d is not None and d.date() < now.date() else "open"


def _item_needs(cards: list[dict[str, Any]], fields: dict[str, Any], now: dt.datetime) -> list[dict[str, Any]]:
    by_code = {str(c.get("code") or "").upper(): c for c in cards if c.get("code")}
    out = []
    for c in cards:
        own = fields.get(str(c.get("code") or "").upper()) or {}
        for code in own.get("needs") or []:
            t = by_code.get(code)
            if t is None or t["discipline"] == c["discipline"]:
                continue
            src = c.get("source") or {}
            where = f"{src.get('path')}:{src.get('line')}" if src.get("line") else str(src.get("path") or "")
            out.append(_edge(c["discipline"], t["discipline"], f"{code} {t.get('title') or ''}".strip(),
                             _state(t.get("column") == "done", own.get("due"), now), where, _when(c.get("at")), now,
                             "item", own.get("due"), str(c.get("code"))))
    return out


def _md_need(line: str, where: str, disc: list[dict[str, Any]], now: dt.datetime) -> dict[str, Any] | None:
    """One NEEDS.md line as a need between two disciplines, or None."""
    m = NEED_LINE.match(line)
    if m is None:
        return None
    src, to = _disc(m.group("from"), disc), _disc(m.group("to"), disc)
    if not src or not to or src == to:
        return None
    rest = m.group("rest") or ""
    met = (m.group("box") or "").lower() == "x" or bool(re.search(r"\b(met|done)\b", rest, re.I))
    since = re.search(r"since\s+(\d{4}-\d{2}-\d{2})", rest)
    return _edge(src, to, m.group("what"), _state(met, m.group("due"), now), where,
                 _day(since.group(1)) if since else None, now, "needs file", m.group("due"))


def _json_rows(root: str) -> tuple[str | None, list[Any]]:
    """The first needs.json of a folder and its rows (a list, or ``{needs: [...]}``)."""
    rel = next((n for n in NEED_JSON if (Path(root) / n).is_file()), None)
    if rel is None:
        return None, []
    try:
        rows = json.loads((Path(root) / rel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return rel, []
    rows = rows.get("needs") if isinstance(rows, dict) else rows
    return rel, rows if isinstance(rows, list) else []


def _json_need(row: Any, where: str, disc: list[dict[str, Any]], now: dt.datetime) -> dict[str, Any] | None:
    row = row if isinstance(row, dict) else {}
    src, to = _disc(str(row.get("from")), disc), _disc(str(row.get("to")), disc)
    if not src or not to or src == to:
        return None
    met = str(row.get("state") or "").lower() in ("met", "done")
    return _edge(src, to, str(row.get("what") or ""), _state(met, row.get("due"), now), where, _day(row.get("since")),
                 now, "needs file", row.get("due"))


def _file_needs(rts: list[dict[str, Any]], disc: list[dict[str, Any]], now: dt.datetime) -> list[dict[str, Any]]:
    out = [_md_need(line, f"{rel}:{i}", disc, now) for _, i, line, rel in _lines(rts, NEED_FILES)]
    for r in rts:
        rel, rows = _json_rows(r["path"])
        out += [_json_need(row, f"{rel}#{n}", disc, now) for n, row in enumerate(rows, 1)]
    return [e for e in out if e is not None]


def _question_needs(rts: list[dict[str, Any]], disc: list[dict[str, Any]], now: dt.datetime) -> list[dict[str, Any]]:
    out = []
    for _, i, line, rel in _lines(rts, UPDATE_FILES):
        m, w = UPDATE_LINE.match(line), WAITING.search(line)
        if not m or not w or "?" not in line:
            continue
        src, to = _disc(m.group("who"), disc), _disc(w.group("to"), disc)
        if src and to and src != to:
            out.append(_edge(src, to, m.group("text"), "open", f"{rel}:{i}", _day(m.group("date")), now, "question"))
    return out


def needs(cards: list[dict[str, Any]], fields: dict[str, Any], rts: list[dict[str, Any]],
          disc: list[dict[str, Any]], now: dt.datetime) -> list[dict[str, Any]]:
    """Every need between two disciplines, late first, then open (oldest first), then met."""
    rows = _item_needs(cards, fields, now) + _file_needs(rts, disc, now) + _question_needs(rts, disc, now)
    order = {"late": 0, "open": 1, "met": 2}
    return sorted(rows, key=lambda e: (order[e["state"]], -(e["open_days"] or 0)))[:300]


# -- heartbeats ----------------------------------------------------------------------------------------------------

def _folder_last(root: Path, folder: str) -> str | None:
    """The newest change of a folder: its last commit when the root keeps its history, else its newest file."""
    from kernel.material_git import git

    p = root / folder
    if not p.is_dir():
        return None
    if (root / ".git").exists():
        out = (git(root, "log", "-1", "--format=%cI", "--", folder, timeout=15) or "").strip()
        if out:
            return out
    newest, seen = 0.0, 0
    for dirpath, dirs, files in os.walk(p):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for f in files:
            seen += 1
            with contextlib.suppress(OSError):
                newest = max(newest, (Path(dirpath) / f).stat().st_mtime)
            if seen > MAX_WALK:
                break
        if seen > MAX_WALK:
            break
    return dt.datetime.fromtimestamp(newest, dt.UTC).isoformat() if newest else None


def not_measured(d: dict[str, Any]) -> dict[str, Any]:
    return {"id": d["id"], "label": d["label"], "state": "not_measured", "at": None, "from": None,
            "confidence": "none", "said": "no heartbeat read"}


def _updates_last(rts: list[dict[str, Any]], disc: list[dict[str, Any]]) -> dict[str, dt.datetime]:
    out: dict[str, dt.datetime] = {}
    for _, _, line, _ in _lines(rts, UPDATE_FILES):
        m = UPDATE_LINE.match(line)
        when = _day(m.group("date")) if m else None
        did = _disc(m.group("who"), disc) if m else None
        if did and when and (did not in out or when > out[did]):
            out[did] = when
    return out


def heartbeats(cards: list[dict[str, Any]], rts: list[dict[str, Any]], disc: list[dict[str, Any]],
               now: dt.datetime) -> list[dict[str, Any]]:
    """Each discipline's newest sign of life, its source and how fresh it is; not measured when none was read."""
    from kernel.project_scan import confidence

    feed = _updates_last(rts, disc)
    out = []
    for d in disc:
        seen: list[tuple[dt.datetime, str]] = []
        for r in rts:
            for f in d.get("folders") or []:
                at = _when(_folder_last(Path(r["path"]), f.replace("*", "").strip("/")) if "*" not in f else None)
                if at:
                    seen.append((at, f"changes in {f}/"))
        mine = [_when(c.get("at")) for c in cards if c.get("discipline") == d["id"]]
        seen += [(t, "its cards' changes") for t in mine if t]
        if d["id"] in feed:
            seen.append((feed[d["id"]], "the updates feed"))
        if not seen:
            out.append(not_measured(d))
            continue
        at, src = max(seen, key=lambda x: x[0])
        conf = confidence(at.isoformat(), now)
        out.append({"id": d["id"], "label": d["label"], "state": CHIP[conf], "at": at.isoformat(), "from": src,
                    "confidence": conf, "said": f"last sign of life {at.date().isoformat()} ({src})"})
    return out


# -- handbooks -----------------------------------------------------------------------------------------------------

def _heading(root: Path, label: str) -> tuple[str, int] | None:
    p = root / "HANDBOOK.md"
    if not p.is_file():
        return None
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    pat = re.compile(rf"(?<![a-z0-9]){re.escape(label.lower())}(?![a-z0-9])")
    hit = next((i for i, ln in enumerate(lines, 1) if ln.startswith("#") and pat.search(ln.lower())), None)
    return ("HANDBOOK.md", hit) if hit else None


def _handbook(root: Path, d: dict[str, Any]) -> tuple[str, int | None] | None:
    names = {d["id"], d["id"].replace("_", "-"), d["label"].lower().replace("/", "-").replace(" ", "-")}
    for n in sorted(names):
        for rel in (f"handbook/{n}.md", f"Handbook/{n}.md", f"docs/handbook/{n}.md"):
            if (root / rel).is_file():
                return rel, None
    for pat in (f"docs/handbook*/{d['id']}*.md", f".claude/skills/{d['id']}*/SKILL.md"):
        hit = next(iter(sorted(root.glob(pat))), None)
        if hit is not None:
            return hit.relative_to(root).as_posix(), None
    for f in d.get("folders") or []:
        for name in ("HANDBOOK.md", "README.md"):
            if "*" not in f and (root / f / name).is_file():
                return f"{f}/{name}", None
    return _heading(root, d["label"])


def handbooks(rts: list[dict[str, Any]], disc: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each discipline's handbook where the rules find one, else a gap with how to add it."""
    out = []
    for d in disc:
        hit = next(((r, found) for r in rts if (found := _handbook(Path(r["path"]), d))), None)
        if hit:
            (r, (rel, line)) = hit
            out.append({"id": d["id"], "label": d["label"], "found": True, "root": r["label"], "path": rel,
                        "line": line})
            continue
        folder = next((f for f in d.get("folders") or [] if "*" not in f), d["label"])
        out.append({"id": d["id"], "label": d["label"], "found": False, "gap": True,
                    "how": f"Add {folder}/HANDBOOK.md (or handbook/{d['id']}.md): how {d['label']} works, its tools, "
                           f"what it hands to other disciplines and what it needs from them. Ask Rihma how."})
    return out


__all__ = ["fields_of", "handbooks", "heartbeats", "needs", "not_measured"]
