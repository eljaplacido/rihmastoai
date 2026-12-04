"""A theme renamed, merged into another or marked noise by a person (FR-SGA1).

Themes are made by rule (kernel/signal_themes.py: the record's area, else the words it shares), so a rule's name can
be wrong ("shared words: boat, dock"), two themes can be one thing, and a whole theme can be noise (a test run, a
bot). A person says so here, signed, logged in the project's ledger and kept in the same ``signal_themes.json``:

- ``names`` {key: {label, by, persona, at}}: ``rename`` (2 to 80 characters), ``signal_theme_renamed``;
- ``merged`` {key: {into, into_label, by, persona, at}}: ``merge`` into another theme, ``signal_theme_merged``;
  refused for a theme into itself, a theme that is not there, a cycle, and a theme whose own change is still open
  ("C-0042 covers it: decide it first");
- ``noise_themes`` {key: {by, persona, why, at, refs}}: ``mark_noise``: the whole theme leaves every count, its
  signals listed in the mark; ``unmark`` undoes it (``signal_theme_noise``, ``signal_theme_noise_undone``), and
  ``noise_marks`` lists the marks so the Square says each and offers Count it again.

``apply`` rewrites a {ref: (key, label, reason)} map as people edited it; ``unnoised`` drops a noise theme's
signals from the records; ``stale`` lists the edits whose theme is no longer found (word clusters shift as signals
arrive), kept and said, never dropped silently.
"""

from __future__ import annotations

from typing import Any, Callable

from kernel import signal_sources as ss
from kernel.store import updating_json

LABEL = (2, 80)
DEFAULT: dict[str, Any] = {"changes": {}, "noise": {}, "names": {}, "merged": {}, "noise_themes": {}}
Keys = dict[str, tuple[str, str, str]]


def resolve(key: str, merged: dict[str, Any]) -> str:
    """Where a theme's signals go: the end of its chain of merges (a cycle stops where it closes)."""
    seen = {key}
    while key in merged and merged[key].get("into") not in seen:
        key = merged[key]["into"]
        seen.add(key)
    return key


def _labels(keys: Keys, doc: dict[str, Any]) -> tuple[dict[str, str], dict[str, tuple[str, str]]]:
    """Each home theme's (label, reason) as people edited it, and where each key now goes."""
    names, merged = doc.get("names") or {}, doc.get("merged") or {}
    own: dict[str, tuple[str, str]] = {}
    for key, label, reason in keys.values():
        own.setdefault(key, (label, reason))
    homes = {key: resolve(key, merged) for key in own}
    ins: dict[str, list[str]] = {}
    for key, home in homes.items():
        if home != key:
            ins.setdefault(home, []).append(f"{own[key][0]} (by {merged[key]['by']})")
    said: dict[str, tuple[str, str]] = {}
    for home in set(homes.values()):
        into = next((m.get("into_label") for m in merged.values() if m.get("into") == home), None)
        label, reason = own.get(home) or (into or home, "merged")
        if home in names:
            label, reason = names[home]["label"], f"{reason}; named by {names[home]['by']}"
        if home in ins:
            reason = f"{reason}; merged in: {', '.join(sorted(ins[home]))}"
        said[home] = (label, reason)
    return homes, said


def apply(keys: Keys, doc: dict[str, Any]) -> Keys:
    """The {ref: (key, label, reason)} map as people edited it: a merged theme's signals in their target, a renamed
    theme's new label, a noise theme's signals left out."""
    noise = doc.get("noise_themes") or {}
    if not (doc.get("names") or doc.get("merged") or noise):
        return keys
    homes, said = _labels(keys, doc)
    return {ref: (homes[key], *said[homes[key]]) for ref, (key, _, _) in keys.items()
            if homes[key] not in noise and key not in noise}


def unnoised(project: Any, recs: list[dict[str, Any]], keys_of: Callable[[list[dict[str, Any]]], Keys]
             ) -> list[dict[str, Any]]:
    """The records without the signals of a theme marked noise (those listed in its mark, and any that join it)."""
    from kernel import signal_themes as st

    doc = st.store(project)
    noise = doc.get("noise_themes") or {}
    if not noise:
        return recs
    listed = {ref for n in noise.values() for ref in n.get("refs") or []}
    keys, merged = keys_of(recs), doc.get("merged") or {}
    return [r for r in recs if r["ref"] not in listed and r["ref"] in keys
            and resolve(keys[r["ref"]][0], merged) not in noise and keys[r["ref"]][0] not in noise]


def _theme(factory: Any, project: Any, key: str) -> dict[str, Any]:
    from kernel import signal_themes as st

    t = next((x for x in st.themes(project, factory.clock.stamp()) if x["key"] == key), None)
    if t is None:
        raise ss.SignalRefused(f"no theme {key!r} on {project.pid} now: it may be merged, marked noise or gone")
    return t


def _free(t: dict[str, Any]) -> None:
    """A theme whose own change is open is decided first: its signals are named in that change."""
    if t["change"] and t["change"]["state"] == "open":
        raise ss.SignalRefused(f"{t['change']['card']} covers {t['label']}: decide it first")


def _log(project: Any, kind: str, payload: dict[str, Any], person: str, persona: str) -> None:
    project.log(kind, payload | {"person": person.strip(), "persona": persona})


