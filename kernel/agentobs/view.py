"""The Agent sessions view of one project (FR-OBS1, FR-OBS2): read when it is asked for, never kept.

Its source is Rihmasto's own intake (kernel/agentobs/intake_source.py, attributed by folder, no mapping) unless IT
set an external agent observability service, which is then read through its API (kernel/agentobs/client.py) for the
project mapped to it. Six sections, each **measured** or **not measured** with why and how to get it measured (never
a zero for what was not seen): the sessions by harness over time, the rework hotspots, the failures and whether each
was recovered, governance coherence (sessions that read the contract before editing), the session trajectories, and
the source's own hash-chain verification with what its verdict attests. Every "how" is Rihmasto's own setup (Connect
it, OpenTelemetry to the intake, the relay) or IT's own note. The view is for developers and IT (``SEES``); for any
other persona it says so and reads nothing.
"""

from __future__ import annotations

from typing import Any

from kernel.agentobs import HUB, MAPPERS, SEES, VIEW, derive, module_on, settings
from kernel.agentobs.client import Hub, HubError, HubUnreachable, from_settings
from kernel.agentobs.intake_source import IntakeHub
from kernel.agentobs.mapping import candidates, current, instrumentation, suggest

SECTIONS = ("sessions", "rework", "failures", "governance", "trajectory", "chain")
MAX_ROWS = 50
HUB_START = ("check that the service runs at the address IT set (Settings, Agent observability), or ask IT; "
             "with no address set, Rihmasto reads its own intake instead")
BUFFER = "the intake is a working buffer, not a hash-chained record"


def nm(why: str, how: str) -> dict[str, Any]:
    """A section that is not measured, with why and how to get it measured."""
    return {"measured": False, "why": why, "how": how}


def _all_nm(why: str, how: str) -> dict[str, Any]:
    return {k: nm(why, how) for k in SECTIONS}


def _instrument_how(inst: dict[str, Any]) -> str:
    steps = inst.get("steps") or []
    note = next((x["command"] for x in steps if x["label"].startswith("IT's note")), None)
    first = steps[0]["command"] if steps else "rihmasto ide connect <pid> --folder <folder>"
    return ("make the repository report: Connect it (" + first + "), or issue a relay token in Development now and "
            "set OpenTelemetry to the intake (Report from any tool)" + (f"; IT's note: {note}" if note else ""))


def _how(hub: Any, name: str, sec: dict[str, Any]) -> dict[str, Any]:
    """A step section says which machines read only a summary: as why when unmeasured, or beside the measured ones."""
    if sec.get("measured"):
        note = (getattr(hub, "summary_note", lambda: None)()
                if name in ("failures", "governance", "trajectory") else None)
        return sec | {"summary_not_measured": note} if note else sec
    said = getattr(hub, "not_measured", lambda _n: None)(name)
    return sec if said is None else nm(said[0], said[1]) | {k: v for k, v in sec.items() if k == "per_session"}


def _base(project: Any, persona: str) -> dict[str, Any]:
    return {"project": project.pid, "title": project.meta.get("title"), "view": VIEW, "persona": persona,
            "for_personas": list(SEES), "mappers": list(MAPPERS), "applies": persona in SEES,
            "module_on": module_on(project), "by": "read when asked; nothing is kept"}


def build(factory: Any, project: Any, *, persona: str, hub: Any = None) -> dict[str, Any]:
    """The view's whole read model for ``persona``."""
    out = _base(project, persona)
    if not out["applies"]:
        out["why"] = "the Agent sessions view is for developers and IT"
        return out
    out["instrumentation"] = inst = instrumentation(project)
    if not out["module_on"]:
        out["sections"] = _all_nm("Agent observability is not turned on for this project",
                                  "a developer or IT turns it on in Settings, Modules (it is off by default)")
        return out
    s = settings(factory)
    source: Any = hub or from_settings(factory) or IntakeHub(factory, project)
    intake = isinstance(source, IntakeHub)
    out["source"] = "intake" if intake else "external"
    out["hub"] = {"configured": not intake, "url": s["url"], "where": s["where"], "token_env": s["token_env"],
                  "set_by": s["set_by"], "reachable": None, "chain_attests": None, "note": s["note"]}
    if intake:
        out["hub"].update(reachable=True, ui=source.ui(project.pid))
        out["mapping"] = None
        out["attributed"] = "attributed by folder: Rihmasto's own attribution of each session to its project"
        return _sections(source, project.pid, out, inst)
    out["mapping"] = {"current": current(project), "candidates": candidates(project), "suggested": None,
                      "hub_projects": []}
    return _read(source, out, inst)


