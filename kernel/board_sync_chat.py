"""Ask Rihma about keeping a board kept outside git in step (FR-XBD1-AC-6), by rule from the plan.

- "is the studio board in step?", "keep the board in step", "sync the board": the drift from kernel/board_sync.py
  ``plan`` with the next step: link it (the board the scan found named is proposed), read it (pull), push the N
  changes ticked, or settle the conflicts;
- "link the board at <url>" proposes ``link_external_board`` with the kind its address says; "unlink the board"
  proposes the same with ``unlink``; "pull the board" proposes ``pull_external_board``; "push the board changes"
  proposes ``push_external_board`` with the push and create deltas; "keep ours for D-..." proposes
  ``resolve_board_conflict``.
Each proposal is the panel's own signed request, offered only to a persona that may confirm it.
"""

from __future__ import annotations

import re
from typing import Any

OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "link_external_board": ("Link the external board", "PUT", "/api/projects/{pid}/board/link", (),
                            ("kind", "address", "token_env", "direction", "status_map", "unlink", "scope"),
                            "xb_link"),
    "pull_external_board": ("Read the external board now", "POST", "/api/projects/{pid}/board/sync/pull", (), (),
                            "xb_pull"),
    "push_external_board": ("Push the changes to the external board", "POST", "/api/projects/{pid}/board/sync",
                            ("deltas",), ("deltas",), "xb_push"),
    "resolve_board_conflict": ("Settle a board conflict", "POST", "/api/projects/{pid}/board/sync/resolve",
                               ("delta", "keep"), ("delta", "keep"), "xb_conflict"),
}
BOARD = r"(?:(?:external|studio|outside|team'?s?|their|our|the|that|this|jira|linear|github|tracker)\s+)*" \
        r"(?:board|tracker|kanban)"
ASKED = re.compile(rf"\b(?:in step|in sync|out of (?:step|sync)|drift\w*|behind|sync\w*)\b.{{0,40}}\b{BOARD}\b|"
                   rf"\b{BOARD}\b.{{0,40}}\b(?:in step|in sync|out of (?:step|sync)|drift\w*|behind|sync\w*)\b", re.I)
LINK = re.compile(rf"\b(?:link|connect)\s+(?:to\s+)?{BOARD}\b", re.I)
UNLINK = re.compile(rf"\b(?:unlink|disconnect|forget)\s+{BOARD}\b", re.I)
PULL = re.compile(rf"\b(?:pull|read|fetch|refresh)\s+{BOARD}\b|\b{BOARD}\s+(?:pull|read)\b", re.I)
PUSH = re.compile(rf"\bpush\b.{{0,30}}\b{BOARD}\b|\bpush\b.{{0,20}}\b(?:the )?board changes\b|"
                  rf"\bapply\b.{{0,20}}\bboard (?:sync|changes)\b", re.I)
KEEP = re.compile(r"\bkeep (?P<keep>ours|theirs|our|their)\b.{0,30}\b(?P<id>D-[0-9a-f]{10})\b|"
                  r"\bignore\b.{0,30}\b(?P<ign>D-[0-9a-f]{10})\b", re.I)
URL = re.compile(r"https?://[^\s)>\]\"'`]+")
WRITERS = ("developer", "product_owner", "it", "business_owner")


def kind_of(url: str) -> str:
    low = url.lower()
    if "github.com" in low and "/projects/" in low:
        return "github_project"
    if "github.com" in low:
        return "github_issues"
    if "atlassian.net" in low or "/browse/" in low:
        return "jira"
    if "linear.app" in low:
        return "linear"
    return "agent"


def _base(project: Any, control: str) -> dict[str, Any]:
    return {"navigate": {"route": f"#/p/{project.pid}/board", "control": control}, "dropped": [], "sources": [],
            "by": "rule", "matches": [control]}


def _offer(factory: Any, project: Any, persona: str, op: str, args: dict[str, Any], summary: str) -> list[Any]:
    from kernel import assistant_ops

    if persona not in WRITERS:
        return []
    p = assistant_ops.proposal(factory, op, {"project": project.pid, **args}, persona=persona, project=project,
                               summary=summary)
    return [p] if p else []


def _whose(persona: str) -> str:
    return "" if persona in WRITERS else (f" Keeping the board in step is a developer's, product owner's, business "
                                          f"owner's or IT's act, not a {persona.replace('_', ' ')}'s: switch persona "
                                          "in the person chip.")


