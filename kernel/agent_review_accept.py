"""An agent review's findings into the change loop, or dismissed with a reason (FR-ARV2-AC-5..7).

A person chooses, in one signed act. ``accept`` files each chosen finding of the latest report as a change card through
kernel/change.py's own ``submit`` and ``triage``, as an assessment's findings are (kernel/assess_cards.py), so every
card follows the usual decisions: a class label from a persona outside the change deciders that differs from the
rules' reading still waits on a business decision (FR-P4), a defect naming no requirement asks which one it breaks
(FR-DF3), a change request or a new requirement waits on its business decision. A defect on a requirement the person
names has its which-requirement question answered in the same act by that person (``Canon.answer``), which
kernel/change.py reads when the change is applied and adds the regression criterion; nothing is written into a
card's triage by hand. A finding whose card is still open is skipped and says so. ``WHOLE`` files an unreadable
report whole as one change.

``dismiss`` needs a reason, kept in the review's own file and never in the ledger; a critical or high finding is
dismissed only by a persona that answers for it. The review is settled once every finding of its latest report is
decided; a newer report starts again, and the older report keeps its decisions.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from kernel import agent_review as ar
from kernel import agent_review_findings as arf
from kernel.canon import DecisionRefused
from kernel.store import read_json, updating_json

DISMISSERS_HIGH = ("business_owner", "product_owner", "developer", "it", "compliance")
WHOLE = "ALL"
MAX_IDS = 50
WHOLE_LIMIT = 20_000
REASON_LIMIT = 500


def card_text(row: dict[str, Any], report: dict[str, Any], f: dict[str, Any], checked: str | None) -> str:
    """The change a finding asks for, in words a person decides on: its first line is the card's title."""
    at = f"evidence checked at {checked[:12]}" if checked else "evidence not checked: no commit could be read"
    lines = [f"{f['title']} [{row['id']} {f['id']}]", "",
             f"From agent review {row['id']} by {report.get('agent') or row['to']} (report {report['sha256'][:12]}, "
             f"filed {report['via']}, {at}): finding {f['id']}, severity {f['severity']}, kind "
             f"{f.get('kind') or 'not stated'}."]
    lines += [f"Found: {f['summary']}"] if f.get("summary") else []
    if f.get("evidence"):
        lines += ["", "Evidence:", *(f"- {e['text']}: {e['verdict']}"
                                     + (f" ({e['why']})" if e.get("why") else "") for e in f["evidence"])]
    return "\n".join([*lines, "", f"Suggested change: {f.get('suggestion') or 'not given'}"])


def _latest(project: Any, rid: str, sha: str | None) -> tuple[dict[str, Any], dict[str, Any]]:
    row = ar._row(project, rid)
    report = ar.latest_report(project, row["id"])
    if report is None:
        raise ar.ReviewConflict(f"{row['id']} has no findings report yet")
    if sha and not report["sha256"].startswith(str(sha).strip().lower()):
        raise ar.ReviewConflict("a newer report came back: read it first")
    return row, report


def _wanted(ids: Iterable[str], report: dict[str, Any]) -> list[str]:
    wanted = list(dict.fromkeys(str(i).strip().upper() for i in ids if str(i).strip()))
    if not 1 <= len(wanted) <= MAX_IDS:
        raise ar.AgentReviewRefused(f"name between 1 and {MAX_IDS} findings (F1, F3 and so on)")
    known = {f["id"] for f in report.get("findings") or []} | {WHOLE}
    unknown = [i for i in wanted if i not in known]
    if unknown:
        raise ar.AgentReviewRefused(f"no finding {', '.join(unknown)} in this report: its findings are "
                                    f"{', '.join(sorted(known - {WHOLE})) or 'none'}")
    return wanted


def decided(project: Any, rid: str, sha: str) -> dict[str, Any]:
    """Each finding's decision on the report ``sha``, by finding id."""
    doc = read_json(ar._detail_path(project, rid.upper()), {}) or {}
    head = str(sha)[:12] + ":"
    return {k[len(head):]: v for k, v in (doc.get("decisions") or {}).items() if k.startswith(head)}


def _card_state(card_id: str | None, canon: Any) -> str | None:
    try:
        return str(canon.get_card(card_id)["state"]) if card_id else None
    except KeyError:
        return None


