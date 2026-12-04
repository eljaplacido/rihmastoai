"""Syncing an adopted project's upstream: the drift since its baseline, honestly (FR-RPJ1; sweep SW-adopt-data-2/3).

``sync`` fetches the upstream again (the folder or address it was adopted from) and its origin elsewhere when it was
adopted from a local clone (kernel/adopt_origin.py), records the drift since the baseline and, when the upstream
moved since the last look, opens one "Upstream changed: review" card. `main` is not moved: a person decides
(kernel/upstream_cards.py takes an accepted change in).

- **honest when the origin does not answer**: the sync is *not measured*, with when and why the origin did not
  answer and what was read instead (only the local copy); never "synced: 0 new commits" or passed, which would claim
  the origin had nothing new;
- **one card per new head**: the card opened for a new head supersedes every older upstream card still open, so the
  Inbox holds one decision about the upstream, not one per poll.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from kernel import adopt
from kernel.adopt import AdoptionRefused, _default_branch, _git_read, _upstream_head


def _drift(bare: Path, adopted: dict[str, Any], head: str, *, at: str) -> dict[str, Any]:
    """The drift of the upstream's head from the baseline. Commit messages and file names are the
    upstream's own bytes: what is not UTF-8 is replaced."""
    branch, baseline = adopted["default_branch"], adopted["baseline"]
    new = int(_git_read(bare, "rev-list", "--count", f"{baseline}..{head}"))
    rewritten = int(_git_read(bare, "rev-list", "--count", f"{head}..{baseline}"))
    files = [f for f in _git_read(bare, "diff", "--name-only", baseline, head).splitlines() if f]
    commits = [line for line in _git_read(bare, "log", "--format=%h %s", "-n", "20", f"{baseline}..{head}").splitlines()
               if line]
    return {"verdict": "passed", "branch": branch, "baseline": baseline, "upstream": head, "new_commits": new,
            "rewritten": rewritten, "files_changed": len(files), "files": files[:200], "commits": commits,
            "moved_since_last_sync": head != (adopted.get("last_upstream") or baseline), "at": at, "card": None}


def _via_origin(adopted: dict[str, Any]) -> str:
    o = adopted.get("origin_read") or {}
    return f" (read from its origin {o['url']})" if o.get("ok") and o.get("url") else ""


def _drift_card(project: Any, adopted: dict[str, Any], drift: dict[str, Any]) -> str:
    from kernel import upstream_cards
    from kernel.change import submit

    new, rewritten, files = drift["new_commits"], drift["rewritten"], drift["files"]
    history = (f", and {rewritten} baseline commit(s) are no longer upstream (history was rewritten)"
               if rewritten else "")
    lines = ["Upstream changed: review", "",
             f"The upstream {adopted['source']}{_via_origin(adopted)} moved on {drift['branch']}: {new} commit(s) "
             "since the baseline "
             f"{drift['baseline'][:12]}{history}; {drift['files_changed']} file(s) differ.",
             "Nothing was merged: main stays at what the factory holds until a person decides.", ""]
    lines += [f"- {c}" for c in drift["commits"][:20]]
    if files:
        lines += ["", "Files: " + ", ".join(files[:30]) + (" ..." if len(files) > 30 else "")]
    card = submit(project, persona="developer", person=upstream_cards.UPSTREAM, text="\n".join(lines))
    project.log("upstream_change_opened", {"card": card["id"], "upstream": drift["upstream"], "new_commits": new})
    return str(card["id"])


def _branch_gone(project: Any, adopted: dict[str, Any], *, at: str) -> dict[str, Any]:
    """The tracked branch is gone upstream after a fetch that worked: most often the default branch
    was renamed. A change card says so once per new default branch; the factory keeps tracking the
    old name until a person decides."""
    from kernel import upstream_cards
    from kernel.change import submit

    bare, branch, baseline = project.path("repo.git"), adopted["default_branch"], adopted["baseline"]
    try:
        now = _default_branch(bare, "upstream")
    except AdoptionRefused:
        now = None
    head = _upstream_head(bare, now) if now and now != branch else None
    gone = {"verdict": "not measured", "branch": branch, "default_branch_now": now if head else None, "at": at,
            "card": None, "reason": f"not measured: the tracked branch {branch} is no longer upstream"
                                    + (f"; the upstream's default branch is now {now}" if head else "")}
    told = (adopted.get("branch_gone") or {}).get("default_branch_now")
    if head and told != now:
        ahead = int(_git_read(bare, "rev-list", "--count", f"{baseline}..{head}"))
        text = "\n".join(["Upstream changed: review", "",
                          f"The upstream {adopted['source']} no longer has the branch {branch} that the factory "
                          f"tracks: its default branch is now {now}, {ahead} commit(s) ahead of the baseline "
                          f"{baseline[:12]}.",
                          f"The factory keeps tracking {branch} until a person decides; nothing was merged and main "
                          "is not moved."])
        gone["card"] = submit(project, persona="developer", person=upstream_cards.UPSTREAM, text=text)["id"]
        adopted["branch_gone"] = {k: gone[k] for k in ("branch", "default_branch_now", "card", "at")}
    project.log("upstream_branch_gone", {k: gone[k] for k in ("branch", "default_branch_now", "card")})
    adopted["last_sync"] = {"at": at, "verdict": "not measured", "reason": gone["reason"], "card": gone["card"]}
    project.write("adopted.json", adopted)
    return gone


