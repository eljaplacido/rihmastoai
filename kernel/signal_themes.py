"""What people say, grouped into themes, and a theme made a change on one confirmation (FR-SIG1).

Triage one signal at a time does not scale to hundreds of reports: here a project's collected signals (every
connected source's last read, kernel/signal_sources.py, and the reports testers filed on Try it) are grouped into
**themes**, by rule and without a model, so a confidential project is themed the same way:

1. the record's own area (a file that says ``area``, an issue's first label, an incident's kind): ``area = ...``;
2. else shared words: a record joins the first theme it shares two or more significant words with, else starts
   one; the theme is named after its most common words: ``shared words: boat, dock``.

Each theme says how many are open (a record whose source keeps no status counts as open, and says so), how many
there are in all, their kinds, a 12-week trend, who said them (people or the running system) and the change made
from it. ``to_change`` makes one change card from a theme (``change.submit`` and the change's triage by rule),
signed by the person, naming every signal it covers; when people said them the change's voice is the end user's,
so the Square's End users test lane counts it. A record marked noise leaves every count, with who said so and why.
Kept in ``signal_themes.json``: the changes made from themes and the noise marks.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from typing import Any

from kernel import signal_sources as ss
from kernel.store import updating_json

FILE = "signal_themes.json"
WEEKS = 12
MAX_REFS = 120
_SLUG = re.compile(r"[^a-z0-9]+")


def store(project: Any) -> dict[str, Any]:
    return project.read(FILE, None) or {"changes": {}, "noise": {}}


def records(project: Any, *, with_noise: bool = False) -> list[dict[str, Any]]:
    """Every collected signal of the project, each with its ref (``<source>:<id>``), source, family and whether its
    source is stopped; the Try it reports with the ref ``tryit:<card>``."""
    from kernel import signal_adapters as sa

    kept, noise = ss.kept(project), store(project)["noise"]
    out = []
    for s in ss.sources(project):
        for r in (kept.get(s["id"]) or {}).get("records") or []:
            out.append(r | {"ref": f"{s['id']}:{r['id']}", "source": s["id"], "family": s["family"],
                            "stopped": s.get("state") == "stopped", "label": s["label"]})
    out += [r | {"ref": f"tryit:{r['id']}", "source": "tryit", "family": "testers", "stopped": False,
                 "label": "the reports testers filed on Try it"} for r in sa.tryit(project)]
    return out if with_noise else [r for r in out if r["ref"] not in noise]


def slug(text: str) -> str:
    return _SLUG.sub("-", str(text).lower()).strip("-")[:60] or "other"


def _words(text: str) -> set[str]:
    from kernel.signals import _words as words

    return words(text)


def _keys(recs: list[dict[str, Any]]) -> dict[str, tuple[str, str, str]]:
    """Each record's theme: {ref: (key, label, reason)}, by its area, else by the words it shares with others."""
    out: dict[str, tuple[str, str, str]] = {}
    groups: list[tuple[set[str], list[str], Counter[str]]] = []
    for r in recs:
        if r.get("area"):
            out[r["ref"]] = (f"area:{slug(r['area'])}", str(r["area"]), f"area = {r['area']}")
            continue
        w = _words(r["text"])
        home = next((g for g in groups if len(g[0] & w) >= 2), None)
        if home is None:
            home = (set(w), [], Counter())
            groups.append(home)
        home[0].update(w)
        home[1].append(r["ref"])
        home[2].update(w)
    for _, refs, counts in groups:
        top = [w for w, _ in counts.most_common(3)] or ["other"]
        for ref in refs:
            out[ref] = (f"words:{'-'.join(top[:2])}", ", ".join(top), f"shared words: {', '.join(top[:2])}")
    return out


def week_of(at: str | None) -> dt.date | None:
    """The Monday of the week a date falls in."""
    try:
        d = dt.date.fromisoformat(str(at or "")[:10])
    except ValueError:
        return None
    return d - dt.timedelta(days=d.weekday())


def weeks(now: str, n: int = WEEKS) -> list[dt.date]:
    """The Mondays of the last ``n`` weeks, oldest first, ending with this week."""
    this = week_of(now) or dt.date.today()
    return [this - dt.timedelta(weeks=i) for i in range(n - 1, -1, -1)]


