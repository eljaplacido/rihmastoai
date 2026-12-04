"""More of a project's real work on the organic board (FR-OBD1-AC-1): its commits, its hosted issues and pull
requests, and what Rihma proposes, each card saying where it came from.

- **commits**: every git folder the scan read that is on this computer, ``git log --since=<DAYS> --no-merges``,
  read-only (kernel/material_git.py ``git``). A commit is a Done card (kind ``commit``, its short sha as the code,
  its subject as the title, its author and part); a commit whose subject names an existing card's code is attached
  to that card's ``commits`` instead. At most ``COMMITS`` cards, newest first, kept per (folder, HEAD).
- **hosted** issues and pull requests, when the project's origin is on GitHub (kernel/project_origin.py
  ``github_repo``): ``gh issue list`` and ``gh pr list``, open only, through gh's own sign-in. An issue is Backlog, or
  In progress when it is assigned or labelled in-progress or doing; a pull request is Review. Kept for ``HOSTED_S``.
  When gh is missing, not signed in, or the origin is not GitHub, no card is made and ``unread`` says why: not
  measured, never 0.
- **Rihma's proposals**: the first ``PROPOSALS`` fixes Rihma ranks for the project (kernel/fixes_hub.py) as Backlog
  cards marked ``suggested``. They are always said as proposals and never merged into the project's own work.

Reading writes nothing.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel.project_scan import _card
from kernel.scan_activity import DAYS

COMMITS = 20
HOSTED_S = 600
PROPOSALS = 5
KINDS = ("commit", "hosted_issue", "hosted_pr", "rihma_proposal")
WORDS = {"commit": "a commit in its git history", "hosted_issue": "an open issue where its code is hosted",
         "hosted_pr": "an open pull request where its code is hosted",
         "rihma_proposal": "Rihma's proposal (not the project's own work)"}
DOING = ("in-progress", "in progress", "doing", "wip")
_CODE = re.compile(r"\b[A-Z][A-Z0-9]{0,9}-\d{1,6}\b")
_kept: dict[Any, tuple[float, Any]] = {}


def _gh(argv: list[str]) -> tuple[int, str]:
    from kernel import signal_adapters

    return signal_adapters._gh(argv)


RUNNER: dict[str, Callable[[list[str]], tuple[int, str]]] = {"gh": _gh}   # a test puts a fake gh here


def _named(card: dict[str, Any], kind: str, said: str | None = None) -> dict[str, Any]:
    card["source"]["said"] = said or WORDS[kind]
    return card


# -- commits ---------------------------------------------------------------------------------------------------

def _log(path: str) -> list[dict[str, str]]:
    from kernel.material_git import git

    head = (git(path, "rev-parse", "HEAD", timeout=20) or "").strip()
    if not head:
        return []
    key = ("log", path, head)
    if key in _kept:
        return list(_kept[key][1])
    out = git(path, "log", f"--since={DAYS} days ago", "--no-merges", "-n", "60",
              "--format=%H%x1f%h%x1f%s%x1f%an%x1f%aI", timeout=30) or ""
    rows = []
    for line in out.splitlines():
        bits = line.split("\x1f")
        if len(bits) == 5:
            rows.append(dict(zip(("sha", "short", "subject", "author", "at"), bits, strict=True)))
    _kept[key] = (time.monotonic(), rows)
    return rows


def _git_roots(doc: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in doc.get("roots") or [] if r.get("kind") == "git" and r.get("here") and r.get("path")
            and Path(str(r["path"])).is_dir()]


def commits(doc: dict[str, Any], cards: list[dict[str, Any]], now: dt.datetime
            ) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """The commit cards, and the commits attached to existing cards by the code their subject names."""
    by_code = {str(c.get("code") or "").upper(): c["id"] for c in cards if c.get("code")}
    made: list[dict[str, Any]] = []
    attached: dict[str, list[dict[str, Any]]] = {}
    for root in _git_roots(doc):
        for row in _log(str(root["path"])):
            ref = {"sha": row["short"], "subject": row["subject"][:200], "author": row["author"], "at": row["at"],
                   "part": root.get("label")}
            hit = next((by_code[c] for c in _CODE.findall(row["subject"].upper()) if c in by_code), None)
            if hit:
                attached.setdefault(hit, []).append(ref)
                continue
            made.append(_named(_card("commit", row["subject"] or row["short"], "done", root=str(root.get("label")),
                                     at=row["at"], now=now, code=row["short"], author=row["author"],
                                     status="committed", sha=row["sha"]), "commit"))
    made.sort(key=lambda c: str(c.get("at") or ""), reverse=True)
    return made[:COMMITS], attached


# -- hosted issues and pull requests -----------------------------------------------------------------------------

def _hosted_column(row: dict[str, Any]) -> str:
    labels = {str((x or {}).get("name") or "").lower() for x in row.get("labels") or [] if isinstance(x, dict)}
    return "in_progress" if row.get("assignees") or labels & set(DOING) else "backlog"


def _gh_list(what: str, slug: str) -> tuple[list[dict[str, Any]] | None, str | None]:
    code, out = RUNNER["gh"](["gh", what, "list", "--repo", slug, "--state", "open", "--limit", "50", "--json",
                              "number,title,labels,assignees,updatedAt,url"])
    if code != 0:
        return None, (f"gh could not read {slug}'s {what}s: {out.strip()[:200]}. Sign in with gh auth login on this "
                      "computer" if code != 127 else f"{out.strip()[:200]}: install gh, then gh auth login")
    try:
        rows = json.loads(out or "[]")
    except json.JSONDecodeError:
        return None, f"gh answered something that is not a list of {what}s"
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else [], None


def _hosted_card(kind: str, row: dict[str, Any], slug: str, now: dt.datetime) -> dict[str, Any]:
    owners = [str((a or {}).get("login") or "") for a in row.get("assignees") or [] if isinstance(a, dict)]
    col = "review" if kind == "hosted_pr" else _hosted_column(row)
    return _named(_card(kind, str(row.get("title") or f"#{row.get('number')}"), col, root="main",
                        at=row.get("updatedAt"), now=now,
                        code=f"#{row.get('number')}", url=row.get("url"), owner=", ".join(x for x in owners if x),
                        status="open " + ("pull request" if kind == "hosted_pr" else "issue"), repo=slug), kind)


def hosted(project: Any, now: dt.datetime) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """The open issues and pull requests where the code is hosted, or why they are not read."""
    from kernel import project_origin

    try:
        repo = project_origin.github_repo(project)
    except (OSError, ValueError, KeyError) as exc:
        return [], [{"source": "hosted", "why": f"its origin could not be read ({type(exc).__name__})"}]
    slug = repo.get("slug")
    if not slug:
        return [], [{"source": "hosted", "why": f"hosted issues and pull requests are not read: {repo.get('why')}"}]
    key = ("hosted", slug)
    hit = _kept.get(key)
    if hit is None or time.monotonic() - hit[0] > HOSTED_S:
        issues, why_i = _gh_list("issue", slug)
        prs, why_p = _gh_list("pr", slug)
        hit = (time.monotonic(), (issues, prs, [w for w in (why_i, why_p) if w]))
        _kept[key] = hit
    issues, prs, whys = hit[1]
    cards = [_hosted_card("hosted_issue", r, slug, now) for r in issues or []]
    cards += [_hosted_card("hosted_pr", r, slug, now) for r in prs or []]
    return cards, [{"source": "hosted", "why": w} for w in dict.fromkeys(whys)]


# -- Rihma's proposals ------------------------------------------------------------------------------------------

def proposals(project: Any, now: dt.datetime) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Rihma's first ranked fixes for the project as suggested Backlog cards."""
    from kernel import fixes_hub

    try:
        rows = fixes_hub.suggest(project.factory, project, limit=PROPOSALS)
    except Exception as exc:  # noqa: BLE001 - a provider's failure is said, never a broken Board
        return [], [{"source": "proposals", "why": f"Rihma's proposals could not be read ({type(exc).__name__})"}]
    out = []
    for f in rows:
        fix = {k: f.get(k) for k in ("id", "title", "op", "critical", "writes", "area", "impact", "priority")}
        out.append(_named(_card("rihma_proposal", str(f.get("title") or f.get("id")), "backlog", root="main",
                                now=now, code=str(f.get("priority") or ""), suggested=True, fix=fix,
                                impact=f.get("impact"), status="proposed by Rihma"), "rihma_proposal"))
    return out, []


def cards(project: Any, doc: dict[str, Any], scanned: list[dict[str, Any]], now: dt.datetime) -> dict[str, Any]:
    """The extra cards, the scanned cards with the commits that name them, and what could not be read."""
    made, attached = commits(doc, scanned, now)
    seen = {str(c.get("code") or "").upper() for c in scanned if c.get("code")}
    host, unread = hosted(project, now)
    host = [c for c in host if c["code"].upper() not in seen]
    rihma, why = proposals(project, now)
    withc = [c | {"commits": attached[c["id"]][:10]} if c.get("id") in attached else c for c in scanned]
    return {"cards": withc, "extra": made + host + rihma, "unread": unread + why}


def clear_cache() -> None:
    _kept.clear()


__all__ = ["COMMITS", "KINDS", "RUNNER", "WORDS", "cards", "clear_cache", "commits", "hosted", "proposals"]
