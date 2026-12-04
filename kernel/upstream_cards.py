"""An adopted project's "Upstream changed: review" cards: one open at a time, and accepting one takes the change in
(FR-RPJ1; sweep SW-adopt-data-1 and SW-adopt-data-3).

A sync opens a card when the upstream moved since the last look (kernel/adopt_sync.py). By rule:

- **supersede**: the newest open upstream card is the one decision about the upstream; every older one still open is
  withdrawn as superseded by it, recorded once each (``upstream_change_superseded``), never stacked one per poll;
- **take_in**: a person accepted it, so the change goes in: Rihmasto's main merges the upstream head the card was
  opened for (plumbing in its own copy, nothing checked out; the names the kernel holds on main, its `.gnomon/`
  surface, stay main's, as at adoption), and the baseline moves to that head. When the change conflicts with what
  main holds, nothing moves and the card is accepted but not taken in, with the files and what to do; it never goes
  through the spec amendment, which an upstream change is not;
- **step** and **said**: Start here and Ask Rihma say where the upstream stands from the same records: a card to
  decide, an accepted one not taken in (why and next), or an origin that did not answer.
"""

from __future__ import annotations

import subprocess
from typing import Any

UPSTREAM = "upstream sync"        # the name an upstream sync signs its change card with
NEXT = ("hand the merge to a coding agent where the project's code is (Hand off to an agent, in the project's "
        "header), or merge it there yourself; the next sync then reads it")


def is_upstream(card: dict[str, Any]) -> bool:
    return card.get("kind") == "change" and (card.get("payload") or {}).get("person") == UPSTREAM


def open_cards(project: Any) -> list[dict[str, Any]]:
    from kernel.canon import Canon

    return [c for c in Canon(project).cards(kind="change") if is_upstream(c)]


def supersede(project: Any) -> list[str]:
    """Withdraw every open upstream card but the newest, as superseded by it. Returns the ids withdrawn."""
    from kernel.canon import Canon

    cards = open_cards(project)
    if len(cards) < 2:
        return []
    keep, canon = cards[-1]["id"], Canon(project)
    for c in cards[:-1]:
        canon.close(c["id"], f"superseded by {keep}: the upstream moved again, and {keep} holds every commit since "
                             "the baseline")
        project.log("upstream_change_superseded", {"card": c["id"], "by": keep})
    return [c["id"] for c in cards[:-1]]


def head_of(project: Any, card_id: str) -> str | None:
    """The upstream head a card was opened for, as its sync recorded it."""
    rows = [r["event"]["payload"] for r in project.ledger().of_kind("upstream_change_opened")]
    return next((str(p["upstream"]) for p in reversed(rows) if p.get("card") == card_id and p.get("upstream")), None)


def _held(path: str) -> bool:
    from kernel.adopt import KERNEL_HELD, _opens

    first = path.replace("\\", "/").split("/", 1)[0]
    return any(_opens(first, name) for name in KERNEL_HELD)


def _git_in(bare: Any, *args: str, data: bytes | None = None) -> str:
    """git in Rihmasto's own copy, with input when given; its error raised as ValueError (said, not dropped)."""
    from kernel import git_guard

    proc = subprocess.run(["git", *git_guard.flags(), *args], cwd=bare, input=data, capture_output=True, check=False,
                          stdin=None if data is not None else subprocess.DEVNULL)
    if proc.returncode not in (0, 1) or (proc.returncode == 1 and args[0] != "merge-tree"):
        raise ValueError(f"git {args[0]} refused: {proc.stderr.decode('utf-8', 'replace').strip()[-200:]}")
    return proc.stdout.decode("utf-8", "replace")


def _main_keeps_held(bare: Any, tree: str, main: str) -> str:
    """The merged tree with the names the kernel holds on main (its `.gnomon/` surface) as main has them."""
    def top(rev: str) -> list[str]:
        return [e for e in _git_in(bare, "ls-tree", "-z", rev).split("\0") if e]

    rows = [e for e in top(tree) if not _held(e.split("\t", 1)[1])]
    rows += [e for e in top(main) if _held(e.split("\t", 1)[1])]
    return _git_in(bare, "mktree", "-z", data="".join(r + "\0" for r in rows).encode("utf-8")).strip()