def _read(hub: Hub, out: dict[str, Any], inst: dict[str, Any]) -> dict[str, Any]:
    try:
        out["hub"]["chain_attests"] = hub.health().get("chain_attests")
        out["hub"]["reachable"] = True
        listed = hub.projects()
    except (HubUnreachable, HubError) as exc:
        out["hub"].update(reachable=False, error=str(exc))
        out["sections"] = _all_nm(f"{HUB} did not answer: {exc}", HUB_START)
        return out
    mapping = out["mapping"]
    mapping["hub_projects"] = [{k: p.get(k) for k in ("project_id", "title", "last_event_at", "last_harness",
                                                      "event_count")} for p in listed[:MAX_ROWS]]
    mapping["suggested"] = suggest(mapping["candidates"], listed)
    pid = (mapping["current"] or {}).get("hub_project")
    out["hub"]["ui"] = hub.ui(pid)
    if not pid:
        out["sections"] = _all_nm(f"this project is not mapped to a project of {HUB}",
                                  "a developer or IT confirms the suggested project, or chooses one, below")
        return out
    return _sections(hub, pid, out, inst)


def _fetch(hub: Any, pid: str) -> tuple[dict[str, Any], str | None]:
    got: dict[str, Any] = {}
    try:
        got["project"] = hub.project(pid)
        if got["project"] is None:
            return got, None
        got["sessions"] = hub.sessions(pid)
        for name in ("insight", "intelligence", "metrics"):
            got[name] = hub.section(pid, name)
        got["chain"] = hub.chain(pid)
    except (HubUnreachable, HubError) as exc:
        return got, str(exc)
    return got, None


def _sections(hub: Any, pid: str, out: dict[str, Any], inst: dict[str, Any]) -> dict[str, Any]:
    got, error = _fetch(hub, pid)
    if error:
        out["sections"] = _all_nm(f"{HUB} stopped answering: {error}", HUB_START)
        return out
    if got.get("project") is None:
        out["sections"] = _all_nm(f"{HUB} has no project {pid}: no session from this repository reached it",
                                  _instrument_how(inst))
        return out
    out["hub_project"] = got["project"]
    intel = got["intelligence"]
    gov = intel.get("governance") if isinstance(intel.get("governance"), dict) else {}
    contract_files = {str(d.get("file")) for d in gov.get("docs") or [] if isinstance(d, dict)
                      and d.get("kind") == "contract"}
    rows = [derive.session_row(s, contract_files) for s in got["sessions"]]
    how = _instrument_how(inst)
    where = "the intake" if out.get("source") == "intake" else HUB
    out["sections"] = {"sessions": _sessions(got["sessions"], rows, got["insight"], how, where),
                       "rework": _rework(got["insight"], how), "failures": _how(hub, "failures",
                                                                                _failures(intel, rows, how)),
                       "governance": _how(hub, "governance", _governance(gov, rows, how)),
                       "trajectory": _how(hub, "trajectory", _trajectory(intel, rows, how)),
                       "chain": _chain(got["chain"], out["hub"]["chain_attests"], how)}
    out["sessions"] = rows[:MAX_ROWS]
    out["metrics"] = got["metrics"]
    return out


def _sessions(sessions: list[dict[str, Any]], rows: list[dict[str, Any]], insight: dict[str, Any],
              how: str, where: str = HUB) -> dict[str, Any]:
    if not sessions:
        return nm(f"{where} holds no session for this project yet", how)
    return {"measured": True, "count": len(sessions), **derive.by_harness(sessions),
            "harness_activity": insight.get("harness_activity") or [],
            "with_failure": sum(1 for r in rows if r["had_failure"])}


def _part(doc: dict[str, Any], key: str) -> dict[str, Any]:
    """One section of the hub's answer, or {} when it is missing or not an object."""
    got = doc.get(key)
    return got if isinstance(got, dict) else {}


