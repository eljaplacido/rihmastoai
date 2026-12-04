"""Ask Rihma, by rule, what a scanned project is missing and how to add it (FR-STA1-AC-15).

"What is missing in <project>?", "add acceptance criteria", "how do I add owners / a decisions log / a deploy doc?"
answer from the latest scan (kernel/scan_missing.py ``gaps``): the gap with its evidence and the starter to copy
inline (kernel/scan_starters.py), and propose filing it as a change (the ``report_change`` action, signed on
Confirm), after which the change can be handed to a coding agent. Never scanned, it proposes the scan. Nothing is
written into the project's folders.
"""

from __future__ import annotations

import re
from typing import Any

WHAT = re.compile(r"\bwhat(?:'s| is| does it)? (?:is )?(?:it )?missing\b|\bmissing (?:structure|structures|in)\b|"
                  r"\bmitä (?:siltä )?puuttuu\b", re.I)
ADD = re.compile(r"\b(?:add|write|how (?:do|can|should) (?:i|we) add)\b[^?.!]{0,20}\b(?P<what>acceptance criteria|"
                 r"criteria|owners?|code ?owners|decisions? log|decision records?|adrs?|deploy(?:ment)? doc\w*|"
                 r"deploy\.md|task list|work list|backlog)\b", re.I)
KEYS = (("criteria", "criteria"), ("owner", "owners"), ("decision", "decisions"), ("adr", "decisions"),
        ("deploy", "deploy_doc"), ("task", "work"), ("work", "work"), ("backlog", "work"))


def _key(word: str) -> str:
    low = word.lower()
    return next((k for w, k in KEYS if w in low), "work")


def _starter(g: dict[str, Any]) -> str:
    st = (g.get("fix") or {}).get("starter")
    return f"\nStarter to copy into {st['path']}:\n{st['text'][:900]}" if st else ""


def _file_it(factory: Any, project: Any, persona: str, g: dict[str, Any]) -> list[Any]:
    from kernel.ask_do_more import _action

    p, _ = _action(factory, project, persona, "report_change", {"text": g["fix"]["change"]},
                   f"File it as a change: {g['what']}")
    return [p] if p else []


def _answer_add(factory: Any, p: Any, persona: str, doc: dict[str, Any], found: dict[str, Any],
                what: str, route: str) -> dict[str, Any]:
    from kernel.status_chat import _out, _title

    key = _key(what)
    g = next((x for x in found["gaps"] if x["key"] == key or (key == "deploy_doc" and x["key"] == "deploy")), None)
    if g is None:
        unm = "; ".join(f"{u['what']} ({u['why']})" for u in found["unmeasured"])
        return _out(f"{_title(p)} is not missing that: the last scan ({doc.get('id')}) found it. {unm}".rstrip(),
                    route, "scan_missing_starter")
    ev = f" Evidence: {', '.join(g['evidence'][:10])}." if g.get("evidence") else ""
    return _out(f"{_title(p)}: {g['what']}.{ev} How: {g['how']}.{_starter(g)}\nNext: copy the starter (What is "
                "missing, Copy a starter), or file it as a change and hand it to a coding agent.", route,
                "scan_missing_starter", _file_it(factory, p, persona, g))


def _answer_all(factory: Any, p: Any, persona: str, doc: dict[str, Any], found: dict[str, Any],
                route: str) -> dict[str, Any]:
    from kernel.status_chat import _out, _title

    if not found["gaps"]:
        unm = "".join(f" Not measured: {u['what']} ({u['why']})." for u in found["unmeasured"])
        return _out(f"Nothing a project like {_title(p)} should have is missing (scan {doc.get('id')}).{unm}",
                    route, "scan_missing_starter")
    lines = [f"{_title(p)} is missing (scan {doc.get('id')}):"]
    for g in found["gaps"]:
        ev = f" ({', '.join(g['evidence'][:5])})" if g.get("evidence") else ""
        lines.append(f"- {g['what']}{ev}: {g['how']}")
    lines += [f"Not measured: {u['what']} ({u['why']})." for u in found["unmeasured"]]
    lines.append(f"Next: ask \"{found['gaps'][0]['fix']['ask']}\" for its starter, or open What is missing on the "
                 "Project status card: each gap has Copy a starter and File it as a change.")
    return _out("\n".join(lines), route, "scan_missing_starter", _file_it(factory, p, persona, found["gaps"][0]))


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The gaps, or one gap with its starter, or None when the question is not about them."""
    from kernel import project_scan, scan_missing
    from kernel.status_chat import _out, _project, _title, scan_proposal

    q = " ".join(str(question or "").split())
    add = ADD.search(q)
    if not (WHAT.search(q) or add) or (
            re.search(r"\b(?:secret|test|check|spec|graph|contract|context|deploy)s?\b", q, re.I) and not add):
        return None
    p = _project(factory, project, q)
    if p is None:
        return None
    doc = project_scan.latest(p)
    route = f"#/p/{p.pid}/overview"
    if doc is None:
        return _out(f"{_title(p)} was never scanned, so what it is missing is not known yet. Scan it: I read its "
                    "folders where they are and say each gap with a starter.", route, "project_scan",
                    [scan_proposal(factory, p, persona)])
    found = scan_missing.gaps(doc)
    if add:
        return _answer_add(factory, p, persona, doc, found, add.group("what"), route)
    return _answer_all(factory, p, persona, doc, found, route)


__all__ = ["ADD", "WHAT", "answer"]
