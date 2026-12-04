"""Ask Rihma, by rule, how a project's coding agents work: its PRs by item code, its PR template, its evals and
the tools its agents are given (FR-STA1-AC-21).

From the latest scan (kernel/agent_workflow.py, kernel/pr_links.py), each with a next step:

- "which PRs are open for S1-22?", "is S1-22 in a PR?": the pull requests whose branch or title carries the code;
  not read (gh missing or not signed in) gives the sign-in step, never "no PR";
- "what does the PR template ask?": its headings and checklist;
- "what evals does it have?": its golden sets, promptfoo configurations and eval suites; none says how to add a
  golden set;
- "which tools are the agents given?": its tools files.

The agents' rules (CLAUDE.md, AGENTS.md) stay kernel/agent_rules_chat.py's.
"""

from __future__ import annotations

import re
from typing import Any

PRS = re.compile(r"\b(?:which|what|any|open)\b[^?.!]{0,20}\b(?:prs?|pull requests?)\b[^?.!]{0,30}\b(?:for|on|of|"
                 r"carry)\b[^?.!]{0,10}\b([A-Z][A-Z0-9]{0,9}-\d{1,5})\b|\bis ([A-Z][A-Z0-9]{0,9}-\d{1,5}) in "
                 r"(?:a |any )?(?:pr|pull request)\b|\b(?:prs?|pull requests?) (?:linked|read)\b", re.I)
TEMPLATE = re.compile(r"\b(?:pr|pull request) template\b", re.I)
EVALS = re.compile(r"\b(?:what|which|any)\b[^?.!]{0,15}\bevals?\b|\bgolden (?:set|tests?)\b|\bpromptfoo\b|"
                   r"\beval (?:sets?|suites?)\b", re.I)
TOOLS = re.compile(r"\b(?:which|what)\b[^?.!]{0,15}\btools?\b[^?.!]{0,25}\b(?:agents?|given|have|get)\b", re.I)
GOLDEN = ("add a golden set: evals/golden.yaml with one case per line of behaviour (input, the expected answer), and "
          "run it in CI or with promptfoo; the next scan reads it")


def _parts(doc: dict[str, Any]) -> list[dict[str, Any]]:
    return list((doc.get("structure") or {}).get("agent") or [])


def _prs_for_code(title: str, route: str, codes: dict[str, list[dict[str, Any]]], code: str,
                  total: int) -> dict[str, Any]:
    from kernel.status_chat import _out

    up = code.upper()
    rows = codes.get(up) or []
    if not rows:
        return _out(f"No pull request read for {title} carries {up} in its branch or title ({total} read). "
                    f"Next: name the branch {code.lower()}-<words> so its PR links itself.", route, "board_prs")
    shown = "; ".join(f"#{r['number']} {r['state']} ({r.get('branch') or ''}) {r['url']}" for r in rows[:5])
    return _out(f"{up} is in {len(rows)} pull request(s): {shown}. Next: open the card on the Board for its PR chip.",
                route, "board_prs")


def _prs(project: Any, doc: dict[str, Any], code: str | None) -> dict[str, Any]:
    from kernel import board_prs, enforcement_pipeline
    from kernel.status_chat import _out, _title

    st = doc.get("structure") or {}
    read = [a["prs_read"] for a in _parts(doc) if a.get("prs_read")]
    route = f"#/p/{project.pid}/board"
    if not any(r.get("measured") for r in read):
        why = read[0].get("why") if read else "no folder of it has a GitHub remote to read pull requests from"
        step = enforcement_pipeline.SIGN_IN if read else "add its GitHub remote (git remote add origin ...)"
        return _out(f"{_title(project)}'s pull requests are not read (not measured, never 'none'): {why}. "
                    f"Next: {step}, then scan again.", route, "board_prs")
    codes = board_prs.by_code(st.get("prs") or [])
    total = sum(r.get("count") or 0 for r in read)
    if code:
        return _prs_for_code(_title(project), route, codes, code, total)
    return _out(f"{_title(project)}: {total} pull request(s) read, carrying {len(codes)} item code(s).", route,
                "board_prs")


def _template(project: Any, doc: dict[str, Any]) -> dict[str, Any]:
    from kernel.status_chat import _out, _title

    tpl = next((a["pr_template"] for a in _parts(doc) if a.get("pr_template")), None)
    route = f"#/p/{project.pid}/overview"
    if not tpl:
        return _out(f"{_title(project)} keeps no pull request template. Next: add .github/pull_request_template.md "
                    "with a checklist (tests run, item code in the branch, docs updated).", route, "ps_agent")
    return _out(f"{_title(project)}'s PR template ({tpl['path']}) asks:\n" + "\n".join(f"- {x}" for x in tpl["lines"])
                if tpl.get("lines") else f"{_title(project)}'s PR template is {tpl['path']} (no headings or checks).",
                route, "ps_agent")


def _evals(project: Any, doc: dict[str, Any]) -> dict[str, Any]:
    from kernel.status_chat import _out, _title

    ev = [e for a in _parts(doc) for e in a.get("evals") or []]
    route = f"#/p/{project.pid}/overview"
    if not ev:
        return _out(f"{_title(project)} has no eval set the scan found. Next: {GOLDEN}.", route, "ps_agent")
    return _out(f"{_title(project)}'s evals: " + "; ".join(
        f"{e['path']} ({e['kind']}" + (f", {e['cases']} cases" if e.get("cases") else "") + ")" for e in ev[:8]),
        route, "ps_agent")


def _tools(project: Any, doc: dict[str, Any]) -> dict[str, Any]:
    from kernel.status_chat import _out, _title

    tl = [t for a in _parts(doc) for t in a.get("tools") or []]
    route = f"#/p/{project.pid}/overview"
    if not tl:
        return _out(f"{_title(project)} keeps no tools file for its agents (tools.yaml, .claude/tools). Its agents "
                    "get their harness's own tools.", route, "ps_agent")
    return _out(f"{_title(project)}'s agents are given: " + "; ".join(
        f"{t['path']}" + (f" ({t['count']} tools)" if t.get("count") else "") for t in tl[:8]), route, "ps_agent")


def answer(factory: Any, project: Any, persona: str, q: str) -> dict[str, Any] | None:
    """The PRs, template, evals or tools answer (ask_state's topic shape), or None."""
    from kernel import project_scan
    from kernel.status_chat import _out, _title, scan_proposal

    prs, tpl, ev, tl = PRS.search(q), TEMPLATE.search(q), EVALS.search(q), TOOLS.search(q)
    if not (prs or tpl or ev or tl) or re.search(r"\bagent(?:s'?)? rules?\b|\bclaude\.md\b", q, re.I):
        return None
    doc = project_scan.latest(project)
    if doc is None:
        return _out(f"{_title(project)} was never scanned, so how its agents work is not read. Scan it first.",
                    f"#/p/{project.pid}/overview", "project_scan", [scan_proposal(factory, project, persona)])
    if prs:
        return _prs(project, doc, next((g for g in prs.groups() if g), None))
    return _template(project, doc) if tpl else _evals(project, doc) if ev else _tools(project, doc)


__all__ = ["EVALS", "PRS", "TEMPLATE", "TOOLS", "answer"]
