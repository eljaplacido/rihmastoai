"""Agent reviews and audits on the command line (FR-ARV1, FR-ARV2), and the brief's test command (FR-BTC1).

    rihmasto agent-review list [--project PID]
    rihmasto agent-review start <pid> --to AGENT --text T [--machine M] [--requirement FR-2 ...] [--days N]
                                --person P --persona X
    rihmasto agent-review from-change <pid> C-0012 --to AGENT [--machine M] --person P --persona X
    rihmasto agent-review brief <pid> RW-0001 [--to AGENT]          the brief, read only
    rihmasto agent-review copy <pid> RW-0001 --to AGENT --person P --persona X
                                the brief, recorded as a hand-off by copy (its ask reads delivered)
    rihmasto agent-review report <pid> RW-0001 (--file PATH | --text T | --from-ask) [--agent NAME]
                                --person P --persona X
    rihmasto agent-review show <pid> RW-0001 [--json]               ranked findings, each evidence's verdict
    rihmasto agent-review accept <pid> RW-0001 F1 F3 [--as F1=defect:FR-2] [--report SHA] --person P --persona X
    rihmasto agent-review dismiss <pid> RW-0001 F2 --reason R [--report SHA] --person P --persona X
    rihmasto agent-review withdraw <pid> RW-0001 [--why W] --person P --persona X
    rihmasto agent-review tests <pid>                               the test command the brief gives, and from where

A refusal is one line and exit 2, starting ``rihmasto agent-review <verb>: ``.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel import agent_review as ar
from kernel import agent_review_accept as accept
from kernel import asks_cli

Args = argparse.Namespace


_signed = asks_cli._signed      # --person and --persona, as `rihmasto asks`


def _review(p: argparse.ArgumentParser) -> argparse.ArgumentParser:
    p.add_argument("pid")
    p.add_argument("rid", help="the review's id, such as RW-0001")
    return p


def add_parsers(sub: Any) -> None:
    a = sub.add_parser("agent-review", help="reviews and audits an agent does, their findings (FR-ARV1, FR-ARV2)"
                       ).add_subparsers(dest="sub", required=True)
    a.add_parser("list", help="the reviews of a project, or what waits across projects").add_argument(
        "--project", default=None)
    start = a.add_parser("start", help="hand a review or audit to an agent")
    start.add_argument("pid")
    start.add_argument("--to", required=True)
    start.add_argument("--text", required=True)
    start.add_argument("--machine", default=None)
    start.add_argument("--requirement", action="append", default=None)
    start.add_argument("--days", type=int, default=None)
    _signed(start)
    refile = a.add_parser("from-change", help="file a change card that is really a review as one")
    refile.add_argument("pid")
    refile.add_argument("card")
    refile.add_argument("--to", default="generic")
    refile.add_argument("--machine", default=None)
    _signed(refile)
    _review(a.add_parser("brief", help="the review's hand-off brief (read only)")).add_argument(
        "--to", default="generic")
    copy = _review(a.add_parser("copy", help="the brief to paste to the agent, recorded as a hand-off by copy"))
    copy.add_argument("--to", default="generic")
    copy.add_argument("--plain", action="store_true", help="print only the brief")
    _signed(copy)
    report = _review(a.add_parser("report", help="file the findings report that came back"))
    report.add_argument("--file", default=None, help="a report in a file of your own, UTF-8")
    report.add_argument("--text", default=None)
    report.add_argument("--from-ask", action="store_true", help="the answer on the review's ask")
    report.add_argument("--agent", default=None)
    _signed(report)
    _review(a.add_parser("show", help="ranked findings and each evidence's verdict")).add_argument(
        "--json", action="store_true")
    acc = _review(a.add_parser("accept", help="accept findings as change cards"))
    acc.add_argument("findings", nargs="+")
    acc.add_argument("--as", dest="as_", action="append", default=None, help="F1=defect:FR-2, F3=change_request")
    acc.add_argument("--report", default=None)
    _signed(acc)
    dis = _review(a.add_parser("dismiss", help="dismiss findings with a reason"))
    dis.add_argument("findings", nargs="+")
    dis.add_argument("--reason", required=True)
    dis.add_argument("--report", default=None)
    _signed(dis)
    wd = _review(a.add_parser("withdraw", help="withdraw a review and its ask"))
    wd.add_argument("--why", default="")
    _signed(wd)
    a.add_parser("tests", help="the test command the hand-off brief gives (FR-BTC1)").add_argument("pid")


def _list(f: Any, a: Args) -> dict[str, Any]:
    if a.project:
        return {"project": a.project, "reviews": ar.listed(f.project(a.project))}
    return {"waiting": ar.waiting(f)}


def _brief(f: Any, a: Args) -> dict[str, Any]:
    from kernel import agent_bridge as bridge
    from kernel import agent_review_brief as brief

    p = f.project(a.pid)
    row = ar.get(p, a.rid)
    b = bridge.brief(p, change=row["id"])
    return {"review": row["id"], "markdown": bridge.render(b) + "\n" + "\n".join(brief.answer_lines(row, None))}


def _report_text(a: Args) -> str | None:
    if a.file:
        path = Path(a.file)
        if not path.is_file() or path.stat().st_size > ar.MAX_REPORT * 4:
            raise ar.AgentReviewRefused(f"{a.file} is not a report file of at most {ar.MAX_REPORT} characters")
        text = path.read_text(encoding="utf-8", errors="replace")
        if len(text) > ar.MAX_REPORT:
            raise ar.AgentReviewRefused(f"a findings report is at most {ar.MAX_REPORT} characters")
        return text
    return a.text


def _report(f: Any, a: Args) -> dict[str, Any]:
    if sum(bool(x) for x in (a.file, a.text, a.from_ask)) != 1:
        raise ar.AgentReviewRefused("give the report one way: --file, --text or --from-ask")
    return ar.file_report(f.project(a.pid), a.rid, _report_text(a), via="cli", person=a.person, persona=a.persona,
                          agent=a.agent, from_ask=a.from_ask)


def _as(pairs: list[str] | None) -> tuple[dict[str, str], dict[str, str]]:
    classes: dict[str, str] = {}
    reqs: dict[str, str] = {}
    for pair in pairs or []:
        fid, _, what = pair.partition("=")
        cls, _, req = what.partition(":")
        if not fid or not cls:
            raise ar.AgentReviewRefused(f"--as is F1=defect or F1=defect:FR-2, not {pair!r}")
        classes[fid.strip().upper()] = cls.strip()
        if req.strip():
            reqs[fid.strip().upper()] = req.strip().upper()
    return classes, reqs


def _accept(f: Any, a: Args) -> dict[str, Any]:
    classes, reqs = _as(a.as_)
    return accept.accept(f.project(a.pid), a.rid, a.findings, person=a.person, persona=a.persona, classes=classes,
                         requirements=reqs, sha=a.report)


def _show(f: Any, a: Args) -> dict[str, Any]:
    row = ar.get(f.project(a.pid), a.rid)
    if a.json:
        return row
    rep = row.get("report")
    lines = [f"{row['id']} ({row['state']}) to {row['to']}: {row['title']}"]
    if not rep:
        return {"said": "\n".join([*lines, f"No findings report yet: it waits for {row['waits_for']}."])}
    lines.append(f"{rep['headline']}; report {rep['sha256'][:12]} ({rep['via']}), checked at "
                 f"{(rep.get('checked_at') or 'no commit')[:12]}")
    for fd in rep["findings"]:
        d = fd.get("decision") or {}
        lines.append(f"- {fd['id']} [{fd['severity']}] {fd['title']} -> {fd['proposed']['class']}"
                     + (f" ({d.get('verdict')}: {d.get('card') or d.get('reason')})" if d else ""))
        lines += [f"    {e['text']}: {e['verdict']} ({e['why']})" for e in fd["evidence"]]
    return {"said": "\n".join(lines)}


def _tests(f: Any, a: Args) -> dict[str, Any]:
    from kernel import brief_tests

    return brief_tests.said(f.project(a.pid))


COMMANDS: dict[str, Callable[[Any, Args], dict[str, Any]]] = {
    "agent-review list": _list,
    "agent-review start": lambda f, a: ar.start(f.project(a.pid), text=a.text, to=a.to, machine=a.machine,
                                                requirements=a.requirement or (), days=a.days, person=a.person,
                                                persona=a.persona),
    "agent-review from-change": lambda f, a: ar.from_change(f.project(a.pid), a.card, to=a.to, machine=a.machine,
                                                            person=a.person, persona=a.persona),
    "agent-review brief": _brief,
    "agent-review copy": lambda f, a: ar.copy_brief(f.project(a.pid), a.rid, to=a.to, person=a.person,
                                                    persona=a.persona),
    "agent-review report": _report,
    "agent-review show": _show,
    "agent-review accept": _accept,
    "agent-review dismiss": lambda f, a: accept.dismiss(f.project(a.pid), a.rid, a.findings, reason=a.reason,
                                                        person=a.person, persona=a.persona, sha=a.report),
    "agent-review withdraw": lambda f, a: ar.withdraw(f.project(a.pid), a.rid, person=a.person, persona=a.persona,
                                                      why=a.why),
    "agent-review tests": _tests,
}
PLAIN = {"agent-review brief": "markdown", "agent-review copy": "markdown", "agent-review show": "said"}


def handlers(show: Callable[[Any], Any], say: Any = None) -> dict[str, Callable[[Any, Args], int]]:
    """The commands, each printing its answer; a refusal is one line and exit 2, as `rihmasto asks`."""
    def run(name: str) -> Callable[[Any, Args], int]:
        def go(f: Any, a: Args) -> int:
            try:
                out = COMMANDS[name](f, a)
            except (ValueError, KeyError) as exc:
                said = exc.args[0] if isinstance(exc, KeyError) and exc.args else exc
                sys.stderr.write(f"rihmasto {name}: {said}\n")
                return 2
            key = PLAIN.get(name)
            if key and (name != "agent-review copy" or a.plain) and isinstance(out.get(key), str):
                sys.stdout.write(out[key] + "\n")
            else:
                show(out)
            return 0
        return go
    return {name: run(name) for name in COMMANDS}


__all__ = ["COMMANDS", "add_parsers", "handlers"]
