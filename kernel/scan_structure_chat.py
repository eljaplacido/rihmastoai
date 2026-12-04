"""Ask Rihma, by rule, about a project's delivery documents (FR-OBD1-AC-7): what its own files say about delivery.

"Which delivery documents does it have?", "does it have a deploy doc / an architecture doc / a QA doc / a runbook?",
"where are its delivery docs?" are answered from the latest scan (kernel/scan_delivery.py): each document with its
folder and path, the deploy targets its files declare and its CI. The next step follows the state: never scanned, the
scan is proposed; a scan over a week old, a rescan; a declared deploy target with no deployment document, a starter
for one and a change to add it (Report a change). "Is it up" and "test the deployment" are not asked here: they belong
to the run and connection answers. Nothing is written until a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.status_chat import _title

_KINDS = r"(?:deploy\w*|architecture|qa|quality|runbook|release|operations|ops|security|config\w*|hand-?over|" \
         r"read ?me|change ?log)"
DOCS = re.compile(r"\bdelivery (?:docs?|documents?|documentation)\b|"
                  rf"\b(?:does|has)\b.{{0,60}}\b(?:have|got)\s+(?:an?\s+|any\s+)?{_KINDS}\s+"
                  r"(?:docs?|documents?|notes?|guides?|files?)\b|"
                  r"\b(?:does|has)\b.{0,60}\b(?:have|got)\s+(?:an?\s+|any\s+)?runbooks?\b|"
                  rf"\bwhere (?:are|is) (?:its|the|their) {_KINDS}?\s*(?:docs?|documents?)\b", re.I)
STARTER = ("# Deploy\n\n## Where it runs\n<the target its files declare>\n\n## How to deploy\n1. ...\n\n"
           "## How to roll back\n1. ...\n\n## Who to call\n...")


def _out(text: str, pid: str, propose: list[Any]) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": f"#/p/{pid}/overview", "control": "scan_delivery_docs"},
            "propose": [p for p in propose if p], "dropped": [], "sources": [], "by": "rule",
            "matches": ["scan_delivery_docs"]}


def _report(factory: Any, project: Any, persona: str, deploy: str) -> dict[str, Any] | None:
    from kernel.ask_do_more import _action

    text = f"Add a DEPLOY.md that says how {_title(project)} is deployed to {deploy}, how to roll back and who to call"
    return _action(factory, project, persona, "report_change", {"text": text}, "Report a change: add a DEPLOY.md")[0]


def _lines(d: dict[str, Any]) -> tuple[list[str], list[str]]:
    """The documents with their folder and path, the deploy targets and CI; and the targets."""
    lines = [d["said"], *(f"- {doc['label']}: {doc['root']}: {doc['path']}" for doc in d["docs"] or [])]
    targets = sorted({str(x.get("label")) for x in d["deploy"] if x.get("label")})
    lines.append("Deploy targets its files declare: " + (", ".join(targets) or "none") + ".")
    lines.append("CI: " + (", ".join(str(c.get("label") or c.get("kind")) for c in d["ci"]) or "none declared") + ".")
    return lines, targets


def _next(factory: Any, project: Any, persona: str, d: dict[str, Any], targets: list[str]) -> tuple[str, Any]:
    """By rule: scan again when not read or old, a deployment document when it deploys without one, else the card."""
    from kernel.status_chat import scan_proposal

    if not d["measured"] or d.get("confidence") == "low":
        return "Next: scan it again, so the documents are read as they are now.", scan_proposal(factory, project,
                                                                                                 persona)
    if targets and not d["deploy_doc"]:
        return (f"Next: it deploys to {', '.join(targets)} but has no deployment document. A starter:\n{STARTER}\n"
                "Report a change below to add it.", _report(factory, project, persona, ", ".join(targets)))
    return "Next: the Project status card on the Overview opens each document's source.", None


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The delivery documents' answer, or None when the question is not about them."""
    if project is None or not DOCS.search(str(question or "")):
        return None
    from kernel import project_scan, scan_delivery
    from kernel.status_chat import scan_proposal

    d = scan_delivery.delivery(project_scan.summary(project))
    if not d["scanned"]:
        return _out(f"{_title(project)} was never scanned, so its delivery documents are not read yet. Scan it: I "
                    "read its folders where they are (nothing is written there).", project.pid,
                    [scan_proposal(factory, project, persona)])
    lines, targets = _lines(d)
    nxt, prop = _next(factory, project, persona, d, targets)
    return _out("\n".join([*lines, nxt]), project.pid, [prop])


__all__ = ["DOCS", "answer"]