def _whole(row: dict[str, Any], report: dict[str, Any]) -> dict[str, Any]:
    text = str(report.get("text") or "")[:WHOLE_LIMIT]
    return {"id": WHOLE, "title": f"Findings of agent review {row['id']}", "severity": "not stated", "kind": "",
            "summary": text, "evidence": [], "suggestion": "read the report and say what changes"}


def _answer_requirement(project: Any, tri: dict[str, Any], req: str, rid: str, fid: str, *, person: str,
                        persona: str) -> bool:
    from kernel.canon import Canon

    asked = tri.get("needs_requirement") or {}
    if not asked.get("question"):
        return False
    Canon(project).answer(asked["question"], f"{req} (named when accepting {rid} {fid})", person=person,
                          persona=persona)
    return True


def _open(project: Any, row: dict[str, Any], report: dict[str, Any], f: dict[str, Any], cls: str,
          req: str | None, *, person: str, persona: str) -> dict[str, Any]:
    from kernel.canon import Canon
    from kernel.change import submit, triage

    sha = report["sha256"]
    card = submit(project, persona=persona, person=person, text=card_text(row, report, f, report.get("checked_at")),
                  kind_hint=cls)
    origin = {"kind": "agent_review", "review": row["id"], "finding": f["id"], "report": sha[:12],
              "agent": report.get("agent"), "severity": f["severity"]}
    with Canon(project).edit_card(card["id"]) as c:
        c["refs"].update(origin="agent_review", review=row["id"], finding=f["id"])
        c["payload"]["origin"] = origin
    tri = triage(project, card["id"], model=None)
    answered = cls == "defect" and bool(req) and _answer_requirement(project, tri, str(req), row["id"], f["id"],
                                                                     person=person, persona=persona)
    out = {"finding": f["id"], "card": card["id"], "class": tri.get("class"), "requirement": req,
           "needs_decision": bool(tri.get("needs_decision")),
           "question": None if answered else (tri.get("needs_requirement") or {}).get("question")}
    project.log("agent_review_finding_accepted", {"review": row["id"], "finding": f["id"], "report": sha,
                                                  "card": card["id"], "class": out["class"],
                                                  "needs_decision": out["needs_decision"], "person": person,
                                                  "persona": persona})
    return out


def _choice(f: dict[str, Any], classes: dict[str, str], reqs: dict[str, str], live: set[str]) -> tuple[str, str | None]:
    from kernel.change import CLASSES

    rule = arf.proposed(f, live, live)
    cls = classes.get(f["id"]) or rule["class"]
    if cls not in CLASSES:
        raise ar.AgentReviewRefused(f"a finding becomes one of {', '.join(CLASSES)}, not {cls!r}")
    req = reqs.get(f["id"]) or (rule["requirement"] if cls in ("defect", "change_request") else None)
    if req and arf.requirement(req) not in live:
        raise ar.AgentReviewRefused(f"{req} is not a live requirement of this project")
    return cls, arf.requirement(req) if req else None


def accept(project: Any, rid: str, ids: Iterable[str], *, person: str, persona: str,
           classes: dict[str, str] | None = None, requirements: dict[str, str] | None = None,
           sha: str | None = None) -> dict[str, Any]:
    """Accept chosen findings of the latest report as change cards, signed, in one act."""
    from kernel import modules
    from kernel.canon import Canon

    ar._signed(person, persona, "accepting findings")
    modules.require(project.factory, "routes", "post_change", project.pid)    # the change loop is on here
    row, report = _latest(project, rid, sha)
    if ar.state_of(project, row) == "withdrawn":
        raise ar.ReviewConflict(f"{row['id']} is withdrawn")
    wanted = _wanted(ids, report)
    by_id = {f["id"]: f for f in report.get("findings") or []} | {WHOLE: _whole(row, report)}
    choices = _choices(project, wanted, by_id, classes, requirements)
    canon, key = Canon(project), report["sha256"][:12]
    earlier = decided(project, row["id"], key)
    opened, skipped = [], []
    for fid in wanted:
        before = earlier.get(fid) or {}
        if before.get("verdict") == "accepted" and _card_state(before.get("card"), canon) == "open":
            skipped.append({"finding": fid, "card": before["card"], "why": "its change card is still open"})
            continue
        made = _open(project, row, report, by_id[fid], *choices[fid], person=person, persona=persona)
        _decide(project, row["id"], f"{key}:{fid}", {"verdict": "accepted", "card": made["card"],
                                                     "class": made["class"], "requirement": made["requirement"],
                                                     "by": person, "persona": persona})
        opened.append(made)
    return {"review": ar.get(project, row["id"]), "opened": opened, "skipped": skipped,
            "said": _said(opened, skipped)}


