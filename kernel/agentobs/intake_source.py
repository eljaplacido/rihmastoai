"""Agent sessions read from Rihmasto's own intake, when no external service is set (FR-OBS2).

``IntakeHub`` answers the calls kernel/agentobs/view.py makes of an external service (``health``, ``projects``,
``project``, ``sessions``, ``section``, ``chain``, ``ui``) in the same ``/v1`` shapes, so the view's rules
(kernel/agentobs/derive.py) run unchanged. Its sessions are the project's own (kernel/agent_sessions.py: this
computer's local readers, and the sessions every other machine reported through the relay, OpenTelemetry or
``rihma_dev_report``, attributed to the project **by folder**, kernel/devlive_attr.py). No mapping is needed.

Two kinds of reading come in, and they measure different things:

- **step-level**: each step as it happens (OTLP logs, ``rihma_dev_report``, a tool posting each step through the
  relay with ``agent.reporter`` "step"). Failures and their recovery, contract read before edit and trajectories are
  measured from these only;
- **a summary per session**: the probe's reading over ssh, an import, the relay's probe, or this computer's own
  transcripts without steps posted. Sessions by harness and day and rework (files touched by three or more sessions)
  are measured from any reading; a step section says which machines' readings are summaries.

The intake is a working buffer, not a hash-chained record: the chain is "not measured", never a verdict. Nothing is
kept here and nothing is written: every call reads the buffer when the view is asked for.
"""

from __future__ import annotations

import statistics
import time
from collections import Counter
from typing import Any

from kernel.agentobs import derive

THRESHOLD = 3              # a file touched by three or more sessions is a rework hotspot
STEP_SOURCES = ("otlp", "mcp")
SUMMARY_SOURCES = ("ssh", "import", "here")
CONTRACT_DOCS = ("AGENTS.md", "CLAUDE.md", "contract.json", "contract/contract.json")
KINDS = {"edit": "productive", "read": "exploratory", "run": "execution", "fail": "corrective"}
HOW = ("issue a relay token in Development now and set the OpenTelemetry lines (Report from any tool), or connect "
       "the agent to Rihma's MCP server so it reports each step with rihma_dev_report")


def step_level(records: list[dict[str, Any]]) -> bool:
    """Whether a session's records carry each step: OTLP, MCP, or the relay with a step reporter."""
    return any(r.get("source") in STEP_SOURCES or (r.get("source") == "relay" and r.get("reporter", "step") == "step")
               for r in records)


def _step(r: dict[str, Any]) -> dict[str, Any]:
    files = r.get("files") or []
    return {"event_type": r.get("event"), "tool_name": r.get("tool"),
            "file_path": files[0] if files else r.get("target"), "occurred_at": r.get("at")}