def _open_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The records still open: a source that keeps no status counts as open (said so on the theme)."""
    return [r for r in rows if r.get("status") in ("open", None)]


def _theme(key: str, label: str, reason: str, rows: list[dict[str, Any]], cols: list[dt.date],
           change: dict[str, Any] | None) -> dict[str, Any]:
    at = Counter(week_of(r.get("at")) for r in rows)
    rows = sorted(rows, key=lambda r: (r.get("status") not in ("open", None), str(r.get("at") or "")))
    return {"key": key, "label": label, "by": key.split(":")[0], "reason": reason, "open": len(_open_rows(rows)),
            "total": len(rows), "fixed": sum(1 for r in rows if r.get("status") in ("fixed", "closed")),
            "no_status": sum(1 for r in rows if r.get("status") is None),
            "kinds": dict(Counter(str(r.get("kind") or "said") for r in rows).most_common(5)),
            "voices": dict(Counter(r.get("voice") or "unknown" for r in rows)),
            "weeks": [at.get(c, 0) for c in cols], "families": sorted({r["family"] for r in rows}),
            "refs": [r["ref"] for r in rows][:MAX_REFS], "change": change}


def themes(project: Any, now: str, recs: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """The project's themes, the most open first; each with the change made from it, when one was."""
    from kernel.canon import Canon

    recs = records(project) if recs is None else recs
    keys, made = _keys(recs), store(project)["changes"]
    by: dict[str, list[dict[str, Any]]] = {}
    named: dict[str, tuple[str, str]] = {}
    for r in recs:
        key, label, reason = keys[r["ref"]]
        by.setdefault(key, []).append(r)
        named[key] = (label, reason)
    cols, canon, out = weeks(now), Canon(project), []
    for key, rows in by.items():
        change = None
        if key in made:
            try:
                card = canon.get_card(made[key]["card"])
                change = {"card": card["id"], "state": card["state"], "title": card["title"], "at": made[key]["at"],
                          "refs": list(made[key].get("refs") or [])}
            except KeyError:
                change = None
        out.append(_theme(key, *named[key], rows, cols, change))
    return sorted(out, key=lambda t: (-t["open"], -t["total"], t["label"]))


def _text(t: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    said = "\n".join(f"- {r['text'][:200]} ({r['ref']})" for r in rows[:8])
    more = f"\n... and {len(rows) - 8} more on the Square" if len(rows) > 8 else ""
    return (f"[theme: {t['label']}] {t['open']} open of {t['total']} signals ({t['reason']}) say:\n{said}{more}")


def _changeable(t: dict[str, Any] | None, project: Any, key: str) -> dict[str, Any]:
    if t is None:
        raise ss.SignalRefused(f"no theme {key!r} on {project.pid} now: its signals may be fixed or marked noise")
    if t["change"] and t["change"]["state"] == "open":
        raise ss.SignalRefused(f"{t['change']['card']} covers this theme already")
    if not t["open"]:
        raise ss.SignalRefused(f"every signal of {t['label']} is fixed or closed already: nothing is left to change")
    return t


def to_change(factory: Any, project: Any, key: str, *, person: str, persona: str) -> dict[str, Any]:
    """Make one change from a theme, signed; refused when an open change already covers it."""
    from kernel.canon import Canon
    from kernel.change import submit, triage

    ss._signer(person, persona)
    recs = records(project)
    t = _changeable(next((x for x in themes(project, factory.clock.stamp(), recs) if x["key"] == key), None),
                    project, key)
    rows = [r for r in recs if r["ref"] in set(t["refs"])]
    open_rows = _open_rows(rows)
    card = submit(project, persona=persona, person=person.strip(), text=_text(t, open_rows))
    people = sum(1 for r in open_rows if r.get("voice") == "person") * 2 >= len(open_rows)
    with Canon(project).edit_card(card["id"]) as c:
        c["payload"].update(theme=key, theme_label=t["label"], signals=[r["ref"] for r in open_rows][:MAX_REFS],
                            filed_as=persona, **({"source": "end_user"} if people else {}))
    result = triage(project, card["id"], model=None)
    with updating_json(project.path(FILE), {"changes": {}, "noise": {}}) as doc:
        doc["changes"][key] = {"card": card["id"], "at": factory.clock.stamp(), "by": person.strip(),
                               "refs": [r["ref"] for r in open_rows][:MAX_REFS]}
    project.log("signal_theme_changed", {"theme": key, "card": card["id"], "signals": len(open_rows),
                                         "person": person.strip(), "persona": persona})
    return {"card": card["id"], "theme": key, "label": t["label"], "signals": len(open_rows), "triage": result}


def mark_noise(factory: Any, project: Any, ref: str, *, person: str, persona: str, reason: str) -> dict[str, Any]:
    """Mark one collected signal as noise (a test, a duplicate, not about this product): it leaves every count."""
    ss._signer(person, persona)
    if not any(r["ref"] == ref for r in records(project, with_noise=True)):
        raise KeyError(f"no signal {ref} on {project.pid}")
    why = str(reason or "").strip()[:300]
    if not why:
        raise ss.SignalRefused("say why it is noise: the mark is kept with your name")
    with updating_json(project.path(FILE), {"changes": {}, "noise": {}}) as doc:
        doc["noise"][ref] = {"by": person.strip(), "persona": persona, "at": factory.clock.stamp(), "why": why}
    project.log("signal_marked", {"signal": ref, "verdict": "noise", "why": why, "person": person.strip(),
                                  "persona": persona})
    return {"signal": ref, "verdict": "noise", "why": why}


__all__ = ["FILE", "mark_noise", "records", "slug", "store", "themes", "to_change", "week_of", "weeks"]
