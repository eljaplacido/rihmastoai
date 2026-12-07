"""Inline MCP / REST agent action approval queue (Ask-Before-Execute, inspired by Impri & HumanLayer).

Allows IDE and coding agents to pause before executing a risky, external, or irreversible tool call:
- ``request_approval`` queues a pending action (`ACT-0001`), posts a visible notice to the project's agent
  channel, and records ``action_approval_requested`` in the ledger.
- ``decide`` records a named human's ``approve``, ``edit`` (with modified action), or ``reject`` verdict.
- ``get`` / ``list_requests`` lets agents poll over MCP (``rihma_action_status``) and lets the cockpit
  render a clean approve / edit / reject queue in People in the loop & Live Sync Alerts.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from kernel import agent_channel as ch
from kernel.canon import DecisionRefused
from kernel.people import is_person

FILE = "action_approvals.json"
MAX_ITEMS = 100
RISKS = ("low", "medium", "high", "critical")
VERDICTS = ("approve", "edit", "reject")


def list_requests(project: Any, *, state: str | None = None) -> list[dict[str, Any]]:
    rows = project.read(FILE, [])
    if not isinstance(rows, list):
        return []
    return [r for r in rows if state is None or r.get("state") == state]


def get(project: Any, req_id: str) -> dict[str, Any]:
    """The action with this id; the newest when a file written before ids were unique holds it twice."""
    rid = str(req_id or "").upper()
    for r in reversed(list_requests(project)):
        if r.get("id") == rid:
            return r
    raise KeyError(f"no action approval request {rid}")


def _next_id(rows: list[dict[str, Any]]) -> str:
    """One more than the highest id ever kept, never the count: the queue keeps only its last MAX_ITEMS rows, so
    a count would hand out the same id again and an agent polling it could read another action's verdict."""
    seen = [int(str(r.get("id", ""))[4:]) for r in rows if str(r.get("id", "")).startswith("ACT-")
            and str(r.get("id", ""))[4:].isdigit()]
    return f"ACT-{max(seen, default=0) + 1:04d}"


# What the kernel reads in an action itself, so the risk an agent declares is a floor it cannot lower: a model
# that labels "drop the production database" low risk does not get it approved by a standing rule (FR-APL1).
_CRITICAL = re.compile(
    r"\b(drop\s+(the\s+)?(\w+\s+)?(database|db|schema|table)s?\b|truncate\s+table|rm\s+-[a-z]*r[a-z]*f?\s+/(\s|$)|terraform\s+destroy|"
    r"delete\s+(the\s+)?(prod|production)\b|push\s+(-f|--force)\b.*\b(main|master|prod)|"
    r"(main|master)\b.*push\s+(-f|--force)\b|mkfs|dd\s+if=)", re.I)
_HIGH = re.compile(
    r"(--force\b|\bpush\s+-f\b|\brm\s+-[a-z]*r|\bdrop\b|\bdelete\b|\bdestroy\b|\btruncate\b|\breset\s+--hard\b|"
    r"\bmigrat\w*|\bsecret|\bcredential|\btoken\b|\bpassword|\bchmod\s+777\b|\bsudo\b|curl[^|]*\|\s*(ba|z)?sh)", re.I)
# What reaches outside the machine (a deploy, a release, a publish, a push, an apply to a cluster or a cloud): high
# risk, and never approved by a preset alone, only by a standing rule that names its agents or targets (FR-APL1).
_OUTWARD = re.compile(
    r"(\b(deploy|release|publish)\w*|\bprod(uction)?\b|\bnpm\s+publish\b|\btwine\s+upload\b|\bgit\s+push\b|"
    r"\bdocker\s+push\b|\bkubectl\s+(apply|delete|scale|rollout)\b|\bhelm\s+(install|upgrade|uninstall)\b|"
    r"\bterraform\s+apply\b)", re.I)