class IntakeHub:
    """Rihmasto's intake, read for one project as an external service's read API would answer."""

    source = "intake"

    def __init__(self, factory: Any, project: Any, *, now: float | None = None) -> None:
        self.factory, self.target, self.now = factory, project, now
        self._rows: list[dict[str, Any]] | None = None
        self.summary_machines: list[str] = []

    # -- the calls the view makes ------------------------------------------------------------------------------

    def health(self) -> dict[str, Any]:
        return {"chain_attests": None, "source": "intake"}

    def projects(self) -> list[dict[str, Any]]:
        return [{"project_id": self.target.pid}]

    def ui(self, project_id: str | None = None) -> str:
        return f"#/p/{project_id or self.target.pid}/devlive"

    def project(self, project_id: str) -> dict[str, Any]:
        return {"project_id": project_id, "title": self.target.meta.get("title")}

    def sessions(self, project_id: str | None = None) -> list[dict[str, Any]]:
        if self._rows is None:
            self._rows = self._read()
        return self._rows

    def section(self, project_id: str, name: str) -> dict[str, Any]:
        rows = self.sessions(project_id)
        steps = [r for r in rows if r["step_level"]]
        if name == "insight":
            return {"rework": rework(rows), "harness_activity": _activity(rows)}
        if name == "intelligence":
            return {"quality": quality(steps), "governance": governance(self.target, steps),
                    "trajectory": trajectory(steps)} if steps else {}
        return {"completed_sessions": sum(1 for r in rows if r["status"] == "completed"),
                "failed_sessions": sum(1 for r in rows if r["had_failure"]),
                "tool_events": sum(int(r["step_count"]) for r in steps), "step_sessions": len(steps)}

    def chain(self, project_id: str) -> dict[str, Any]:
        return {"status": "buffer"}

    def not_measured(self, name: str) -> tuple[str, str] | None:
        """Why a step section is not measured, and how to get it measured; None for another section."""
        if name not in ("failures", "governance", "trajectory"):
            return None
        rows = self.sessions()
        if not rows:
            return "no session of this project reached the intake yet", HOW
        if any(r["step_level"] for r in rows):
            return None
        names = ", ".join(self.summary_machines) or "this computer"
        return f"{names}'s reading is a summary per session (the probe), not each step", HOW

    def summary_note(self) -> str | None:
        """Machines whose readings are summaries per session, named beside a measured step section."""
        if not self.summary_machines:
            return None
        names = ", ".join(self.summary_machines)
        its = "its reading is a summary" if len(self.summary_machines) == 1 else "their readings are summaries"
        return f"not measured for {names}: {its} per session (the probe), not each step"

    # -- reading ----------------------------------------------------------------------------------------------

    def _buffer(self) -> dict[str, list[dict[str, Any]]]:
        """Every machine's buffered records of a session, by session id."""
        from kernel import devlive_store

        now = time.time() if self.now is None else self.now
        out: dict[str, list[dict[str, Any]]] = {}
        for machine in devlive_store.machines_with_data(self.factory):
            for r in devlive_store.read(self.factory, machine, now=now):
                if r.get("session"):
                    out.setdefault(str(r["session"]), []).append(r)
        return out

    def _read(self) -> list[dict[str, Any]]:
        from kernel import agent_sessions, devlive

        got = agent_sessions.sessions(self.target, fresh=True)
        buffer, here = self._buffer(), devlive.this_name(self.factory)
        rows, summaries = [], set()
        for s in got.get("sessions") or []:
            recs = sorted(buffer.get(str(s.get("id")), []), key=lambda r: str(r.get("at") or ""))
            level = step_level(recs)
            if not level:
                summaries.add(str(s.get("machine") or here))
            rows.append(_row(s, recs if level else []) | {"step_level": level, "machine": s.get("machine") or here})
        self.summary_machines = sorted(summaries)
        return rows


def _row(s: dict[str, Any], recs: list[dict[str, Any]]) -> dict[str, Any]:
    steps = [_step(r) for r in recs if r.get("event") not in ("git.state", "ide.active")]
    failed = any(x["event_type"] == "tool.failed" for x in steps) or any(
        (t or {}).get("outcome") == "failed" for t in s.get("tests") or [])
    tools = s.get("tools") or {}
    return {"session_id": s.get("id"), "harness_name": s.get("harness"), "started_at": s.get("started_at"),
            "ended_at": s.get("last_active_at") if s.get("ended") else None, "duration_ms": None,
            "status": "completed" if s.get("ended") else "active" if s.get("active") else "idle",
            "had_failure": failed, "files": list(s.get("files_touched") or []),
            "tools": [{"tool_name": k, "count": v} for k, v in tools.items()] if isinstance(tools, dict) else [],
            "steps": steps, "step_count": len(steps)}