def _unanswered(project: Any, origin: dict[str, Any] | None, drift: dict[str, Any]) -> dict[str, Any]:
    """The drift as not measured when the origin elsewhere did not answer: what was read instead, and why."""
    if origin is None or origin.get("ok"):
        return drift
    said = __import__("kernel.machine_fetch", fromlist=["x"]).origin_said(project)   # a copy on a machine too
    line = (said or {}).get("line") or f"Its origin did not answer ({origin.get('why')})."
    local = (f" The local copy alone holds {drift['new_commits']} commit(s) since it was brought in."
             if drift.get("new_commits") else "")
    return drift | {"verdict": "not measured", "reason": f"not measured: {line}{local}",
                    "origin": {"ok": False, "why": origin.get("why"), "tried": origin.get("tried"),
                               "url": origin.get("url"), "machine": origin.get("machine")}}


def _fetched(project: Any, bare: Any, timeout: int, asked: bool) -> tuple[dict[str, Any] | None,
                                                                         RuntimeError | None]:
    """(what its origin said, the upstream fetch's failure or None). A copy on a machine is read there through
    kernel/machine_fetch.py's one throttled read (FR-MCH1): offline is not measured, never a failure. A person's
    Sync (``asked``) always tries it; a poll shares the last read."""
    from kernel import adopt_origin

    got = __import__("kernel.machine_fetch", fromlist=["x"]).upstream_fetch(project, timeout=timeout, asked=asked)
    if got is not None:
        return got, None
    try:
        adopt._net(bare, "fetch", "-q", "--prune", "upstream", timeout=timeout)
        failed = None
    except RuntimeError as exc:
        failed = exc
    return adopt_origin.refresh(project, timeout=timeout, force=True), failed    # where the work happens, read-only


def sync(project: Any, *, timeout: int = 300, asked: bool = False) -> dict[str, Any]:
    """Fetch the upstream again, and its origin elsewhere when it was adopted from a local clone
    (kernel/adopt_origin.py), and record the drift since the baseline. When the upstream moved
    since the last look, open a change card for people to review (it supersedes the older ones).
    When the origin does not answer, the drift is not measured, with why. `main` is not moved."""
    from kernel import change_outcome, upstream_cards

    adopted = project.read("adopted.json")
    if not adopted:
        raise ValueError(f"{project.pid} was not adopted: there is no upstream to sync")
    bare, at = project.path("repo.git"), project.factory.clock.stamp()
    origin, failed = _fetched(project, bare, timeout, asked)
    if failed is not None and not (origin or {}).get("ok"):
        project.log("upstream_sync_failed", {"error": str(failed)[:300]})
        return {"verdict": "not measured", "reason": f"not measured: the upstream could not be fetched ({failed})",
                "at": at}
    change_outcome.apply_accepted(project, None, [], upstream_only=True)    # an accepted change goes in first
    adopted = project.read("adopted.json") or adopted
    head = _upstream_head(bare, adopted["default_branch"])
    if head is None:
        return _branch_gone(project, adopted, at=at)
    drift = _drift(bare, adopted, head, at=at)
    project.log("upstream_synced", {k: drift[k] for k in ("branch", "baseline", "upstream", "new_commits",
                                                            "rewritten", "files_changed", "moved_since_last_sync")}
                | {"files": drift["files"][:50]})
    if drift["moved_since_last_sync"] and (drift["new_commits"] or drift["rewritten"]):
        drift["card"] = _drift_card(project, adopted, drift)
    drift["superseded"] = upstream_cards.supersede(project)       # one open upstream card: the newest
    drift = _unanswered(project, origin, drift)
    adopted.update(last_upstream=head, last_sync={k: drift[k] for k in ("upstream", "new_commits", "rewritten",
                                                                       "files_changed", "at", "card", "verdict")}
                   | ({"origin": origin.get("ok")} if origin else {}))
    project.write("adopted.json", adopted)
    return drift


__all__ = ["sync"]
