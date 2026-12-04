"""The hand-off brief's own test command (FR-BTC1): the project's test command as its records state it.

The brief's "How to run the tests" used to give ``python -m unittest discover`` to any project that was neither attached
nor adopted, and never read the project's CI. This reads the project's one test-runner record (kernel/runner_record.py,
FR-TRN1):

- a person's mapping wins (``CHOSEN``): its command, folder, who mapped it and where it runs; when the project's CI runs
  something else, that is said beside it;
- else the command the project's CI workflow runs (``ci``): one line per folder, each with the workflow's file and
  line, the setup lines the same workflow runs in that folder (``pip install -r requirements.txt``), the adoption
  baseline's verdict when the baseline ran the same command, and the instructions' own command when it differs;
- else ``None``: kernel/agent_bridge.py keeps the chain it had (the conventions' stated command, an attached project's
  gate, an adopted project's baseline, the paved road's suite for a project the factory built). A command is never
  invented.

Reading runs git read-only through runner_ci (no shell, timeouts, remembered per commit) and writes nothing. Anything
that cannot be read is not measured: ``None``, and the old chain applies.
"""

from __future__ import annotations

from typing import Any

from kernel import runner_ci, runner_record

MAX_ROOTS = 4
MAX_SETUP = 3


def _record(project: Any) -> dict[str, Any] | None:
    try:
        return runner_record.record(project)
    except Exception:  # noqa: BLE001 - a record that cannot be read is not measured: the old chain applies
        return None


_where = runner_record._where


def _pairs(rec: dict[str, Any]) -> set[tuple[str, str]]:
    return {(str(r.get("cwd") or ""), " ".join(str(r.get("command") or "").split())) for r in rec.get("roots") or []}


def _other(rec: dict[str, Any], kind: str) -> dict[str, Any] | None:
    return next((o for o in rec.get("others") or [] if o.get("kind") == kind), None)


def _chosen_lines(rec: dict[str, Any]) -> list[str]:
    out = [runner_record.words(rec)]
    ci = _other(rec, "ci")
    if ci and (str(ci.get("cwd") or ""), " ".join(str(ci.get("command") or "").split())) not in _pairs(rec):
        out.append(f"Its CI runs `{ci['command']}` {_where(ci.get('cwd') or '')} ({ci['said']}); the mapping above is "
                   "what Rihmasto's tests check runs.")
    return out


def _setup(project: Any, folders: set[str]) -> list[str]:
    repo, rev = runner_record.repository(project)
    if repo is None:
        return []
    found = runner_ci.stated(repo, rev, runner_ci.is_install)
    seen: dict[tuple[str, str], str] = {}
    for s in found:
        if s["cwd"] in folders and (s["cwd"], s["command"]) not in seen:
            seen[(s["cwd"], s["command"])] = f"Set up first: `{s['command']}` {_where(s['cwd'])} ({s['said']})"
    return list(seen.values())[:MAX_SETUP]


def _baseline(project: Any) -> dict[str, str]:
    """An adopted project's baseline: each command it ran, with its verdict and revision."""
    if project.meta.get("source_kind") != "adopted":
        return {}
    base = project.read("baseline.json", {}) or {}
    at = str(base.get("revision") or "")[:12]
    out = {}
    for run in base.get("runs") or []:
        if isinstance(run, dict) and run.get("command"):
            line = " ".join(str(w) for w in run["command"])
            out[" ".join(line.split())] = f"{run.get('verdict') or 'not measured'} at the adoption's baseline" + (
                f" {at}" if at else "")
    return out


def _ci_lines(project: Any, rec: dict[str, Any]) -> list[str]:
    baseline = _baseline(project)
    roots = (rec.get("roots") or [])[:MAX_ROOTS]
    out = []
    for r in roots:
        said = r.get("said") or rec["source"]["said"]
        ran = baseline.pop(" ".join(str(r["command"]).split()), None)
        out.append(f"`{r['command']}` {_where(r['cwd'])} ({said}): the project's CI runs it; run the same before you "
                   "report" + (f" ({ran})" if ran else ""))
    out += _setup(project, {str(r["cwd"]) for r in roots})
    out += [f"`{cmd}` ({said})" for cmd, said in baseline.items()]
    stated = _other(rec, "instructions")
    if stated and " ".join(str(stated.get("command") or "").split()) not in {c for _, c in _pairs(rec)}:
        out.append(f"Its instructions state `{stated['command']}` ({stated['said']}); the CI's is what checks merges.")
    return out


def lines(project: Any) -> list[str] | None:
    """The brief's test lines from the record: a person's mapping, else the CI's command; None for neither."""
    rec = _record(project)
    if rec is None or not rec.get("command"):
        return None
    kind = rec["source"]["kind"]
    if kind in runner_record.CHOSEN:
        return _chosen_lines(rec)
    if kind == "ci":
        try:
            return _ci_lines(project, rec)
        except Exception:  # noqa: BLE001 - a workflow that cannot be read is not measured
            return None
    return None


def gate_line(project: Any) -> str:
    """How the agent's commits reach the gate: an attached repository's own gate, else the workspace's submit."""
    if project.meta.get("source_kind") == "attached":
        return f"`rihmasto repo gate {project.pid} --head <commit>` runs the gate on your commit"
    return f"`rihmasto workspace submit {project.pid} <folder>` sends your commits through the gate"


def said(project: Any) -> dict[str, Any]:
    """What the brief gives as the test command, and from where, for Ask Rihma and the command line."""
    rec = _record(project)
    found = lines(project)
    if found and rec is not None:
        return {"command": rec["command"], "cwd": rec["cwd"], "source": rec["source"]["kind"], "lines": found,
                "words": found[0]}
    from kernel import agent_bridge

    old = agent_bridge._tests(project, agent_bridge.conventions(project))
    return {"command": None, "cwd": "", "source": "earlier", "lines": old,
            "words": old[0] if old else "no test command is known for this project"}


__all__ = ["MAX_ROOTS", "MAX_SETUP", "gate_line", "lines", "said"]
