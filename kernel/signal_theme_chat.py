"""Ask Rihma edits the Square's themes in the person's words (FR-SGA1), matched to the themes of the named project.

- "rename the theme boats to Sailing on Lakeside Village": ``rename_signal_theme``;
- "merge boats into map on Lakeside Village": ``merge_signal_themes``;
- "fishing is not a theme", "the theme fishing is noise: a test run": ``mark_theme_noise``;
- "fishing is a theme after all", "count the fishing theme again", "the theme fishing is not noise":
  ``unmark_theme_noise``, matched to the themes marked noise (who marked it and why said);
- "make changes from all the themes of Lakeside Village": ``themes_to_changes``, with how many and which, or that
  none is left.

A theme is matched by the words of its name (or its key), in the named or open project; when the words name no
theme the question is not this module's (it falls through), so "merge the pull request into main" is never taken.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.data_chat import _here, _out

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "rename_signal_theme": ("Rename a theme of what people say", "POST", "/api/projects/{pid}/signal-themes/rename",
                            ("theme", "label"), ("theme", "label"), "signal_theme_rename"),
    "merge_signal_themes": ("Merge a theme into another", "POST", "/api/projects/{pid}/signal-themes/merge",
                            ("theme", "into"), ("theme", "into"), "signal_theme_merge"),
    "mark_theme_noise": ("Mark a whole theme as noise", "POST", "/api/projects/{pid}/signal-themes/noise",
                         ("theme", "reason"), ("theme", "reason"), "signal_theme_noise"),
    "unmark_theme_noise": ("Count a theme marked noise again", "POST", "/api/projects/{pid}/signal-themes/noise",
                           ("theme", "undo"), ("theme", "undo"), "signal_theme_unnoise"),
    "themes_to_changes": ("Make changes from every open theme at once", "POST",
                          "/api/projects/{pid}/signal-themes/change-all", (), ("themes",), "signal_themes_all"),
}
RENAME = re.compile(r"\brename (?:the )?(?:signal )?(?:theme )?(?P<a>[^.?!]{2,80}?) (?:theme )?(?:to|as) "
                    r"(?P<b>[^.?!]{2,120})", re.I)
MERGE = re.compile(r"\bmerge (?:the )?(?:theme )?(?P<a>[^.?!]{2,80}?) (?:theme )?(?:into|with) (?:the )?(?:theme )?"
                   r"(?P<b>[^.?!]{2,120})", re.I)
NOISE = re.compile(r"^\W*(?:mark )?(?:the )?(?:theme )?(?P<a>[^.?!:]{2,80}?) (?:theme )?(?:is|as) (?:not a theme|"
                   r"(?:just )?noise)\b(?:\s*[:–—-]\s*(?P<why>.{3,}))?", re.I | re.S)
UNNOISE = (re.compile(r"^\W*(?:the )?(?:theme )?(?P<a>[^.?!:]{2,80}?) (?:theme )?(?:is|was) (?:a (?:real )?theme "
                      r"after all|not noise(?: after all)?|no longer noise)\b", re.I),
           re.compile(r"\b(?:count|make) (?:the )?(?:theme )?(?P<a>[^.?!:]{2,80}?) (?:theme )?(?:again|count again|"
                      r"a theme again)\b", re.I),
           re.compile(r"\bunmark (?:the )?(?:theme )?(?P<a>[^.?!:]{2,80}?)(?: theme)?(?: as noise)?\s*$", re.I))
ALL = re.compile(r"\b(make|turn|file) (?:a |the )?(?:changes?|them) (?:from|for|of|out of) (?:all|every|each) "
                 r"(?:of )?(?:the |my |its |open )*themes?\b|\b(all|every) (?:the )?(?:open )?themes? (?:into|to) "
                 r"changes?\b", re.I)
_WORD = re.compile(r"[a-z0-9]{3,}")
STOP = {"the", "theme", "themes", "into", "with", "and", "about", "signals", "signal", "noise", "not", "shared",
        "words", "area"}


def _ws(text: str) -> set[str]:
    return set(_WORD.findall(str(text).lower())) - STOP


def _strip_project(text: str, here: Any) -> str:
    """The words without " on <the project's title>" at their end."""
    title = str(here.meta.get("title") or here.pid)
    return re.sub(rf"\s+(?:on|in|of|for|at)\s+(?:the )?{re.escape(title)}\s*$", "", text.strip(), flags=re.I).strip()


def _named(themes: list[dict[str, Any]], words: str) -> dict[str, Any] | None:
    """The one theme the words name: its name said whole, else the most of its words (never a tie)."""
    said = " ".join(words.lower().split())
    whole = [t for t in themes if said in (str(t["label"]).lower(), str(t["key"]).lower())]
    if whole:
        return whole[0]
    w = _ws(words)
    score = sorted(((len(w & (_ws(t["label"]) | _ws(t["key"]))), i) for i, t in enumerate(themes)), reverse=True)
    if not score or score[0][0] == 0 or (len(score) > 1 and score[1][0] == score[0][0]):
        return None
    return themes[score[0][1]]


def _themes(factory: Any, here: Any) -> list[dict[str, Any]]:
    from kernel import signal_themes as st

    return st.themes(here, factory.clock.stamp())


def _propose(factory: Any, here: Any, op: str, args: dict[str, Any], persona: str, summary: str, said: str,
             control: str) -> dict[str, Any]:
    from kernel import assistant_ops

    got = assistant_ops.proposal(factory, op, args | {"project": here.pid}, persona=persona, project=here,
                                 summary=summary)
    return _out(said + (" Confirm below; it is signed with your name and kept in the project's ledger." if got
                        else ""), f"#/square?project={here.pid}", control, [got] if got else [], here.pid)


def _rename(factory: Any, here: Any, m: re.Match[str], persona: str) -> dict[str, Any] | None:
    t = _named(_themes(factory, here), m.group("a"))
    label = _strip_project(m.group("b"), here).strip(" \"'")
    if t is None or not label:
        return None
    return _propose(factory, here, "rename_signal_theme", {"theme": t["key"], "label": label[:80]}, persona,
                    f"Rename {t['label']} to {label[:80]}", f"The theme {t['label']} ({t['left']} of {t['total']}, "
                    f"{t['reason']}) is named {label[:80]} from now on; its signals stay as they are.",
                    "signal_theme_rename")


def _merge(factory: Any, here: Any, m: re.Match[str], persona: str) -> dict[str, Any] | None:
    themes = _themes(factory, here)
    a, b = _named(themes, m.group("a")), _named(themes, _strip_project(m.group("b"), here))
    if a is None or b is None:
        return None
    if a["key"] == b["key"]:
        return _out(f"{a['label']} is one theme already.", f"#/square?project={here.pid}", "signal_theme_merge", [],
                    here.pid)
    if a["change"] and a["change"]["state"] == "open":
        return _out(f"{a['change']['card']} covers {a['label']}: decide it first, then merge it.",
                    f"#/square?project={here.pid}", "signal_theme_merge", [], here.pid)
    return _propose(factory, here, "merge_signal_themes", {"theme": a["key"], "into": b["key"]}, persona,
                    f"Merge {a['label']} into {b['label']}", f"{a['label']} ({a['total']} signals) joins "
                    f"{b['label']} ({b['total']}): one theme of {a['total'] + b['total']}"
                    + (f"; its open signals join {b['change']['card']}" if b["change"] and b["change"]["state"]
                       == "open" else "") + ".", "signal_theme_merge")


def _noise(factory: Any, here: Any, m: re.Match[str], persona: str) -> dict[str, Any] | None:
    t = _named(_themes(factory, here), _strip_project(m.group("a"), here))
    if t is None:
        return None
    if t["change"] and t["change"]["state"] == "open":
        return _out(f"{t['change']['card']} covers {t['label']}: decide it first.", f"#/square?project={here.pid}",
                    "signal_theme_noise", [], here.pid)
    why = " ".join((m.group("why") or "not a theme, said in Ask Rihma").split())[:300]
    return _propose(factory, here, "mark_theme_noise", {"theme": t["key"], "reason": why}, persona,
                    f"{t['label']}: noise", f"The theme {t['label']} and its {t['total']} signals leave every count, "
                    f"kept with your name and why ({why}).", "signal_theme_noise")


def _unnoise(factory: Any, here: Any, m: re.Match[str], persona: str) -> dict[str, Any] | None:
    from kernel import signal_theme_edits

    t = _named([n | {"key": n["theme"]} for n in signal_theme_edits.noise_marks(here)],
               _strip_project(m.group("a"), here))
    if t is None:
        return None
    return _propose(factory, here, "unmark_theme_noise", {"theme": t["theme"], "undo": True}, persona,
                    f"{t['label']}: a theme again", f"The theme {t['label']} was marked noise by {t['by']} ({t['why']}); "
                    f"its {t['signals']} signals count again, and the old mark stays in the ledger.",
                    "signal_theme_unnoise")


def _all(factory: Any, here: Any, persona: str) -> dict[str, Any]:
    themes = _themes(factory, here)
    left = [t for t in themes if t["undecided"] and not (t["change"] and t["change"]["state"] == "open")]
    route = f"#/square?project={here.pid}"
    if not left:
        covered = sum(1 for t in themes if t["change"] and t["change"]["state"] == "open")
        return _out(f"No theme of {here.meta.get('title') or here.pid} is left without a change: {covered} covered by "
                    "an open change, the rest fixed or closed.", route, "signal_themes_all", [], here.pid)
    names = "; ".join(f"{t['label']} ({t['left']})" for t in left[:6]) + ("; ..." if len(left) > 6 else "")
    return _propose(factory, here, "themes_to_changes", {}, persona, f"Changes from {len(left)} themes",
                    f"{len(left)} theme{'s' if len(left) != 1 else ''} of {here.meta.get('title') or here.pid} "
                    f"{'have' if len(left) != 1 else 'has'} no open change: {names}. I make one change from each, "
                    "each naming the signals it covers.", "signal_themes_all")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """A theme edited or every theme made a change, proposed; None when the words name no theme here."""
    q = str(question or "").strip()
    if ALL.search(q):
        here = _here(factory, project, q)
        return _all(factory, here, persona) if here is not None else None
    for pat, act in ((*((u, _unnoise) for u in UNNOISE), (RENAME, _rename), (MERGE, _merge), (NOISE, _noise))):
        m = pat.search(q)
        here = _here(factory, project, q) if m else None
        got = act(factory, here, m, persona) if m and here is not None else None
        if got:
            return got
    return None


__all__ = ["OPS", "answer"]
