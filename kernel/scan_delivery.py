"""A scan's delivery documents (FR-OBD1-AC-7): what the project's own files say about how it is delivered.

A scan (kernel/project_scan.py) reads each folder's delivery documents (kernel/work_signals.py ``DOC_FILES``: README,
DEPLOY, ARCHITECTURE, CONFIG, QA, CHANGELOG, HANDOVER, SYNC, CONTRIBUTING, SECURITY, RUNBOOK, RELEASE, OPERATIONS) and
keeps them in its ``structure.docs``, beside the deploy targets and the CI its files declare. ``delivery`` lists them
from the latest scan summary, each with its folder and path as its source, so the Project status card and Ask Rihma
say them. A scan kept before the documents were read says "not read in this scan, scan again": not measured, never
"none". Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

LABELS = {"README": "Read me", "DEPLOY": "Deployment", "ARCHITECTURE": "Architecture", "CONFIG": "Configuration",
          "QA": "Quality and testing", "CHANGELOG": "Change log", "HANDOVER": "Hand-over", "SYNC": "Sync",
          "CONTRIBUTING": "Contributing", "SECURITY": "Security", "RUNBOOK": "Runbook", "RELEASE": "Release",
          "OPERATIONS": "Operations"}
NOT_READ = "not read in this scan: scan again to read its delivery documents"


def docs(structure: dict[str, Any]) -> list[dict[str, Any]] | None:
    """Every delivery document with its folder and path; None when the scan did not read them."""
    if "docs" not in (structure or {}):
        return None
    out = []
    for row in structure.get("docs") or []:
        for kind, path in sorted((row.get("files") or {}).items()):
            out.append({"kind": kind.lower(), "label": LABELS.get(kind, kind.title()), "root": row.get("root"),
                        "path": path})
    return out


def delivery(summary: dict[str, Any]) -> dict[str, Any]:
    """The delivery documents, deploy targets and CI of the latest scan summary, and the words that say them."""
    if not summary.get("scanned"):
        return {"scanned": False, "docs": None, "deploy": [], "ci": [], "measured": False,
                "said": "Never scanned: Scan this project reads its delivery documents, deploy targets and CI."}
    got = docs(summary.get("structure") or {})
    deploy = [d for d in summary.get("deploy") or [] if isinstance(d, dict)]
    ci = [c for c in summary.get("ci") or [] if isinstance(c, dict)]
    if got is None:
        said = f"Delivery documents: {NOT_READ}."
    elif got:
        said = "Delivery documents: " + ", ".join(f"{d['label']} ({d['root']}: {d['path']})" for d in got) + "."
    else:
        said = ("Delivery documents: none in its folders (no README, DEPLOY, ARCHITECTURE, QA, RUNBOOK or "
                "CHANGELOG at the top or in docs/).")
    return {"scanned": True, "docs": got, "measured": got is not None, "deploy": deploy, "ci": ci, "said": said,
            "deploy_doc": any(d["kind"] in ("deploy", "runbook", "operations") for d in got or []),
            "scan": summary.get("id"), "at": summary.get("at"), "confidence": summary.get("confidence")}


__all__ = ["LABELS", "NOT_READ", "delivery", "docs"]