def _merge(bare: Any, main: str, head: str) -> str:
    """The tree of main merged with the upstream head, or ValueError naming the files that conflict."""
    out = _git_in(bare, "merge-tree", "--write-tree", "--name-only", "--no-messages", main, head)
    lines = [x for x in out.splitlines() if x.strip()]
    if not lines:
        raise ValueError("git could not merge the upstream head into main")
    clash = sorted({x for x in lines[1:] if not _held(x)})
    if clash:
        raise ValueError(f"the upstream change conflicts with what main holds in {len(clash)} file(s): "
                         + ", ".join(clash[:8]) + (" ..." if len(clash) > 8 else ""))
    return _main_keeps_held(bare, lines[0], main)


def take_in(project: Any, card_id: str) -> dict[str, Any]:
    """Take an accepted upstream change in: main merges the head the card was opened for and the baseline moves
    there. ValueError (with why) when it cannot, and then nothing moves."""
    from kernel import adopt_origin
    from kernel.lanes import GIT_ID, _git

    a = project.read("adopted.json") or {}
    bare, head = project.path("repo.git"), head_of(project, card_id)
    if not head or not _git(bare, "rev-parse", "--verify", "-q", f"{head}^{{commit}}", check=False):
        raise ValueError(f"the upstream head {card_id} was opened for is not in Rihmasto's copy: sync again")
    main = _git(bare, "rev-parse", "--verify", "refs/heads/main")
    if adopt_origin._ancestor(bare, head, main):
        merged = main                                  # main holds it already
    else:
        tree = _merge(bare, main, head)
        merged = _git(bare, *GIT_ID, "commit-tree", tree, "-p", main, "-p", head, "-m",
                      f"Take in the upstream change {card_id}: {a.get('default_branch')} at {head[:12]}")
        _git(bare, "update-ref", "refs/heads/main", merged, main)
    a.update(baseline=head, main=merged, taken_in={"card": card_id, "upstream": head, "main": merged,
                                                    "at": project.factory.clock.stamp()})
    project.write("adopted.json", a)
    project.log("upstream_taken_in", {"card": card_id, "upstream": head, "main": merged, "was": main})
    return {"card": card_id, "upstream": head, "main": merged}


def _accepted_not_taken(project: Any) -> tuple[str, str] | None:
    """The newest accepted upstream card whose change was not taken in, and why."""
    from kernel import change_outcome
    from kernel.canon import Canon

    for c in reversed(Canon(project).cards(state=None, kind="change")):
        if is_upstream(c) and (c.get("decision") or {}).get("verdict") == "accept":
            got = change_outcome.outcome(project, c["id"])
            return (c["id"], got["why"]) if got and got["state"] == "not_applied" else None
    return None


def step(project: Any) -> dict[str, Any] | None:
    """Start here's upstream step: a card to decide, an accepted one not taken in, or an origin that did not
    answer."""
    from kernel import adopt_origin

    pid = project.pid
    cards = open_cards(project)
    if cards:
        c = cards[-1]
        more = f" ({len(cards)} waiting)" if len(cards) > 1 else ""
        return {"id": "upstream_change", "label": f"Review the upstream change {c['id']}{more}",
                "why": "its repository moved on; decide whether the change is taken into the project's work",
                "route": f"#/p/{pid}/inbox/{c['id']}", "control": "decide", "card": c["id"]}
    stuck = _accepted_not_taken(project)
    if stuck:
        return {"id": "upstream_change", "label": f"Take in the upstream change {stuck[0]} by hand",
                "why": f"{stuck[0]} was accepted but not taken in: {stuck[1]}. Next: {NEXT}",
                "route": f"#/p/{pid}/board", "control": "handoff", "card": stuck[0]}   # the header's, on every view
    said = adopt_origin.said(project)
    if said and said["state"] == "unreachable":
        return {"id": "upstream_unreachable", "label": "Its origin did not answer: test the connection",
                "why": f"{said['line']} Test the connection, or sync again later",
                "route": "#/settings", "control": "reach_test"}
    return None


def said(project: Any) -> str:
    """Where the upstream's decisions stand, in one sentence, or ""."""
    cards = open_cards(project)
    if cards:
        return f" {cards[-1]['id']} (Upstream changed: review) waits for a decision in the Inbox."
    stuck = _accepted_not_taken(project)
    if stuck:
        return f" {stuck[0]} was accepted but not taken in: {stuck[1]}. Next: {NEXT}."
    taken = (project.read("adopted.json") or {}).get("taken_in") or {}
    return (f" {taken['card']} was accepted and taken in at {str(taken['upstream'])[:12]}."
            if taken.get("card") else "")


__all__ = ["NEXT", "UPSTREAM", "head_of", "is_upstream", "open_cards", "said", "step", "supersede", "take_in"]
