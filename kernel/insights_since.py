"""What changed since last time (FR-INS2-AC-7): the latest assessment against the one before, as a lens question.

Each assessment record keeps ``since`` and kernel/assess.py ``compare`` takes any two versions, but only the
Assessment's summary line and its command line read them. Here a person asks Insights "what changed since last
time?" and gets, from the latest record against the one before:

- the findings **new**, **resolved**, **still open** and **no longer measured**, the ones whose **severity changed**
  and the checks whose **verdict moved**, each with its title (compare's) and its severity (the latest record's,
  else the older one's), each linking to the project's Assessment;
- with one assessment, or none, ``not_measured`` with why ("one assessment only", "never assessed") and the action
  "Run the assessment": never a 0.

``q_since`` is the lens question (kernel/insights_lens.py's answer shape): one project's changes, or across projects
one row per project that changed, the one with the most new findings first. Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel import insights_chat
from kernel.work_structures import plural

SEVERITY = ("critical", "high", "medium", "low", "info")
KINDS = ("new", "resolved", "still", "unmeasured")
KIND_WORDS = {"new": "new", "resolved": "resolved", "still": "still open", "unmeasured": "no longer measured",
              "severity_changed": "severity changed", "verdict_changed": "verdict moved"}
ASK = "What changed since last time?"
SHOWN = 3
# The lens card's own words reach this card in Ask Rihma (kernel/insights_chat.py CARDS).
insights_chat.CARDS.setdefault("what changed since last time", "since")


def _rank(item: dict[str, Any]) -> int:
    return SEVERITY.index(item["severity"]) if item.get("severity") in SEVERITY else len(SEVERITY)


def not_measured(pid: str, why: str, one: bool) -> dict[str, Any]:
    return {"project": pid, "state": "not_measured", "why": why, "counts": None, "line": f"Not measured: {why}.",
            "href": f"#/p/{pid}/assessment",
            "action": {"kind": "op", "op": "run_assessment", "href": f"#/p/{pid}/assessment",
                       "label": "Run the assessment again" if one else "Run the assessment"}}


def _items(pid: str, keys: list[str], titles: dict[str, str], new: dict[str, dict[str, Any]],
           old: dict[str, dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    out = []
    for k in keys:
        c = new.get(k) or old.get(k) or {}
        out.append({"key": k, "kind": kind, "title": titles.get(k) or c.get("title") or k,
                    "severity": c.get("severity"), "perspective": c.get("perspective"),
                    "href": f"#/p/{pid}/assessment"})
    return sorted(out, key=_rank)


def since(project: Any) -> dict[str, Any]:
    """The latest assessment against the one before: each change with its title and severity."""
    from kernel import assess

    pid = project.pid
    n = len(assess.history(project))
    if n < 2:
        return not_measured(pid, "one assessment only: there is nothing to compare it with yet" if n else
                             "never assessed: no assessment has read its code yet", one=bool(n))
    try:
        c = assess.compare(project)
        older, latest = assess.load(project, c["from"]["id"]), assess.load(project, c["to"]["id"])
    except (LookupError, KeyError, OSError, ValueError, TypeError) as exc:
        return not_measured(pid, f"the last two assessments could not be read ({type(exc).__name__})", one=True)
    new = {x["key"]: x for x in latest.get("checks") or []}
    old = {x["key"]: x for x in older.get("checks") or []}
    out: dict[str, Any] = {k: _items(pid, c[k], c["titles"], new, old, k) for k in KINDS}
    out["severity_changed"] = [i | {"from": (old.get(i["key"]) or {}).get("severity")}
                               for i in _items(pid, c["severity_changed"], c["titles"], new, old, "severity_changed")]
    out["verdict_changed"] = [{"key": v["key"], "kind": "verdict_changed", "title": c["titles"].get(v["key"]) or
                               v["key"], "from": v["from"], "to": v["to"], "severity": None, "perspective": None,
                               "href": f"#/p/{pid}/assessment"} for v in c["verdict_changed"]]
    counts = {k: len(out[k]) for k in (*KINDS, "severity_changed", "verdict_changed")}
    said = ", ".join(f"{counts[k]} {KIND_WORDS[k]}" for k in KINDS)
    return {"project": pid, "state": "measured", "from": c["from"], "to": c["to"], **out, "counts": counts,
            "line": f"Since {c['from']['id']}: {said}.", "href": f"#/p/{pid}/assessment", "action": None}


# -- the lens question ---------------------------------------------------------------------------------------------

def _lens() -> Any:
    from kernel import insights_lens

    return insights_lens


ROW_STATE = {"new": "look", "resolved": "ok", "still": "look", "unmeasured": "not_measured",
             "severity_changed": "look"}


def _rows(s: dict[str, Any]) -> list[dict[str, Any]]:
    L = _lens()
    out = []
    for kind in ("new", "resolved", "severity_changed", "unmeasured"):
        for i in s[kind]:
            state = "failing" if kind == "new" and i["severity"] in ("critical", "high") else ROW_STATE[kind]
            moved = f" (was {i['from']})" if kind == "severity_changed" else ""
            out.append(L._row(i["title"], KIND_WORDS[kind], state=state, href=i["href"], project=s["project"],
                              why=f"{i['severity'] or 'unrated'}{moved} · {i['perspective'] or 'assessment'}",
                              key=i["key"]))
    return out


def _one(ctx: Any) -> dict[str, Any]:
    L = _lens()
    s = since(ctx.project)
    if s["state"] != "measured":
        return L._q("since", ASK, s["line"] + " The next assessment is compared with this one.",
                    state="not_measured", action=L._link(s["href"], s["action"]["label"]))
    n = s["counts"]
    first = s["new"][0]["title"] if s["new"] else None
    answer = s["line"] + (f" First new: {first}." if first else "")
    state = "look" if n["new"] else "ok"
    action = L._link(s["href"], "Open the first new finding" if first else "Open the assessment")
    return L._q("since", ASK, answer, state=state, rows=_rows(s), figure={"value": n["new"], "unit": "new"},
                impact="a new finding is what the changes since the last assessment brought in" if n["new"] else "",
                action=action)


def _across(ctx: Any) -> dict[str, Any]:
    L = _lens()
    rows, measured = [], 0
    for p in ctx.projects:
        s = since(p)
        if s["state"] != "measured":
            continue
        measured += 1
        n = s["counts"]
        if not any(n[k] for k in ("new", "resolved", "unmeasured", "severity_changed", "verdict_changed")):
            continue
        why = f"first new: {s['new'][0]['title']}" if s["new"] else s["line"]
        rows.append(L._row(ctx.title(p.pid), f"{n['new']} new, {n['resolved']} resolved", state="look" if n["new"]
                           else "ok", why=why, href=s["href"], project=p.pid, n=n["new"]))
    rows.sort(key=lambda r: -r["n"])
    if not measured:
        first = ctx.projects[0].pid if ctx.projects else None
        return L._q("since", ASK, "Not measured: no project has two assessments to compare yet.",
                    state="not_measured", action=L._link(f"#/p/{first}/assessment" if first else "#/projects",
                                                         "Run the assessment"))
    if not rows:
        return L._q("since", ASK, f"Nothing changed between the last two assessments of "
                    f"{plural(measured, 'project')}.", state="ok")
    new = sum(r["n"] for r in rows)
    return L._q("since", ASK, f"{plural(len(rows), 'project')} changed since their last assessment, {new} new "
                f"finding(s) in all. First: {rows[0]['label']} ({rows[0]['value']}).",
                state="look" if new else "ok", rows=rows, figure={"value": new, "unit": "new"},
                action=L._link(rows[0]["href"], f"Open {rows[0]['label']}'s assessment"))


def q_since(ctx: Any) -> dict[str, Any]:
    """The lens question: what changed since the last assessment, here or across projects."""
    return _one(ctx) if ctx.project is not None else _across(ctx)


__all__ = ["ASK", "not_measured", "q_since", "since"]
