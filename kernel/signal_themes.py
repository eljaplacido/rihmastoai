"""What people say, grouped into themes, and a theme made a change on one confirmation (FR-SIG1).

Triage one signal at a time does not scale to hundreds of reports: here a project's collected signals (every
connected source's last read, kernel/signal_sources.py, and the reports testers filed on Try it) are grouped into
**themes**, by rule and without a model, so a confidential project is themed the same way:

1. the record's own area (a file that says ``area``, an issue's first label, an incident's kind): ``area = ...``;
2. else shared words: a record joins the first theme it shares two or more significant words with, else starts
   one; the theme is named after its most common words: ``shared words: boat, dock``.

Each theme says how many are open (kernel/finding_state.py), how many say no status (a play-test note keeps none),
how many are **undecided** (open or with no status: what is left to act on, which ranks themes and decides whether a
change can be made from one; never "all fixed" while any is left), how many there are in all, their kinds, a 12-week trend, who said them (people or the running system) and the change made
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

from kernel import finding_state
from kernel import signal_sources as ss
from kernel.store import updating_json

FILE = "signal_themes.json"
WEEKS = 12
MAX_REFS = 120
_SLUG = re.compile(r"[^a-z0-9]+")


def store(project: Any) -> dict[str, Any]:
    """The changes made from themes and the noise marks; a theme's name, merge and noise as people set them
    (kernel/signal_theme_edits.py)."""
    return {"changes": {}, "noise": {}, "names": {}, "merged": {}, "noise_themes": {}} | (project.read(FILE, None)
                                                                                          or {})


def records(project: Any, *, with_noise: bool = False, marked: bool = True) -> list[dict[str, Any]]:
    """Every collected signal of the project, each with its ref (``<source>:<id>``), source, family and whether its
    source is stopped; the Try it reports with the ref ``tryit:<card>``; the needs held on the Square about it
    (``held:S-<n>``); those moved here from another project (``moved:<pid>/<ref>``), less those moved away.
    ``marked``: as people marked them (a
    reopened one reads open, kernel/signal_marks.py); without noise, a theme marked noise leaves too."""
    from kernel import signal_adapters as sa
    from kernel import signal_inbox, signal_marks, signal_move, signal_record, signal_theme_edits

    kept, noise = ss.kept(project), store(project)["noise"]
    out = []
    for s in ss.sources(project):
        rows = (signal_inbox.live(project, s) if s.get("adapter") == "inbox"   # push-fed: as kept now (SIG1-AC-15)
                else (kept.get(s["id"]) or {}).get("records") or [])
        for r in rows:
            out.append(r | {"ref": f"{s['id']}:{r['id']}", "source": s["id"], "family": s["family"],
                            "stopped": s.get("state") == "stopped", "label": s["label"]})
    out += [r | {"ref": f"tryit:{r['id']}", "source": "tryit", "family": "testers", "stopped": False,
                 "label": "the reports testers filed on Try it"} for r in sa.tryit(project)]
    out += signal_record.held_records(project.factory, project)   # needs held on the Square with it (FR-SIG1-AC-10)
    out = signal_move.applied(project, out)   # moved out to another project, or in from one (FR-SIG1-AC-14)
    out = signal_marks.apply(project, out) if marked else out   # told, reopened, the tester's verdict (FR-SGA1)
    return out if with_noise else signal_theme_edits.unnoised(project, [r for r in out if r["ref"] not in noise],
                                                                         _keys)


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


def undecided(r: dict[str, Any]) -> bool:
    """Left to act on: open by the one rule (kernel/finding_state.py), or saying no status (a play-test note says
    none, yet it is what was heard); never one fixed, closed or won't fix."""
    return finding_state.is_open(r) or finding_state.said_none(r)