def _link(factory: Any, p: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import board_link

    url = (URL.findall(q) or [""])[0].rstrip(".,;:")
    if not url:
        found = board_link.get(p).get("suggested")
        if not found:
            return _base(p, "xb_link") | {"propose": [], "answer": (
                "Say the board's address (\"link the board at https://...\"), or open the External board panel on "
                "the Board and choose its kind: GitHub, Jira, Linear, or a board only your coding agent reaches.")}
        url, kind = found["address"], found["kind"]
    else:
        kind = kind_of(url)
    said = f"This links {url} as {board_link.KINDS[kind]} for this project only, pulling and pushing."
    if kind in board_link.TOKEN_KINDS:
        said += " Name the environment variable that holds its token in the panel (never the token itself)."
    if kind == "agent":
        said += " Rihmasto cannot reach it itself: your coding agent carries the plan (rihma_board_outbox) and " \
                "reports the board back (rihma_board_report)."
    return _base(p, "xb_link") | {"answer": said + _whose(persona), "propose": _offer(
        factory, p, persona, "link_external_board", {"kind": kind, "address": url, "direction": "both"},
        f"Link {url}")}


def _push_args(plan: dict[str, Any]) -> list[str]:
    return [d["id"] for d in plan["deltas"] if d.get("ticked")]


def _unread(factory: Any, p: Any, persona: str, plan: dict[str, Any]) -> dict[str, Any]:
    from kernel import board_link

    agent = board_link.get(p).get("kind") == "agent"
    said = f"{plan['why'].capitalize()}. " + ("Hand your coding agent the outbox (rihma_board_outbox): it reads the "
                                              "board and reports it back (rihma_board_report)." if agent else
                                              "Read it now below: nothing on the board changes.")
    return _base(p, "xb_pull") | {"answer": said + _whose(persona), "propose": [] if agent else _offer(
        factory, p, persona, "pull_external_board", {}, "Read the external board now")}


def _drift(plan: dict[str, Any]) -> str:
    c = plan["counts"]
    head = ("In step: the board and Rihmasto agree." if plan["in_step"] else
            f"Not in step: {plan['drift']} differ ({c['push']} behind ours, {c['pull']} ahead of ours, "
            f"{c['conflict']} changed on both sides).")
    more = f" {c['create']} of our open items are not on the board; {c['only_theirs']} are only on the board." \
        if c["create"] or c["only_theirs"] else ""
    return head + more + f" Read {str(plan.get('read_at') or '')[:16]} ({plan.get('via')})."


def _settle(factory: Any, p: Any, persona: str, plan: dict[str, Any], said: str) -> dict[str, Any]:
    d = next(x for x in plan["deltas"] if x["kind"] == "conflict")
    what = d.get("code") or d["title"]
    return _base(p, "xb_conflict") | {"propose": _offer(
        factory, p, persona, "resolve_board_conflict", {"delta": d["id"], "keep": "ours"}, f"Keep ours for {what}"),
        "answer": said + f" First settle {what}: ours {d['ours']}, theirs {d['their_word']}. Keep ours below, or say "
                         f"keep theirs for {d['id']}." + _whose(persona)}


def _status(factory: Any, p: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import board_sync

    plan = board_sync.plan(p)
    if plan.get("next") == "link":
        return _link(factory, p, persona, q)
    if plan.get("next") == "pull" and plan.get("drift") is None:
        return _unread(factory, p, persona, plan)
    said = _drift(plan)
    if plan["counts"]["conflict"]:
        return _settle(factory, p, persona, plan, said)
    ids = _push_args(plan)
    if ids:
        return _base(p, "xb_push") | {"answer": said + f" Next: push the {len(ids)} ticked changes (signed, one by "
                                                       "one, with live progress)." + _whose(persona), "propose": _offer(
            factory, p, persona, "push_external_board", {"deltas": ids}, f"Push {len(ids)} changes to the board")}
    return _base(p, "xb_pull") | {"answer": said + " Next: read it again when it has changed.",
                                  "propose": _offer(factory, p, persona, "pull_external_board", {},
                                                    "Read the external board now")}


def _keep(factory: Any, p: Any, persona: str, keep: Any) -> dict[str, Any]:
    did = keep.group("id") or keep.group("ign")
    how = "ignore" if keep.group("ign") else ("ours" if keep.group("keep").lower().startswith("our") else "theirs")
    return _base(p, "xb_conflict") | {"answer": f"This settles {did}: {how}. Confirm below." + _whose(persona),
                                      "propose": _offer(factory, p, persona, "resolve_board_conflict",
                                                        {"delta": did, "keep": how}, f"{how.title()}: {did}")}


def _unlink(factory: Any, p: Any, persona: str) -> dict[str, Any]:
    from kernel import board_link

    if not board_link.get(p)["linked"]:
        return _base(p, "xb_link") | {"answer": "No board is linked to this project.", "propose": []}
    return _base(p, "xb_link") | {"answer": "This unlinks the board; what was read stays as it was read."
                                            + _whose(persona), "propose": _offer(
        factory, p, persona, "link_external_board", {"unlink": True}, "Unlink the external board")}


def _asked(q: str) -> bool:
    return any(rx.search(q) for rx in (ASKED, LINK, UNLINK, PULL, PUSH, KEEP))


def _act(factory: Any, p: Any, persona: str, q: str) -> dict[str, Any]:
    from kernel import board_link

    keep = KEEP.search(q)
    if keep:
        return _keep(factory, p, persona, keep)
    if UNLINK.search(q):
        return _unlink(factory, p, persona)
    if LINK.search(q) or URL.search(q) and re.search(r"\blink\b", q, re.I):
        return _link(factory, p, persona, q)
    if PULL.search(q) and board_link.get(p)["linked"]:
        return _base(p, "xb_pull") | {"answer": "This reads the board now; nothing on it changes." + _whose(persona),
                                      "propose": _offer(factory, p, persona, "pull_external_board", {},
                                                        "Read the external board now")}
    return _status(factory, p, persona, q)


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The sync's answer or proposal; None when the question is not about keeping a board outside git in step."""
    from kernel.status_chat import _project

    q = str(question or "")
    if not _asked(q):
        return None
    p = _project(factory, project, q)
    return None if p is None else _act(factory, p, persona, q)


__all__ = ["OPS", "answer", "kind_of"]
