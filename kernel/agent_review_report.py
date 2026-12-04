"""Filing an agent review's findings report (FR-ARV2-AC-1): parsed and checked from the text as it came, kept masked.

The report comes back over MCP (``rihma_review_report``, signed as the agent for its operator), from the answer on the
review's ask (one signed click: the channel already holds that answer), or pasted by a person. It is parsed and each
evidence checked in memory from the raw text (kernel/agent_review_findings.py): masking first would turn a commit sha
and a CamelCase path into stars. Then every text field and the whole text are masked (kernel/redteam/masking.py),
except the paths present in the repository's tree and the commits checked, which stay readable; the raw text is
never written. The report is kept with the sha256 of its masked text; the last five keep their text and findings,
older ones their sha256, time and way only. One summary posted as the asked agent answers the ask in the channel.
The ledger gets ids, the sha256, the way it came, its size and the counts by severity, never its words.
"""

from __future__ import annotations

import hashlib
from typing import Any

from kernel import agent_channel as ch
from kernel import agent_review_findings as arf
from kernel import asks
from kernel.agent_review import (
    KEEP_REPORTS,
    MAX_REPORT,
    AgentReviewRefused,
    ReviewConflict,
    _detail_path,
    _row,
    _signed,
    get,
    state_of,
)
from kernel.redteam.masking import mask
from kernel.store import updating_json

CUTS = {"title": 200, "summary": 2000, "suggestion": 1000}


def _protected(text: str, keep: list[str]) -> str:
    """``text`` masked, except the paths found in the repository and the commits checked, which stay readable."""
    marks = {}
    out = str(text or "")
    for i, word in enumerate(sorted({k for k in keep if k}, key=len, reverse=True)):
        mark = f"\u0001{i}\u0002"
        if word in out:
            marks[mark] = word
            out = out.replace(word, mark)
    out = mask(out)
    for mark, word in marks.items():
        out = out.replace(mark, word)
    return out


def _stored(checked: dict[str, Any], keep: list[str]) -> list[dict[str, Any]]:
    out = []
    for f in checked["findings"]:
        g = {k: _protected(str(f.get(k) or ""), keep)[:n] for k, n in CUTS.items()}
        ev = [{**{k: e.get(k) for k in ("kind", "line", "end", "verdict", "why")},
               "path": e["path"] if e.get("path") and e["path"].rstrip("/") in keep else None,
               "text": _protected(e["text"], keep)[:300]} for e in f.get("evidence") or []]
        out.append({**f, **g, "evidence": ev})
    return out


def _report_text(project: Any, row: dict[str, Any], text: str | None, from_ask: bool) -> tuple[str, str | None]:
    if not from_ask:
        return str(text or "").strip(), None
    ask = asks.get(project, row["ask"]) if row.get("ask") else None
    answer = (ask or {}).get("answer")
    if not answer:
        raise ReviewConflict(f"{row['id']}'s ask {row.get('ask')} has no answer yet: paste the report instead")
    return str(answer["text"]).strip(), f"ask:{answer['via']}"


def _author(row: dict[str, Any], via: str, person: str, persona: str, agent: str | None,
            harness: str | None) -> dict[str, Any]:
    """The channel author the summary is posted as, checked before anything is written."""
    name = str(agent or row["to"]).lower() if via == "mcp" else str(row["to"])
    if not ch.NAME.match(name):
        raise AgentReviewRefused(f"{name!r} is not an agent name: lower-case letters, digits, dots and hyphens "
                                 "(codex, claude-code)")
    a = (ch.agent(name, person, persona, harness) if via == "mcp" else
         ch.agent(name, person, persona, harness=f"{name} (pasted)"))
    try:
        return ch._checked_author(a)
    except ch.ChannelRefused as e:
        raise AgentReviewRefused(str(e)) from e


def _reports(project: Any, rid: str, change: Any) -> None:
    """Change the review's kept reports in place, under the record's lock."""
    with updating_json(_detail_path(project, rid), {"reports": [], "decisions": {}}) as doc:
        change(doc.setdefault("reports", []))