def _plain(text: str) -> str:
    """The text as a person reads it: compatibility forms, accents, zero-width characters and look-alike letters
    (Cyrillic, Greek) folded to ASCII, so `gіt puѕh` is read as `git push` and not as something the kernel does
    not know."""
    from kernel.redteam.canary import _LOOKALIKE

    out = unicodedata.normalize("NFKD", text).translate(_LOOKALIKE)
    return "".join(c for c in out if unicodedata.category(c) not in ("Mn", "Cf"))


def outward(action: str) -> bool:
    """Whether the action reaches outside the machine: a deploy, a release, a publish, a push or an apply. Read from
    the action, not its target: editing docs/release-notes.md stays local work."""
    return bool(_OUTWARD.search(_plain(str(action or ""))))


def derived_risk(action: str, target: str = "") -> str:
    """The least risk the kernel sees in an action and its target: critical, high, or low (nothing it knows)."""
    text = _plain(f"{action} {target}")
    if _CRITICAL.search(text):
        return "critical"
    if _HIGH.search(text) or _OUTWARD.search(text) or ".." in str(target).replace("\\", "/").split("/"):
        return "high"
    return "low"


def _risk_of(declared: str, action: str, target: str) -> tuple[str, str]:
    """The risk a request is judged at: the higher of what the agent declared and what the kernel derives."""
    floor = derived_risk(action, target)
    return (floor if RISKS.index(floor) > RISKS.index(declared) else declared), floor


def _checked(action: str, risk: str) -> tuple[str, str]:
    """The action's words and its declared risk, or the refusal."""
    act_text = str(action or "").strip()
    if not act_text:
        raise ValueError("action description is required")
    r_lvl = str(risk or "medium").strip().lower()
    if r_lvl not in RISKS:
        raise ValueError(f"risk must be one of {', '.join(RISKS)}")
    return act_text, r_lvl


def request_approval(project: Any, *, agent: str, action: str, risk: str = "medium",
                     rollback: str = "", target: str = "", operator: str | None = None,
                     persona: str = "developer") -> dict[str, Any]:
    """Queue a tool/command action for explicit human approve, edit, or reject before execution."""
    act_text, r_lvl = _checked(action, risk)
    from kernel import approval_rules
    from kernel.store import updating_json

    tgt = str(target or "").strip()[:240]
    judged, floor = _risk_of(r_lvl, act_text, tgt)
    with updating_json(project.path(FILE), []) as rows:     # one id per ask, even when two agents ask at once
        if not isinstance(rows, list):
            rows[:] = []
        item = {
            "id": _next_id(rows), "state": "pending", "created": project.factory.clock.stamp(),
            "agent": str(agent or "coding-agent").strip()[:80],
            "operator": str(operator or "").strip()[:80] or None,
            "persona": persona, "action": act_text[:1200], "edited_action": None,
            "risk": judged, "declared_risk": r_lvl, "target": tgt,
            "rollback": str(rollback or "").strip()[:400], "decision": None,
        }
        if outward(act_text):
            item["outward"] = True
        if judged != r_lvl:
            item["risk_floor"] = f"declared {r_lvl}, judged {floor} from the action itself"
        rule, why = approval_rules.matching(project, item)
        item["why"] = why
        if rule is not None:     # a person's standing rule approves it now, in their name (FR-APL1)
            item["state"] = "approved"
            item["decision"] = {"verdict": "approve", "person": rule["by"], "persona": rule["persona"],
                                "rule": rule["id"], "note": why, "at": item["created"]}
        rows.append(item)
        del rows[:-MAX_ITEMS]
    rid, r_lvl = item["id"], judged
    who = ch.agent(item["agent"].lower(), operator or "<operator>", persona)
    said = (f"Approved at once ({rid}, {r_lvl} risk, {why}): {act_text[:280]}" if rule is not None
            else f"Approval requested ({rid}, {r_lvl} risk): {act_text[:280]}")
    ch.post(project, author=who, kind="progress" if rule is not None else "question", text=said,
            refs={"cards": [], "tasks": [], "criteria": []})
    project.log("action_approval_requested", {
        "id": rid, "agent": item["agent"], "risk": r_lvl, "person": operator, "persona": persona,
    })
    if rule is not None:
        project.log("action_auto_approved", {"id": rid, "rule": rule["id"], "person": rule["by"],
                                             "persona": rule["persona"], "risk": r_lvl, "agent": item["agent"]})
    return item


