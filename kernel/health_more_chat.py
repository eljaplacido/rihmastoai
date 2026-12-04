"""Ask Rihma about what a Health check read (FR-SCV1), by rule and without a model.

"Which files did the secret scan skip?", "why is the secret scan not measured?", "how much did the scan read?":
the answer is Health's Explain of the secret scan (kernel/health_fixes.py ``explain``), its ``coverage``: how many
files of how many were read, the rule (95% read gives a verdict, naming the files skipped; less is not measured,
never failed), and every file skipped, grouped by folder, worst first, each with why. The next step: the folder that
holds the most skipped files left out of the scan when that operation exists, else Run again (``run_check``), which
the person confirms, signed; and Take me there opens Explain on "What the scan read".
"""

from __future__ import annotations

import re
from typing import Any

ASKS = re.compile(
    r"\b(?:which|what)\s+files?\s+(?:did|does)\s+(?:the\s+)?(?:secret\s+)?scan\s+(?:skip|leave\s+out|miss|not\s+read)"
    r"|\bwhy\s+is\s+(?:the\s+)?secret\s+scan\s+not\s+measured\b"
    r"|\bhow\s+(?:much|many\s+files)\s+(?:did|does)\s+(?:the\s+)?(?:secret\s+)?scan\s+read\b"
    r"|\b(?:secret\s+)?scan(?:'s)?\s+coverage\b|\bwhat\s+(?:did\s+)?the\s+(?:secret\s+)?scan\s+read\b"
    r"|\bskipped\s+files\b[^?.!]{0,30}\bscan\b|\bscan\b[^?.!]{0,30}\bskipped\b", re.IGNORECASE)
CONTROL = "health_scan_coverage"
SHOWN = 12


def asks(question: str) -> bool:
    """Whether the words ask what a check's scan read or skipped."""
    return bool(question) and bool(ASKS.search(question))


def _out(project: Any, text: str, propose: list | None = None) -> dict[str, Any]:
    route = f"#/p/{project.pid}/checks?explain=secrets" if project is not None else "#/health"
    return {"answer": text, "navigate": {"route": route, "control": CONTROL}, "propose": list(propose or []),
            "dropped": [], "sources": [], "by": "rule", "matches": ["health"]}


def _act(factory: Any, project: Any, persona: str, op: str, args: dict[str, Any], summary: str) -> list:
    from kernel import assistant_ops

    if op not in assistant_ops.OPS:
        return []
    found = assistant_ops.proposal(factory, op, {**args, "project": project.pid}, persona=persona, project=project,
                                   summary=summary)
    return [found | {"why": summary}] if found else []


def _lines(cov: dict[str, Any]) -> list[str]:
    from kernel.checks import scan_coverage

    lines = [scan_coverage.says(cov) + "."]
    folders = cov.get("folders") or []
    if folders:
        lines.append("Skipped, by folder (the most first):")
        by: dict[str, list[dict[str, Any]]] = {}
        for g in cov.get("skipped") or []:
            by.setdefault(g["folder"], []).append(g)
        for f in folders[:6]:
            names = ", ".join(f"{g['file']} ({g['why']})" for g in by.get(f["folder"], [])[:4])
            more = f["count"] - min(4, len(by.get(f["folder"], [])))
            lines.append(f"- {f['folder']}: {f['count']} file(s): {names}" + (f" and {more} more" if more > 0 else ""))
    return lines


def _next(factory: Any, project: Any, persona: str, cov: dict[str, Any]) -> list:
    folders = cov.get("folders") or []
    out = []
    if folders and not folders[0]["folder"].startswith("("):
        out += _act(factory, project, persona, "exclude_check_folder", {"check": "secrets",
                                                                       "folder": folders[0]["folder"]},
                    f"Leave {folders[0]['folder']} out of the secret scan")
    return out + _act(factory, project, persona, "run_check", {"check": "secrets"}, "Run the secret scan again")


# a run first: "re-run CI on every project" is a batch, not where CI is read from
AREAS = ("kernel.secret_chat", "kernel.checks_batch_chat", "kernel.ci_repo_chat", "kernel.health_acts_chat")


def more(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Health's acts (FR-HLT2): exclusions and rotations, the CI repository, checks run again as one job, the
    timeline, imported results, a folder left out and a file opened in the IDE; the first that answers."""
    for name in AREAS:
        got = __import__(name, fromlist=["answer"]).answer(factory, question, project, persona)
        if got is not None:
            return got
    return None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """What the secret scan read and skipped, by rule; else Health's acts; None when the words ask something else."""
    if not asks(question):
        return more(factory, question, project, persona)
    if project is None or project.pid.startswith("_"):
        return _out(None, "What a scan read is a project's: open the project and ask there, or open Health and its "
                          "secret scan's Explain.")
    from kernel import health_fixes

    title = project.meta.get("title") or project.pid
    try:
        d = health_fixes.explain(project, "secrets")
    except (KeyError, OSError, ValueError):
        return _out(project, f"{title}: the secret scan is neither enabled nor suggested here, so what it would read "
                             "is not measured.")
    cov = d.get("coverage") or {}
    if not isinstance(cov.get("skipped"), list):
        said = "not run yet" if not d.get("verdict") else "read every file it found, or ran before it kept the list"
        return _out(project, f"{title}: the secret scan {said}: no skipped file is recorded. "
                             "Run it again to see what it reads.",
                    _act(factory, project, persona, "run_check", {"check": "secrets"}, "Run the secret scan again"))
    verdict = d.get("verdict") or "not run"
    why = "" if cov.get("verdict_given") else ": too few files were read for a verdict, so it is never failed for them"
    return _out(project, "\n".join([f"{title}: the secret scan is {verdict}{why}.", *_lines(cov)]),
                _next(factory, project, persona, cov))


__all__ = ["answer", "asks"]
