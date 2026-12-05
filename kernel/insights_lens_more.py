"""The tester's and the AI architect's questions of Insights per persona (FR-INS2; kernel/insights_lens.py).

- **Tester**: what to play-test (a game) or try now (kernel/insights_playtest.py: the parts changed since they were
  last played, with their open issues), what is still open from earlier tests, players and the contract's Try it
  checklist (and what people reported, when the Delivery square's area is there), and which build is under test;
- **AI architect**: where the tokens go and how much runs locally (kernel/insights_facts.py ``usage``), and whether
  every coding agent hears a nudge (the agent swarm's own scorecard cells).

Each returns the lens answer shape of kernel/insights_lens.py. Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel.scorecard import RANK
from kernel.work_structures import plural

STATE_OF = {"test": "look", "never": "gap", "ok": "ok"}


def _lens() -> Any:
    from kernel import insights_lens

    return insights_lens


def _play_rows(v: dict[str, Any]) -> list[dict[str, Any]]:
    L = _lens()
    out = []
    for r in v["rows"]:
        last = (r.get("last") or {}).get("verdict")
        value = (f"changed {r['changed']}x" if r["state"] == "test" and r["changed"] else
                 str(last or "").replace("_", " ") + " in play" if r["state"] == "test" else
                 "never played" if r["state"] == "never" else "played since")
        extra = f"; {plural(r['laws'], 'behaviour')}, {r['with_test']} naming a test" if r.get("laws") else ""
        out.append(L._row(r["label"], value, state=STATE_OF.get(r["state"], "ok"), why=r["why"] + extra,
                          href=f"#/p/{v['project']}/insights?lens=end_user", project=v["project"], part=r["key"],
                          issues=r.get("issues") or [], sample=r.get("sample") or []))
    return out


def q_play(ctx: Any) -> dict[str, Any]:
    from kernel.insights_playtest import view

    L = _lens()
    if ctx.project is not None:
        v = view(ctx.project)
        ask = "What should I play-test today?" if v["game"] else "What should I try today?"
        return L._q("play", ask, v["said"], state="look" if v["to_test"] else "gap" if v["rows"] else "not_measured",
                    rows=_play_rows(v), figure={"value": v["to_test"], "unit": "to test"},
                    impact=f"{plural(v['open'], 'issue')} still open; what changed since it was played is untested"
                    if v["rows"] else "", action={"kind": "playtest", "project": ctx.pid, "game": v["game"],
                                                   "label": "Record a play-test" if v["game"] else "Record a try"})
    rows = []
    for p in ctx.projects:
        v = view(p)
        if v["rows"]:
            rows.append(L._row(ctx.title(p.pid), f"{v['to_test']} to test", state="look" if v["to_test"] else "ok",
                               why=v["said"], href=f"#/p/{p.pid}/insights?lens=end_user", project=p.pid,
                               game=v["game"], n=v["to_test"] + (1000 if v["game"] else 0)))
    rows.sort(key=lambda r: -r["n"])
    said = (f"Start with {rows[0]['label']}: {rows[0]['why']}" if rows else
            "Nothing changed in any project in the last two weeks.")
    return L._q("play", "What should I play-test or try today?", said, state=rows[0]["state"] if rows else "ok",
                rows=rows, figure={"value": len(rows), "unit": "projects"},
                action=L._link(rows[0]["href"], f"Open {rows[0]['label']}'s play-test map") if rows else None)


def _open_across(ctx: Any, ask: str) -> dict[str, Any]:
    from kernel.insights_playtest import view

    L = _lens()
    rows = []
    for p in ctx.projects:
        v = view(p)
        if v["open"] or v["try"]:
            rows.append(L._row(ctx.title(p.pid), f"{v['open']} open, {len(v['try'])} to prove",
                               state="look" if v["open"] else "gap",
                               why=f"{plural(len(v['try']), 'acceptance check')} not proven yet",
                               href=f"#/p/{p.pid}/insights?lens=end_user", project=p.pid, n=v["open"]))
    rows.sort(key=lambda r: -r["n"])
    with_open = [r for r in rows if r["n"]]
    proving = len(rows) - len(with_open)
    said = (f"{plural(sum(r['n'] for r in with_open), 'issue')} open in {plural(len(with_open), 'project')}"
            + (f"; {plural(proving, 'more project')} with acceptance checks not proven yet" if proving else "")
            + f". First: {rows[0]['label']} ({rows[0]['value']})." if rows
            else "Nothing open that the projects' own records say.")
    return L._q("open_issues", ask, said, state=rows[0]["state"] if rows else "ok", rows=rows,
                figure={"value": sum(r["n"] for r in rows), "unit": "open"},
                action=L._link(rows[0]["href"], f"Open {rows[0]['label']}'s play-test map") if rows else None)


def q_open(ctx: Any) -> dict[str, Any]:
    from kernel.insights_playtest import view

    L = _lens()
    ask = "What is still open from earlier tests and players?"
    if ctx.project is None:
        return _open_across(ctx, ask)
    v = view(ctx.project)
    rows = [L._row(f"{i['id']}", i["title"], state="look", why=f"{i.get('path')}:{i.get('line')}",
                   href=f"#/p/{ctx.pid}/insights?lens=end_user", project=ctx.pid)
            for r in v["rows"] for i in (r.get("issues") or [])[:2]][:4]
    rows += [L._row(i["criterion"], i["evidence"].replace("_", " "), state="gap", why=i["text"],
                    href=f"#/p/{ctx.pid}/try", project=ctx.pid) for i in v["try"][:4]]
    sig = v.get("signals")
    heard = f" What people reported: {sig['line']}." if sig else " No feedback source is collected for it yet."
    said = (f"{plural(v['open'], 'issue')} still open ({v['unmapped']['count']} not tied to a part); "
            f"{plural(len(v['try']), 'acceptance check')} of its contract not proven yet." + heard)
    state = "look" if v["open"] else "gap" if v["try"] else "ok"
    return L._q("open_issues", ask, said, state=state, rows=rows, figure={"value": v["open"], "unit": "open"},
                action=L._link(f"#/p/{ctx.pid}/try", "Open Try it"),
                impact="an issue a player found and no one played again may still be there")


def q_build(ctx: Any) -> dict[str, Any]:
    from kernel.insights_playtest import view

    L = _lens()
    ask = "Which build am I testing, and is it green?"
    rows = []
    for p in ctx.projects:
        b = view(p)["build"]
        state = {"passed": "ok", "failed": "failing"}.get(b["tests"] or "", "not_measured")
        rows.append(L._row(ctx.title(p.pid), b["revision"] or "no revision read", state=state, why=b["said"],
                           href=b["href"], project=p.pid))
    rows.sort(key=lambda r: RANK[r["state"]])
    first = rows[0] if rows else None
    if first is None:
        return L._q("build", ask, "No project to test yet.", state="na")
    rev = f"Revision {first['value']}" if first["value"] != "no revision read" else "No revision read"
    said = (f"{rev}: {first['why']}." if ctx.project is not None else
            f"{sum(1 for r in rows if r['state'] == 'ok')} of {len(rows)} builds are green; first to look at: "
            f"{first['label']} ({first['why']}).")
    return L._q("build", ask, said, state=first["state"], rows=rows, action=L._link(first["href"], "Open its checks"),
                impact="a play-test on a build whose tests fail may find what the tests already know")


def q_tokens(ctx: Any) -> dict[str, Any]:
    from kernel import insights_facts as facts

    L = _lens()
    u = facts.usage(ctx.factory, ctx.pid)
    ask = "Where do the tokens go, and how much runs locally?"
    if not u["measured"]:
        return L._q("tokens", ask, "No model ran through Rihmasto in the last 30 days.", state="na")
    rows = [L._row(r["label"], f"{int(r['value']):,} tokens", href=r.get("href") or "#/agentops")
            for r in u["by_project"]]
    ops = f"#/p/{ctx.pid}/agentops" if ctx.pid else "#/agentops"
    rows += [L._row(f"Model {r['label']}", f"{int(r['value']):,} tokens", href=ops) for r in u["by_model"]]
    local = (u["local"] or {}).get("display") or "not measured"
    runs = plural(int((u["runs"] or {}).get("value") or 0), "model run")
    return L._q("tokens", ask, f"{(u['tokens'] or {}).get('display')} over {runs} "
                f"in 30 days; {local} ran on local models.", rows=rows, figure={"value": (u["tokens"] or {}).get(
                    "display")}, action=L._link("#/agentops", "Open agent operations"),
                impact="tokens on a hosted model cost money; local ones do not")


def q_reach(ctx: Any) -> dict[str, Any]:
    L = _lens()
    grid = ctx.grid
    ask = "Can every coding agent hear a nudge?"
    if not any(c["key"] == "swarm" for c in grid["columns"]):
        return L._q("reach", ask, "The agent swarm is not measured here.", state="not_measured")
    rows = [L._row(r["title"], r["cells"]["swarm"]["label"], state=r["cells"]["swarm"]["state"],
                   why=r["cells"]["swarm"]["why"], href=r["cells"]["swarm"]["evidence_href"], project=r["project"])
            for r in grid["rows"] if not r["own"] and r["cells"]["swarm"]["state"] not in ("na",)]
    bad = [r for r in rows if r["state"] in ("look", "suggested", "failing")]
    rows = bad + [r for r in rows if r not in bad]
    said = (f"{len(bad)} of {plural(len(rows), 'project')} with coding agents that cannot hear a nudge yet. First: "
            f"{bad[0]['label']} ({bad[0]['value']})." if bad else "Every coding agent seen hears a nudge.")
    return L._q("reach", ask, said, state=bad[0]["state"] if bad else "ok", rows=rows,
                impact="a nudge to an agent that cannot hear it waits until someone copies it in" if bad else "",
                action=L._fix_action(L.first_fix(ctx, ("swarm",))), figure={"value": len(bad), "of": len(rows)})


from kernel.insights_since import q_since  # noqa: E402  (what changed since the last assessment, FR-INS2-AC-7)

QUESTIONS_MORE = {"play": q_play, "open_issues": q_open, "build": q_build, "tokens": q_tokens, "reach": q_reach,
                  "since": q_since}

__all__ = ["QUESTIONS_MORE"]