def _find_pending(rows: list[dict[str, Any]], rid: str) -> dict[str, Any]:
    target = next((r for r in reversed(rows) if r.get("id") == rid), None)
    if target is None:
        raise KeyError(f"no action approval request {rid}")
    if target.get("state") != "pending":
        raise ValueError(f"{rid} is already {target.get('state')}")
    return target


def decide(project: Any, req_id: str, *, verdict: str, person: str, persona: str,
           edited_action: str | None = None, note: str = "") -> dict[str, Any]:
    """Record a signed human decision (approve, edit, or reject) on a pending agent action."""
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person")
    v = str(verdict or "").strip().lower()
    if v not in VERDICTS:
        raise ValueError(f"verdict must be one of {', '.join(VERDICTS)}")
    from kernel.store import updating_json

    rid = str(req_id or "").upper()
    edited = str(edited_action or "").strip()[:1200]
    if v == "edit" and not edited:
        raise ValueError("edited_action is required when verdict is edit")
    with updating_json(project.path(FILE), []) as rows:   # two people deciding at once: one wins, one is told
        target = _find_pending(rows if isinstance(rows, list) else [], rid)
        target["state"] = "approved" if v in ("approve", "edit") else "rejected"
        if v == "edit":
            target["edited_action"] = edited
        target["decision"] = {"verdict": v, "person": person.strip(), "persona": persona,
                              "note": str(note or "").strip()[:400], "at": project.factory.clock.stamp()}
    project.log("action_approval_decided", {"id": rid, "verdict": v, "person": person.strip(), "persona": persona})
    return target


def _batch_request(req_ids: list[str], verdict: str, person: str) -> tuple[str, list[str]]:
    """A batch's verdict and ids, or the refusal: a person, approve or reject, at least one id."""
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person")
    v = str(verdict or "").strip().lower()
    if v not in ("approve", "reject"):
        raise ValueError("a batch is approved or rejected; an edit is made one action at a time")
    ids = [str(i or "").upper() for i in (req_ids or []) if str(i or "").strip()]
    if not ids:
        raise ValueError("name the actions to decide")
    return v, ids


def _batch_hold(row: dict[str, Any] | None, verdict: str) -> str | None:
    """Why one action of a batch is not decided with it, or None."""
    if row is None:
        return "no such action"
    if row.get("state") != "pending":
        return "not pending"
    if verdict == "approve" and row.get("risk") == "critical":
        return "a critical action is approved on its own, never in a batch"
    return None


def decide_many(project: Any, req_ids: list[str], *, verdict: str, person: str, persona: str,
                note: str = "") -> dict[str, Any]:
    """One person decides several pending actions at once (FR-APL1). Each is decided and recorded on its own, the
    batch is recorded once beside them, and a critical action is never approved in a batch: it is refused here and
    waits to be decided on its own. An id that is not pending is said, not fatal."""
    v, ids = _batch_request(req_ids, verdict, person)
    done, skipped = [], []
    for rid in dict.fromkeys(ids):
        try:
            why = _batch_hold(get(project, rid), v)
        except KeyError:
            why = "no such action"
        if not why:
            try:
                done.append(decide(project, rid, verdict=v, person=person, persona=persona,
                                   note=(note or f"decided in a batch of {len(ids)}")))
                continue
            except ValueError as exc:      # decided by someone else meanwhile
                why = str(exc)
        skipped.append({"id": rid, "why": why})
    project.log("action_approvals_batch", {"ids": [d["id"] for d in done], "verdict": v, "person": person.strip(),
                                           "persona": persona, "skipped": [s["id"] for s in skipped]})
    return {"decided": done, "skipped": skipped}


__all__ = ["decide", "decide_many", "get", "list_requests", "request_approval"]