def rename(factory: Any, project: Any, key: str, label: str, *, person: str, persona: str) -> dict[str, Any]:
    """Give a theme a person's name for it; signed."""
    from kernel import signal_themes as st

    ss._signer(person, persona)
    name = " ".join(str(label or "").split())
    if not LABEL[0] <= len(name) <= LABEL[1]:
        raise ss.SignalRefused(f"a theme's name is {LABEL[0]} to {LABEL[1]} characters")
    t = _theme(factory, project, key)
    mark = {"label": name, "was": t["label"], "by": person.strip(), "persona": persona, "at": factory.clock.stamp()}
    with updating_json(project.path(st.FILE), dict(DEFAULT)) as doc:
        doc.setdefault("names", {})[key] = mark
    _log(project, "signal_theme_renamed", {"theme": key, "label": name, "was": t["label"]}, person, persona)
    return {"theme": key, "label": name, "was": t["label"]}


def merge(factory: Any, project: Any, key: str, into: str, *, person: str, persona: str) -> dict[str, Any]:
    """Merge a theme into another: its signals count in the target from now on; signed."""
    from kernel import signal_themes as st

    ss._signer(person, persona)
    if key == into:
        raise ss.SignalRefused("a theme cannot be merged into itself")
    t, target = _theme(factory, project, key), _theme(factory, project, into)
    _free(t)
    merged = dict(st.store(project).get("merged") or {})
    if resolve(into, merged | {key: {"into": into}}) == key or resolve(into, merged) == key:
        raise ss.SignalRefused(f"{target['label']} is merged into {t['label']} already: that would be a cycle")
    mark = {"into": into, "into_label": target["label"], "label": t["label"], "by": person.strip(),
            "persona": persona, "at": factory.clock.stamp(), "refs": list(t["refs"])}
    with updating_json(project.path(st.FILE), dict(DEFAULT)) as doc:
        doc.setdefault("merged", {})[key] = mark
    _log(project, "signal_theme_merged", {"theme": key, "into": into, "signals": len(t["refs"])}, person, persona)
    joined = _join(factory, project, person, persona)
    return {"theme": key, "into": into, "label": target["label"], "signals": t["total"] + target["total"],
            "joined": joined}


def _join(factory: Any, project: Any, person: str, persona: str) -> list[dict[str, Any]]:
    """The merged signals join the target's open change at once, as new ones do on a read (kernel/signal_theme_all)."""
    from kernel import signal_theme_all

    return signal_theme_all.join_open(factory, project, person=person, persona=persona, via="merged")


def mark_noise(factory: Any, project: Any, key: str, *, person: str, persona: str, reason: str) -> dict[str, Any]:
    """A whole theme is noise: it and its signals leave every count, listed in the mark; signed."""
    from kernel import signal_themes as st

    ss._signer(person, persona)
    why = str(reason or "").strip()[:300]
    if not why:
        raise ss.SignalRefused("say why the theme is noise: the mark is kept with your name")
    t = _theme(factory, project, key)
    _free(t)
    mark = {"label": t["label"], "by": person.strip(), "persona": persona, "why": why, "at": factory.clock.stamp(),
            "refs": list(t["refs"])}
    with updating_json(project.path(st.FILE), dict(DEFAULT)) as doc:
        doc.setdefault("noise_themes", {})[key] = mark
    _log(project, "signal_theme_noise", {"theme": key, "why": why, "signals": len(t["refs"])}, person, persona)
    return {"theme": key, "label": t["label"], "verdict": "noise", "signals": len(t["refs"]), "why": why}


def unmark(factory: Any, project: Any, key: str, *, person: str, persona: str) -> dict[str, Any]:
    """A theme marked noise counts again; the mark stays in the ledger; signed."""
    from kernel import signal_themes as st

    ss._signer(person, persona)
    old = (st.store(project).get("noise_themes") or {}).get(key)
    if old is None:
        raise ss.SignalRefused(f"no theme {key!r} is marked noise on {project.pid}")
    with updating_json(project.path(st.FILE), dict(DEFAULT)) as doc:
        doc.setdefault("noise_themes", {}).pop(key, None)
    _log(project, "signal_theme_noise_undone", {"theme": key, "was": old}, person, persona)
    return {"theme": key, "label": old.get("label"), "verdict": "counts again"}


def noise_marks(project: Any) -> list[dict[str, Any]]:
    """The themes a person marked noise, newest first: each with who, why and how many signals left the counts, so
    the Square says them and Count it again (``unmark``) undoes one."""
    from kernel import signal_themes as st

    marks = st.store(project).get("noise_themes") or {}
    rows = [{"theme": key, "label": m.get("label") or key, "by": m.get("by"), "why": m.get("why"), "at": m.get("at"),
             "signals": len(m.get("refs") or [])} for key, m in marks.items()]
    return sorted(rows, key=lambda r: str(r["at"] or ""), reverse=True)


def stale(project: Any, recs: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """The edits whose theme is no longer found among the signals (kept, said "no longer found")."""
    from kernel import signal_themes as st

    doc = st.store(project)
    rows = st.records(project) if recs is None else recs
    there = {k for k, _, _ in st._keys(rows).values()}
    out = []
    for kind, what in (("names", "renamed"), ("merged", "merged"), ("noise_themes", "marked noise")):
        for key, m in (doc.get(kind) or {}).items():
            if key not in there and not (kind == "noise_themes" and m.get("refs")):
                out.append({"theme": key, "edit": what, "label": m.get("label") or m.get("was") or key,
                            "by": m.get("by"), "said": f"{what} by {m.get('by')}: no longer found"})
    return out


__all__ = ["apply", "mark_noise", "merge", "noise_marks", "rename", "resolve", "stale", "unmark", "unnoised"]
