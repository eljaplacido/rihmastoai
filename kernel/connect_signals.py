"""The Square's sources on IT's one view (FR-CNX1-AC-8, FR-CNX1-AC-9): what a person connected to hear a project's users
is a connection too, with who connected it, where it is kept, a Test and a Stop.

``of(factory, project)`` lists, in kernel/connect_items.py's shape (kind ``signal``, "Feedback sources (the Square)"):

- every source the project collects or stopped (kernel/signal_sources.py, ``SS-<n>``): its label and family, on or
  off, who connected it and when (its ``signal_source_connected`` record), where it is kept (``signal_sources.json``,
  its automation, and any variable a reader needs, by name only), its health from its last read, Test (reads it now,
  as its morning collect does) and Disconnect (Stop collecting: its automation paused, what it collected kept);
- every place found that needs IT or a reader first, as ``waiting`` with why and the steps.

``test`` and ``stop`` are what IT's Test and Disconnect call for one (kernel/connect_actions.py hands them over).
``needed`` reads the signals area's cells of the scorecard (kernel/signal_scorecard.py), never measured twice.
"""

from __future__ import annotations

from typing import Any

from kernel import connect_items as ci
from kernel import itdata as it
from kernel import signal_detect as sd
from kernel import signal_sources as ss
from kernel.status_chat import _title

KIND = "signal"
KIND_LABEL = {KIND: "Feedback sources (the Square)"}
PREFIX = "signal:"
ENV = {"github_issues": ["gh's own sign-in on this computer"],
       "inbox": ["the Telegram bot token's and the doorbell secret's variables (by name, Settings)"]}
TEST = {"how": KIND, "said": "reads it now, as its morning collect does"}
STOP = {"how": KIND, "label": "Stop collecting",
        "said": "stops reading it and pauses its automation; what it collected stays"}



def _written(project: Any, sid: str) -> dict[str, Any]:
    rec = next((r for r in reversed(ci.records(project, "signal_source_connected"))
                if (r["event"].get("payload") or {}).get("source") == sid), None)
    return ci.written(rec, project.pid, "connected on the Square")


def _health(project: Any, sid: str) -> dict[str, Any] | None:
    last = ss.kept(project).get(sid) or {}
    if not last.get("at"):
        return None
    ok = not last.get("error")
    return {"ok": ok, "at": last["at"], "why": last.get("error") or
            f"{len(last.get('records') or [])} signals read", "by": "read", "failures": 0 if ok else 1}


def _source_item(project: Any, s: dict[str, Any]) -> dict[str, Any]:
    fam = sd.FAMILIES.get(s.get("family") or "", {}).get("label", s.get("family"))
    on = s.get("state") == "connected"
    x = it.item(f"{PREFIX}{project.pid}:{s['id']}", KIND, f"{fam}: {s.get('label')} · {_title(project)}",
                direction="in", where=it.OUTSIDE if s.get("adapter") in ("github_issues", "inbox") else it.LOCAL,
                projects=[project.pid], scope="project", open=f"#/square?project={project.pid}",
                data_classes=["what users and testers say, masked"], source=s["id"], family=s.get("family"),
                adapter=s.get("adapter"))
    x["state"] = "on" if on else "off"
    x["written"] = _written(project, s["id"])
    x["kept_in"] = ([f"signal_sources.json {s['id']}"] + ([f"automation {s['automation']}"] if s.get("automation")
                                                          else []) + ENV.get(str(s.get("adapter")), []))
    x["health"] = _health(project, s["id"])
    x["test"] = dict(TEST) if on else {"how": None, "said": "stopped: collect it again on the Square to test it"}
    x["disconnect"] = dict(STOP) if on else {"why_not": f"stopped already ({(s.get('stopped') or {}).get('why')})"}
    return x


def _waiting_item(project: Any, f: dict[str, Any]) -> dict[str, Any]:
    x = it.item(f"{PREFIX}{project.pid}:find:{f['key']}", KIND, f"{f['label']} · {_title(project)}", direction="in",
                where=it.UNKNOWN, projects=[project.pid], scope="project", open=f"#/square?project={project.pid}",
                missing=list(f.get("steps") or []) or [f.get("why") or "needs IT or a reader first"],
                family=f.get("family"), find=f["key"])
    x["state"] = "waiting"
    x["why"] = f.get("why") or ("needs IT first" if f["how"] == "needs_it" else "no reader exists yet")
    x["written"] = {"by": None, "at": None, "record": None, "ledger": None, "what": "found by Rihma on the Square"}
    x["kept_in"] = []
    x["test"] = {"how": None, "said": "nothing to test until it is set up"}
    x["disconnect"] = {"why_not": "not connected: nothing to stop"}
    return x


def of(factory: Any, project: Any) -> list[dict[str, Any]]:
    """The project's Square sources and the places that wait on IT, as connections."""
    from kernel import signal_found as sf

    if project.pid.startswith("_") or project.meta.get("archived"):
        return []
    items = [_source_item(project, s) for s in ss.sources(project)]
    try:
        finds = sf.detect(factory, project)["finds"]
    except (OSError, ValueError, KeyError):
        finds = []
    items += [_waiting_item(project, f) for f in finds if f["state"] == "found" and f["how"] in ("needs_it",
                                                                                              "no_connector")]
    return items


def every(factory: Any) -> list[dict[str, Any]]:
    """Every product's Square sources, for the platform view."""
    return [x for p in factory.projects() if not p.pid.startswith("_") for x in of(factory, p)]


def _parts(x: dict[str, Any]) -> tuple[str, str]:
    pid, _, sid = str(x["id"])[len(PREFIX):].partition(":")
    return pid, sid


def test(factory: Any, x: dict[str, Any], *, person: str, persona: str) -> dict[str, Any]:
    """Read the source now, as its morning collect does; its outcome in a connection test's words."""
    pid, sid = _parts(x)
    try:
        got = ss.read(factory, factory.project(pid), sid, person=person, persona=persona, via="test")
    except (ss.SignalRefused, KeyError) as exc:
        return {"ok": False, "latency_ms": None, "why": str(exc)[:300]}
    if got.get("error"):
        return {"ok": False, "latency_ms": None, "why": got["error"]}
    return {"ok": True, "latency_ms": None, "why": f"{got['count']} signals read"}


def stop(factory: Any, x: dict[str, Any], *, person: str, persona: str, reason: str = "") -> str:
    """Stop collecting it (its automation paused, its signals kept); the words said back."""
    pid, sid = _parts(x)
    ss.stop(factory, factory.project(pid), sid, person=person, persona=persona,
            reason=reason or "stopped on Integrations and data")
    return f"Stopped collecting {x['label']}: its automation is paused and what it collected stays."


def needed(factory: Any, pid: str | None = None) -> list[dict[str, Any]]:
    """Where users are not heard yet, from the signals area's scorecard cells (read, never measured twice)."""
    from kernel import scorecard

    try:
        g = scorecard.recent(factory, area="signals", project=pid)
    except KeyError:
        return []
    labels = {c["key"]: c["label"] for c in g["columns"]}
    return [{"project": r["project"], "title": r["title"], "column": k, "column_label": labels.get(k), **c}
            for r in g["rows"] for k, c in r["cells"].items() if c.get("state") in scorecard.PROBLEMS]


__all__ = ["KIND", "KIND_LABEL", "PREFIX", "every", "needed", "of", "stop", "test"]
