"""Start here's scan steps (FR-LND1-AC-10): scan the project when it was never scanned or the scan is old, and
accept the project's own sources the scan proposes, with one signature.

``scan_step``: a project with a folder on this computer (kernel/status_area.py ``applies``) whose latest scan is
missing or over a week old (kernel/project_scan.py confidence none or low) gets "Scan this project" (the control
``project_scan`` on the Overview). ``proposals_step``: when source detection proposes sources nobody mapped yet
(kernel/scan_proposals.py ``sources``), "Accept N proposals" (the control ``scan_accept``). Start here never tells a
person to write files by hand for Rihmasto to read: it offers what was found (``unread_step``).
"""

from __future__ import annotations

from typing import Any


def _step(sid: str, label: str, why: str, route: str, control: str, **extra: Any) -> dict[str, Any]:
    return {"id": sid, "label": label, "why": why, "route": route, "control": control, **extra}


def scan_step(project: Any) -> dict[str, Any] | None:
    """"Scan this project" when it was never scanned, or its last scan is over a week old; else None."""
    from kernel import project_scan, status_area

    try:
        if not status_area.applies(project):
            return None
        s = project_scan.summary(project)
    except (OSError, ValueError, KeyError):
        return None
    if s.get("scanned") and s.get("confidence") not in ("none", "low"):
        return None
    why = ("it was never scanned: one scan reads its folders and its agents' to-dos where they are (nothing is "
           "written there) and feeds the Board and its status" if not s.get("scanned") else
           f"its last scan is over a week old ({str(s.get('at') or '')[:10]}): scan again for an exact status")
    return _step("scan_project", "Scan this project" if not s.get("scanned") else "Scan it again", why,
                 f"#/p/{project.pid}/overview", "project_scan")


def proposals_step(project: Any) -> dict[str, Any] | None:
    """"Accept N proposals" when sources are proposed and not mapped yet; else None."""
    from kernel import scan_proposals

    found = scan_proposals.sources(project)
    if not found:
        return None
    kinds = sorted({str(p.get("kind")) for p in found})
    n = len(found)
    return _step("scan_accept", f"Accept {n} proposal{'s' if n != 1 else ''}",
                 f"Rihmasto found {', '.join(kinds)} the project keeps itself; accept them with one signature and "
                 "they are read as its own truth", f"#/p/{project.pid}/overview", "scan_accept",
                 keys=[p["key"] for p in found])


def unread_step(project: Any, step: Any, said: str, unread: list[dict[str, Any]]) -> dict[str, Any]:
    """Start here's "Its real sources were not read": the sources Rihmasto found to accept with one signature, or
    the scan that finds them; never "write them into a file"."""
    found = proposals_step(project)
    if found is not None:
        return step("map_sources", "Its real sources were not read", f"{said}; {found['why']}", found["route"],
                    "scan_accept", unread=unread, keys=found["keys"])
    return step("map_sources", "Its real sources were not read", f"{said}; scan the project and accept the sources "
                "it proposes, or map one on Data sources", f"#/p/{project.pid}/overview", "project_scan",
                unread=unread)


__all__ = ["proposals_step", "scan_step", "unread_step"]