def _choices(project: Any, wanted: list[str], by_id: dict[str, Any], classes: dict[str, str] | None,
             requirements: dict[str, str] | None) -> dict[str, tuple[str, str | None]]:
    """Each wanted finding's class and requirement: the person's, else as proposed; all checked before any is filed."""
    kinds = {str(k).upper(): str(v) for k, v in (classes or {}).items()}
    reqs = {str(k).upper(): str(v).upper() for k, v in (requirements or {}).items() if v}
    live = ar.live_requirements(project)
    return {fid: _choice(by_id[fid], kinds, reqs, live) if fid != WHOLE else ("new_requirement", None)
            for fid in wanted}


def _opened_words(o: dict[str, Any]) -> str:
    on = f" on {o['requirement']}" if o.get("requirement") else ""
    waits = ", waits on a business decision" if o["needs_decision"] else ""
    asks = f", asks {o['question']}" if o.get("question") else ""
    return f"{o['finding']} became {o['card']} ({o['class']}{on}{waits}{asks})"


def _said(opened: list[dict[str, Any]], skipped: list[dict[str, Any]]) -> str:
    parts = [_opened_words(o) for o in opened] + [f"{s['finding']} skipped: {s['why']} ({s['card']})" for s in skipped]
    return "; ".join(parts) or "Nothing was accepted."


def _decide(project: Any, rid: str, key: str, decision: dict[str, Any]) -> None:
    stamp = project.factory.clock.stamp()
    with updating_json(ar._detail_path(project, rid), {"reports": [], "decisions": {}}) as doc:
        doc.setdefault("decisions", {})[key] = decision | {"at": stamp}


def _reason(reason: Any) -> str:
    why = " ".join(str(reason or "").split())
    if not why:
        raise ar.AgentReviewRefused("say why the findings are dismissed")
    if len(why) > REASON_LIMIT:
        raise ar.AgentReviewRefused(f"a reason is at most {REASON_LIMIT} characters")
    return why


def _may_dismiss(high: list[str], persona: str) -> None:
    """A critical or high finding is dismissed only by a persona that answers for it (FR-ARV2-AC-6)."""
    if high and persona not in DISMISSERS_HIGH:
        one = len(high) == 1
        raise DecisionRefused(f"{', '.join(high)} {'is' if one else 'are'} critical or high: a "
                              f"{', '.join(d.replace('_', ' ') for d in DISMISSERS_HIGH)} dismisses "
                              f"{'it' if one else 'them'}")


def dismiss(project: Any, rid: str, ids: Iterable[str], *, reason: str, person: str, persona: str,
            sha: str | None = None) -> dict[str, Any]:
    """Dismiss chosen findings with a reason, signed; a critical or high one only by a persona that answers for it."""
    ar._signed(person, persona, "dismissing findings")
    why = _reason(reason)
    row, report = _latest(project, rid, sha)
    wanted = [i for i in _wanted(ids, report) if i != WHOLE]
    by_id = {f["id"]: f for f in report.get("findings") or []}
    _may_dismiss([i for i in wanted if by_id[i]["severity"] in ("critical", "high")], persona)
    from kernel.redteam.masking import mask

    key = report["sha256"][:12]
    for fid in wanted:
        _decide(project, row["id"], f"{key}:{fid}", {"verdict": "dismissed", "reason": mask(why), "by": person,
                                                     "persona": persona})
        project.log("agent_review_finding_dismissed", {"review": row["id"], "finding": fid, "report": report["sha256"],
                                                       "severity": by_id[fid]["severity"], "person": person,
                                                       "persona": persona})
    return {"review": ar.get(project, row["id"]), "dismissed": wanted,
            "said": f"Dismissed {', '.join(wanted)} of {row['id']}: {why}"}


__all__ = ["DISMISSERS_HIGH", "WHOLE", "accept", "card_text", "decided", "dismiss"]
