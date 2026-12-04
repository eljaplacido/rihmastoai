"""What a scanned project is missing, each gap with how to get it and a starter to copy (FR-STA1-AC-3, AC-15).

``missing(scan)`` is what a project with folders should have and this one does not, kept with every scan
(kernel/project_scan.py): no folder to read, no work list of its own, no owners, no decisions log, no deploy target,
no coding-agent session or none with open work. ``gaps(scan)`` reads the kept scan with its cards and adds what it
is worth adding beyond that:

- ``criteria``: the open, current items from records that can hold fields (JSON and JSON lines records, story
  catalogues: item or story) of which fewer than half carry acceptance criteria, with their codes (20 at most) as
  evidence; items kept only in Markdown lists cannot say criteria, so they are listed under ``unmeasured`` and never
  flagged; items that all carry criteria raise no gap;
- ``deploy_doc``: a deploy target is declared in its files but no DEPLOY document says how it is deployed.

Every gap gets ``fix`` (kernel/scan_starters.py): a starter to copy (a path and its text), the words of a change
card to file, and the question to ask Rihma. Nothing is ever written into the project's folders.
"""

from __future__ import annotations

from typing import Any

NO_FOLDER = "add the folder the project lives in (Overview, What this project is made of)"
FIELD_KINDS = ("item", "story", "task", "issue", "card", "ticket")
EVIDENCE = 20


def missing(scan: dict[str, Any]) -> list[dict[str, str]]:
    """What a project with folders should have and this one does not, each with how to get it."""
    s = scan["structure"]
    out = []
    if not scan["roots"]:
        return [{"key": "folders", "what": "no folder to read", "how": NO_FOLDER}]
    if not s["items"] and not s["boards"]:
        out.append({"key": "work", "what": "no work list of its own (no backlog, task list or board)",
                    "how": "keep the open work in a task list beside the code (TASKS.md or a backlog file), or "
                           "name the board it is kept on in a skill or the README; the next scan puts it on the Board"})
    if not s["owners"]:
        out.append({"key": "owners", "what": "no owners (no CODEOWNERS and no owner on any item)",
                    "how": "add a CODEOWNERS file, or an owner field on the items"})
    if not s["decisions"]:
        out.append({"key": "decisions", "what": "no decisions log or hand-over notes",
                    "how": "keep decisions with ids (D-0001) in docs/decisions.md and hand-overs in docs/handover/"})
    if not scan["deploy"]:
        out.append({"key": "deploy", "what": "no deploy target declared in its files",
                    "how": "add the infrastructure as code (CDK, Terraform, Bicep, compose) or a DEPLOY.md"})
    return out + _sessions_said(scan["sessions"])


def _sessions_said(s: dict[str, Any]) -> list[dict[str, str]]:
    """No session found, or session folders read that gave no to-do and no next step: which, and why."""
    why = "; ".join(f"{r.get('cwd')}: {r.get('why')}" for r in s.get("read") or [])[:600]
    if not s.get("found"):
        return [{"key": "sessions", "what": "no coding-agent session found in its folders",
                 "how": (f"read {why}. " if why else "") + "Work on it with Claude Code or Cursor in its folder; "
                        "Connect it on the Overview"}]
    if s.get("todos") or s.get("steps"):
        return []
    return [{"key": "session_work", "what": "no open to-do or next step in its agents' sessions",
             "how": f"read {why}. An agent's TodoWrite list or a memory note's Next or Pending lines reach the "
                    "Board on the next scan"}]


# -- beyond the kept list: acceptance criteria, a deploy document ---------------------------------------------

def _open_own(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [c for c in cards if (c.get("source") or {}).get("kind") == "own" and c.get("column") != "done"
            and not c.get("old")]


def _fields(c: dict[str, Any]) -> bool:
    path = str((c.get("source") or {}).get("path") or "").lower()
    return path.endswith((".json", ".jsonl")) and str(c.get("item_kind") or "item") in FIELD_KINDS


def _card_paths(cards: list[dict[str, Any]]) -> list[str]:
    return sorted({str((c.get("source") or {}).get("path")) for c in cards})[:10]


def criteria(scan: dict[str, Any]) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """(the criteria gap or None, what is not measured or None)."""
    own = _open_own(scan.get("cards") or [])
    measured = [c for c in own if _fields(c)]
    md_cards = [c for c in own if not _fields(c)]
    unmeasured = {"key": "criteria", "what": f"acceptance criteria on {len(md_cards)} open item(s) kept "
                  "in Markdown lists", "why": "a Markdown work list cannot hold criteria fields, so these are not "
                  "measured (never counted as missing)", "paths": _card_paths(md_cards)} if md_cards else None
    if not measured:
        return None, unmeasured
    without = [c for c in measured if not c.get("criteria")]
    if len(without) * 2 <= len(measured):
        return None, unmeasured
    codes = [str(c.get("code") or c.get("title"))[:40] for c in without][:EVIDENCE]
    return {"key": "criteria", "what": f"no acceptance criteria on {len(without)} of {len(measured)} open items",
            "how": "give each open item its acceptance criteria (Given/When/Then) in the record itself "
                   "(an acceptance_criteria list); the next scan counts them", "evidence": codes,
            "paths": _card_paths(without)}, unmeasured


def deploy_doc(scan: dict[str, Any]) -> dict[str, Any] | None:
    targets = sorted({str(d.get("label")) for d in scan.get("deploy") or [] if d.get("label")})
    docs = {k for d in (scan.get("structure") or {}).get("docs") or [] for k in (d.get("files") or {})}
    if not targets or "DEPLOY" in docs or "RUNBOOK" in docs:
        return None
    return {"key": "deploy_doc", "what": f"it deploys to {', '.join(targets)} but no DEPLOY document says how",
            "how": "add a DEPLOY.md naming the targets, the CI that ships them and how to roll back",
            "evidence": targets}


def gaps(scan: dict[str, Any] | None) -> dict[str, Any]:
    """The kept scan's gaps plus criteria and deploy_doc, each with its fix; and what is not measured."""
    from kernel import scan_starters

    if not scan:
        return {"scanned": False, "gaps": [], "unmeasured": []}
    found = [dict(m) for m in scan.get("missing") or []]
    crit, unmeasured = criteria(scan)
    found += [g for g in (crit, deploy_doc(scan)) if g]
    for g in found:
        g["fix"] = scan_starters.fix(g, scan)
    return {"scanned": True, "scan": scan.get("id"), "gaps": found, "unmeasured": [u for u in [unmeasured] if u]}


def find(scan: dict[str, Any] | None, key: str) -> dict[str, Any] | None:
    """One gap by its key, with its fix."""
    return next((g for g in gaps(scan)["gaps"] if g["key"] == key), None)


__all__ = ["NO_FOLDER", "criteria", "deploy_doc", "find", "gaps", "missing"]
