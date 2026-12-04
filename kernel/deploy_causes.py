"""Why a followed deployment's check is red or grey (FR-DPL2): its causes and its incident class.

``ROWS`` are plain tuples in the fields of kernel/health_causes.py ``Cause`` (id, title, means, realness, fix,
fix_kind). This module imports nothing from health_causes, which merges them before its ``SETUP`` line, so there is no
import cycle. A setup gap (the reader could not read, this machine is offline, the address is private, nothing
followed) never opens an incident: it shows on Health's cause board with its fix.

``classes()`` is put first in kernel/immune.py ``CLASSES``: a failing deployment's incident says what to do and opens
Destinations.
"""

from __future__ import annotations

from typing import Any

ROWS: tuple[tuple[str, str, str, str, str, str | None], ...] = (
    ("deploy_down", "A followed deployment does not answer as expected",
     "Its address answered with another status, too slowly, with a certificate about to end, or not at all.", "real",
     "Open it; read its last deploy and logs on Destinations; roll back or restart where it runs.", None),
    ("deploy_failed", "The latest deploy failed",
     "The deployment, workflow run or build that should have put the new version there failed.", "real",
     "Open the failing run or deployment (its link is in the evidence); fix and deploy again; the previous version "
     "may still answer.", None),
    ("deploy_behind", "Deployed is further behind the code line than allowed",
     "More commits wait on the code line than the deployment allows before it needs a look.", "look",
     "Deploy the code line, or raise \"fail when behind more than\" on the deployment.", None),
    ("deploy_not_read", "Rihmasto could not read which version runs",
     "The reader could not read it here (gh signed out, an SSH key refused, a machine asleep): nothing is known to be "
     "wrong with the deployment.", "setup",
     "The reader's own fix (gh sign-in, SSH key, machine awake): Test connection gives the steps.", None),
    ("deploy_offline_here", "This machine could not reach the network to read it",
     "Nothing answered from this machine, so nothing is known to be wrong with the deployment.", "setup",
     "Nothing is known to be wrong with the deployment; read again when online.", None),
    ("deploy_private_unreachable", "Only reachable from its private network; this machine is not on it",
     "The address is a private one and this machine is not on that network.", "setup",
     "Read it from a machine on that network, or over SSH from a machine there.", None),
    ("deploy_not_followed", "The check names no followed deployment",
     "The check was enabled for a deployment that is not followed any more.", "setup",
     "Follow it on Destinations, or disable the check.", None),
)


def classes() -> list[dict[str, Any]]:
    """The incident class of a failing followed deployment: what to do, Destinations, and the shared investigation."""
    from kernel.immune import INVESTIGATE, _a

    def match(doc: dict[str, Any]) -> bool:
        return (doc.get("kind") == "check_failed" and str(doc.get("where") or "").startswith("check:deployment:")
                and not str(doc.get("message") or "").startswith("not measured"))

    how = ("Read the cause and its fix in the check's evidence: a status or no answer (restart or roll back where it "
           "runs), a failed deploy (open its run), or too far behind the code line (deploy it, or allow more).")
    return [{"id": "deployment_failing", "title": "A followed deployment is failing", "classification": "external",
             "explain": "A deployment Rihmasto follows failed its check: it does not answer as expected, its latest "
                        "deploy failed, or it is further behind the code line than allowed. The evidence names the "
                        "status, the failing run and the drift.",
             "match": match,
             "remedies": [_a("deploy_how", "What to do", "explain", text=how),
                          _a("deploy_open", "Open Destinations", "link", href="#/p/{pid}/destinations",
                             why="See the deployment's state, last deploy, logs and what is not live yet"),
                          INVESTIGATE]}]