def _activity(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    n = Counter(str(r.get("harness_name") or "unknown") for r in rows)
    return [{"harness": h, "sessions": c} for h, c in sorted(n.items())]


def rework(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Files touched by three or more sessions (any reading: a summary names the files a session touched)."""
    per: Counter[str] = Counter(f for r in rows for f in dict.fromkeys(r.get("files") or []))
    total = sum(per.values())
    files = [{"file": f, "label": f.replace("\\", "/").rsplit("/", 1)[-1],
              "directory": f.replace("\\", "/").rsplit("/", 1)[0] if "/" in f.replace("\\", "/") else "",
              "edits": n, "sessions": n} for f, n in per.most_common(10)]
    above = sum(1 for n in per.values() if n >= THRESHOLD)
    return {"threshold": THRESHOLD, "total_files_edited": len(per), "total_edits": total,
            "files_above_threshold": above,
            "top_share": round(int(str(files[0]["edits"])) / total, 3) if total else None,
            "files": files, "basis": "Files touched by three or more sessions, from every reading in the intake "
                                     "(a session counts once per file); the ten most touched files"}


def quality(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Failures and their recovery, by derive.py's rules, over step-level sessions."""
    f = [derive.failures(s) for s in steps]
    events = sum(1 for s in steps for x in s["steps"] if x["event_type"] in ("tool.completed", "tool.failed"))
    fails = sum(x["failures"] for x in f)
    rec, blocked, und = (sum(x[k] for x in f) for k in ("recovered", "unrecovered", "undetermined"))
    return {"tool_events": events, "tool_failures": fails, "tool_failure_rate": round(fails / events, 3)
            if events else None, "recovered_failures": rec, "blocked_failures": blocked,
            "undetermined_failures": und, "recovery_rate": round(rec / (rec + blocked), 3) if rec + blocked else None}


def _contract_docs(project: Any) -> list[str]:
    from kernel.agentobs.mapping import repository

    folder = repository(project).get("folder")
    if folder is None:
        return []
    return [d for d in CONTRACT_DOCS if (folder / d).is_file()]


def _of_kind(steps: list[dict[str, Any]], kind: str) -> list[dict[str, Any]]:
    """Every step of one kind (read, edit) across the sessions."""
    return [x for s in steps for x in s["steps"] if derive.kind_of(x) == kind]


def _reads_contract(session: dict[str, Any], names: set[str]) -> bool:
    return any(derive.kind_of(x) == "read" and derive._base(x["file_path"]) in names for x in session["steps"])


def governance(project: Any, steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Contract read before edit, over step-level sessions; the contract documents found by name."""
    docs = _contract_docs(project)
    told = [derive.contract_first(s, set(docs)) for s in steps]
    touching = [t for t in told if t is not None]
    reads = Counter(derive._base(x["file_path"]) for x in _of_kind(steps, "read"))
    names = {derive._base(d) for d in docs} | set(derive.CONTRACT_NAMES)
    first = touching.count(True)
    return {"contract_status": "present" if docs else "absent", "sessions_total": len(steps),
            "sessions_touching_code": len(touching),
            "sessions_reading_contract": sum(1 for s in steps if _reads_contract(s, names)),
            "sessions_contract_first": first,
            "contract_engagement_rate": round(first / len(touching), 3) if touching and docs else None,
            "doc_reads": sum(reads.get(derive._base(d), 0) for d in docs),
            "source_edits": len(_of_kind(steps, "edit")),
            "docs": [{"file": d, "kind": "contract", "reads": reads.get(derive._base(d), 0)} for d in docs]}


def trajectory(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """The step kinds of step-level sessions: productive (edit), exploratory (read), execution (run), corrective
    (fail), other."""
    kinds = Counter(KINDS.get(k, "other") for s in steps for k in derive.strip(s, limit=10 ** 6))
    total = sum(kinds.values())
    firsts = [i for s in steps if (i := next((n for n, k in enumerate(derive.strip(s, limit=10 ** 6))
                                             if k == "edit"), None)) is not None]
    return {"steps_total": total, **{k: kinds.get(k, 0) for k in ("productive", "exploratory", "execution",
                                                                 "corrective", "other")},
            "exploration_ratio": round(kinds["exploratory"] / total, 3) if total else None,
            "corrective_share": round(kinds["corrective"] / total, 3) if total else None,
            "median_steps_to_first_edit": statistics.median(firsts) if firsts else None,
            "sessions_measured": len(steps), "loops": []}


__all__ = ["IntakeHub", "governance", "quality", "rework", "step_level", "trajectory"]