def _trim(kept: list[dict[str, Any]]) -> None:
    """The reports past the last five keep only their sha256, time and way."""
    for old in kept[:-KEEP_REPORTS]:
        for k in ("text", "findings"):
            old.pop(k, None)


def _take_back(rec: dict[str, Any]) -> Any:
    """Remove a report whose summary could not be posted: no report is kept without its signed answer."""
    def change(kept: list[dict[str, Any]]) -> None:
        at = max((i for i, r in enumerate(kept) if (r.get("sha256"), r.get("at")) == (rec["sha256"], rec["at"])),
                 default=None)
        if at is not None:
            del kept[at]
    return change


def file_report(project: Any, rid: str, text: str | None = None, *, via: str, person: str, persona: str,
                agent: str | None = None, harness: str | None = None, from_ask: bool = False) -> dict[str, Any]:
    """File a review's findings report, signed: parsed and its evidence checked from the text as it came, then kept
    masked with its sha256, and its ask answered in the channel with one summary. Everything is checked before the
    report is written; a summary that still cannot be posted takes the report back."""
    _signed(person, persona, "filing a findings report")
    row = _row(project, rid)
    author = _author(row, via, person, persona, agent, harness)
    if state_of(project, row, ask=asks.get(project, row["ask"]) if row.get("ask") else None) == "withdrawn":
        raise ReviewConflict(f"{row['id']} is withdrawn: it takes no report")
    raw, came = _report_text(project, row, text, from_ask)
    if not 1 <= len(raw) <= MAX_REPORT:
        raise AgentReviewRefused(f"a findings report is 1 to {MAX_REPORT} characters")
    parsed = arf.parse(raw)                                          # the raw text, in memory only
    checked = arf.verify(project, parsed["findings"], parsed["revision"])   # git runs before any lock is taken
    resolved = parsed["revision"] if checked["which"] == "report" else None   # only a commit that resolved is kept
    keep = [*checked["names"], *(x for x in (resolved, checked["checked_at"]) if x)]
    masked = _protected(raw, keep)
    sha = hashlib.sha256(masked.encode("utf-8")).hexdigest()
    how = came or via
    rec = {"sha256": sha, "at": project.factory.clock.stamp(), "via": how, "by": person, "agent": author["name"],
           "harness": harness, "chars": len(raw), "text": masked, "unstructured": parsed["unstructured"],
           "more": parsed["more"], "revision": resolved,
           "checked_at": checked["checked_at"], "which": checked["which"], "findings": _stored(checked, keep)}
    line = f"Findings report for {row['id']}: {arf.headline(rec['findings'])} (report {sha[:12]})."
    _reports(project, row["id"], lambda kept: kept.append(rec))
    try:
        msg = ch.post(project, author=author, kind="answer", text=line,
                      refs={"message": row["message"], "cards": [row["id"]]}, trace={"via": how, "review": row["id"]})
    except Exception:
        _reports(project, row["id"], _take_back(rec))
        raise
    _reports(project, row["id"], _trim)
    project.log("agent_review_report_filed", {
        "review": row["id"], "sha256": sha, "via": how, "chars": len(raw), "findings": len(rec["findings"]),
        "by_severity": arf.counts(rec["findings"]), "message": msg["id"], "person": person, "persona": persona,
        **({"agent": str(agent).lower()} if agent else {})})
    return {"review": get(project, row["id"]), "report": sha, "findings": arf.headline(rec["findings"]),
            "said": f"{line} {UNREADABLE if not rec['findings'] else DECIDE}"}


UNREADABLE = ("Ask the agent for the findings format the brief gives (Ask for the findings format, beside the report "
              "in Agent reviews), or accept the report whole as one change.")
DECIDE = "Accept the findings that should become changes, and dismiss the rest with a reason."
__all__ = ["CUTS", "UNREADABLE", "file_report"]