def _rework(insight: dict[str, Any], how: str) -> dict[str, Any]:
    rw = _part(insight, "rework")
    if not rw.get("total_edits"):
        return nm("no edit by an IDE agent is recorded (reads are not rework)", how)
    keys = ("threshold", "total_files_edited", "total_edits", "files_above_threshold", "top_share")
    return {"measured": True, **{k: rw.get(k) for k in keys},
            "files": [f for f in rw.get("files") or [] if isinstance(f, dict)],
            "basis": rw.get("basis") or "Writes only (Edit, Write, MultiEdit, patch...), counted by the service; "
                                         "the ten most edited files"}


def _failures(intel: dict[str, Any], rows: list[dict[str, Any]], how: str) -> dict[str, Any]:
    q = _part(intel, "quality")
    if not q.get("tool_events"):
        return nm("no tool call by an IDE agent is recorded", how)
    stuck = [r for r in rows if r["failures"]["unrecovered"]]
    keys = ("tool_events", "tool_failures", "tool_failure_rate", "recovered_failures", "blocked_failures",
            "undetermined_failures", "recovery_rate")
    return {"measured": True, **{k: q.get(k) for k in keys}, "unrecovered_sessions": stuck[:MAX_ROWS],
            "basis": "A failure is recovered when the same tool later succeeds on the same file in that session; "
                     "one with no file (a shell command) cannot be told and is left out of the recovery rate"}


def _governance(gov: dict[str, Any], rows: list[dict[str, Any]], how: str) -> dict[str, Any]:
    told = [r["contract_first"] for r in rows if r["contract_first"] is not None]
    per = {"read_first": told.count(True), "edited_without": told.count(False),
           "not_measured": sum(1 for r in rows if r["contract_first"] is None)}
    if gov.get("contract_engagement_rate") is None:
        status = gov.get("contract_status") or "unknown"
        why = ("no session edited code yet" if status == "present" else
               f"no contract file is known in this repository (contract status: {status})")
        return nm(why, "keep the project's contract or AGENTS.md in the repository; " + how) | {"per_session": per}
    keys = ("contract_status", "sessions_total", "sessions_touching_code", "sessions_reading_contract",
            "sessions_contract_first", "contract_engagement_rate", "doc_reads", "source_edits")
    return {"measured": True, **{k: gov.get(k) for k in keys}, "per_session": per,
            "docs": [d for d in gov.get("docs") or [] if isinstance(d, dict) and d.get("kind") == "contract"],
            "basis": "A session that touched code and read the contract before its first edit, of those that "
                     "touched code (governance coherence)"}


def _trajectory(intel: dict[str, Any], rows: list[dict[str, Any]], how: str) -> dict[str, Any]:
    t = _part(intel, "trajectory")
    if not t.get("steps_total"):
        return nm("no step of an IDE agent is recorded", how)
    keys = ("steps_total", "productive", "exploratory", "execution", "corrective", "other", "exploration_ratio",
            "corrective_share", "median_steps_to_first_edit", "sessions_measured")
    return {"measured": True, **{k: t.get(k) for k in keys},
            "loops": [x for x in t.get("loops") or [] if isinstance(x, dict)],
            "strips": [{"session_id": r["session_id"], "harness": r["harness"], "strip": r["strip"],
                        "step_count": r["step_count"]} for r in rows[:12]]}


def _chain(chain: dict[str, Any], attests: Any, how: str = "") -> dict[str, Any]:
    status, ver = chain.get("status"), chain.get("verification") or {}
    if status == "buffer":
        return nm(BUFFER, "for a tamper-evident record, IT sets an external agent observability service whose chain "
                          "is persisted (Settings, Agent observability); what a person decides is in the ledger")
    if status == 503:
        return nm(f"the service's history ({chain.get('event_count')} events) is longer than it verifies in one "
                  "pass", "IT raises the service's aggregate ceiling, or reads its integrity route directly")
    if status not in (200, 409):
        return nm("the service gave no verdict for this project", "check the project id the project is mapped to")
    return {"measured": True, "valid": bool(ver.get("valid")), "checked": ver.get("checked"),
            "reachable": ver.get("reachable"), "breaks": len(ver.get("breaks") or []), "attests": attests,
            "meaning": "A stored chain the service cannot rewrite: tamper evidence" if attests == "persisted" else
                       "The service rebuilds this chain when it starts, so an intact verdict says only that the chain "
                       "it derived is self-consistent"}