def _undecided(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What a change from a theme covers: its undecided records."""
    return [r for r in rows if undecided(r)]


def left_said(open_n: int, no_status: int) -> str:
    """What is left to act on, in words: "2 open, 3 with no status", "4 with no status", "all fixed or closed"."""
    parts = ([f"{open_n} open"] if open_n else []) + ([f"{no_status} with no status"] if no_status else [])
    return ", ".join(parts) or "all fixed or closed"


def rank(t: dict[str, Any]) -> tuple[int, int, str]:
    """Themes in order: the most left to act on first, then the largest, then by name."""
    return -t["undecided"], -t["total"], str(t["label"])


def _counts(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """A theme's counts: open, with no status, undecided (the two together), in words, in all and fixed."""
    open_n, none = sum(1 for r in rows if finding_state.is_open(r)), sum(1 for r in rows if finding_state.said_none(r))
    return {"open": open_n, "no_status": none, "undecided": open_n + none, "left": left_said(open_n, none),
            "total": len(rows), "fixed": sum(1 for r in rows if r.get("status") in ("fixed", "closed"))}


def _theme(key: str, label: str, reason: str, rows: list[dict[str, Any]], cols: list[dt.date],
           change: dict[str, Any] | None) -> dict[str, Any]:
    at = Counter(week_of(r.get("at")) for r in rows)
    rows = sorted(rows, key=lambda r: (not undecided(r), str(r.get("at") or "")))
    return {"key": key, "label": label, "by": key.split(":")[0], "reason": reason, **_counts(rows),
            "kinds": dict(Counter(str(r.get("kind") or "said") for r in rows).most_common(5)),
            "voices": dict(Counter(r.get("voice") or "unknown" for r in rows)),
            "weeks": [at.get(c, 0) for c in cols], "families": sorted({r["family"] for r in rows}),
            "refs": [r["ref"] for r in rows][:MAX_REFS], "change": change}


def themes(project: Any, now: str, recs: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """The project's themes, the most left to act on first; each with the change made from it, when one was."""
    from kernel.canon import Canon

    from kernel import signal_theme_edits

    recs = records(project) if recs is None else recs
    doc = store(project)
    keys, made = signal_theme_edits.apply(_keys(recs), doc), doc["changes"]   # renamed, merged, noise (FR-SGA1)
    by: dict[str, list[dict[str, Any]]] = {}
    named: dict[str, tuple[str, str]] = {}
    for r in (r for r in recs if r["ref"] in keys):
        key, label, reason = keys[r["ref"]]
        by.setdefault(key, []).append(r)
        named[key] = (label, reason)
    cols, canon, out = weeks(now), Canon(project), []
    for key, rows in by.items():
        change = None
        if key in made:
            try:
                card = canon.get_card(made[key]["card"])
                joined = list(made[key].get("joined") or [])   # signals that arrived after it was made (FR-SGA1)
                change = {"card": card["id"], "state": card["state"], "title": card["title"], "at": made[key]["at"],
                          "refs": list(made[key].get("refs") or []), "joined": len(joined), "joined_list": joined}
            except KeyError:
                change = None
        out.append(_theme(key, *named[key], rows, cols, change))
    return sorted(out, key=rank)


def _text(t: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    said = "\n".join(f"- {r['text'][:200]} ({r['ref']})" for r in rows[:8])
    more = f"\n... and {len(rows) - 8} more on the Square" if len(rows) > 8 else ""
    return (f"[theme: {t['label']}] {t['left']} of {t['total']} signals ({t['reason']}) say:\n{said}{more}")


def _changeable(t: dict[str, Any] | None, project: Any, key: str) -> dict[str, Any]:
    if t is None:
        raise ss.SignalRefused(f"no theme {key!r} on {project.pid} now: its signals may be fixed or marked noise")
    if t["change"] and t["change"]["state"] == "open":
        raise ss.SignalRefused(f"{t['change']['card']} covers this theme already")
    if not t["undecided"]:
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
    open_rows = _undecided(rows)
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


__all__ = ["FILE", "left_said", "mark_noise", "rank", "records", "slug", "store", "themes", "to_change", "undecided",
           "week_of", "weeks"]
