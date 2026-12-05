"""What the hand-off brief and the ask say for an agent review (FR-ARV1): read-only, the findings format, delivery.

``said`` is the brief's section "The review RW-0001" (kernel/agent_bridge.py ``change_said`` for a review): what to
review and its scope, that the review changes nothing, that the project's own test command is run and a failure is a
finding, the findings format, and the three ways back (``rihma_review_report`` over MCP, the answer to its ask, or a
person pastes it). ``ask_text`` is the ask's own words, short enough for the channel (4000 characters) and for a reply
link. Nothing here reads the repository: the ask carries only the review's words and the format.
"""

from __future__ import annotations

from typing import Any

EXPECTS = "a findings report: findings ranked by severity, each with evidence (file:line) and a suggested change"
FORMAT = (
    "Findings format (JSON or Markdown). JSON: {\"revision\": \"<commit you read>\", \"findings\": [{\"title\": "
    "\"...\", \"severity\": \"critical|high|medium|low|info\", \"kind\": \"bug|security|performance|reliability|"
    "infra|test|docs|design|question|other\", \"summary\": \"...\", \"evidence\": [\"src/app.py:40\"], "
    "\"requirement\": \"FR-2\", \"suggestion\": \"...\"}]}. Markdown: one finding per item, its severity first: "
    "\"- [HIGH] Title\", then the finding in words, \"Evidence: path/to/file.py:40\", \"Requirement: FR-2\" (when "
    "it breaks one) and \"Suggested change: ...\". Put \"Revision: <commit>\" at the top. Evidence is a path inside "
    "the repository with its line; Rihmasto checks each one at that commit and never opens links."
)
READ_ONLY = ("This is a read-only review: read and run, do not change code, commit or file changes. Your deliverable "
             "is a findings report; a person decides which findings become changes.")
TESTS = ("Run the project's own test command (How to run the tests, below) and report a failure as a finding with its "
         "output as evidence.")
LONG = "If it is longer than 8000 characters, put the critical and high findings first."


def _scope(card: dict[str, Any]) -> str:
    reqs = [str(r) for r in card.get("requirements") or []]
    return ("Scope: the requirements " + ", ".join(reqs) + " (their criteria are below)." if reqs
            else "Scope: the whole project.")


def deliver(card: dict[str, Any]) -> str:
    rid = card["id"]
    ask = f"as your answer to ask {card['ask']} (`rihma_channel_post` with kind answer and `reply_to` "
    ask += f"{card['message']})" if card.get("message") else "its message)"
    return (f"Deliver it with `rihma_review_report` (pid, review {rid}, report), or {ask}, or give it to the person "
            "to paste into Rihmasto's Agent reviews.")


def said(card: dict[str, Any]) -> list[str]:
    """The brief's section for an agent review."""
    where = f" (the agent on {card['machine']})" if card.get("machine") else ""
    return [str(card.get("text") or ""), "", _scope(card), "", f"**{READ_ONLY}**", "", TESTS, "", FORMAT, "",
            deliver(card) + where, LONG]


def ask_text(row: dict[str, Any]) -> str:
    """The ask's own words: what to review, read-only, the format in short, where the full brief is."""
    rid = row["id"]
    head = f"Agent review {rid}: {row['text']}"[:2400]
    reqs = ", ".join(row.get("requirements") or []) or "the whole project"
    return "\n".join([head, "", f"Scope: {reqs}. {READ_ONLY}",
                      "Report findings ranked by severity, each with evidence (path:line) and a suggested change; "
                      "the full format and the project's test command are in the brief.",
                      f"Fetch the full brief with `rihma_handoff` (change {rid}) or ask the person for it. Deliver "
                      f"the report with `rihma_review_report` (review {rid}) or as your answer here."])[:4000]


def answer_lines(row: dict[str, Any], ask: dict[str, Any] | None) -> list[str]:
    """How to deliver, appended to a brief copied on the command line."""
    card = {"id": row["id"], "ask": row.get("ask"), "message": (ask or {}).get("message") or row.get("message")}
    return ["## How to deliver the findings report", "", f"- {deliver(card)}", f"- {LONG}", ""]


__all__ = ["EXPECTS", "FORMAT", "READ_ONLY", "answer_lines", "ask_text", "deliver", "said"]
