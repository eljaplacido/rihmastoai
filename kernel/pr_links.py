"""A folder's pull requests, linked to the Board's cards by the item codes they carry (FR-STA1-AC-21).

The scan reads a git folder's GitHub repository (its ``origin`` remote, the address kernel/enforcement_pipeline.py
reads) with the person's own GitHub sign-in, through kernel/gh_run.py: one read, ``gh pr list --state all
--limit 50``, nothing written anywhere. Each pull request carries the item codes its branch (``s1-22-login``
carries S1-22) and its title (``S1-22: log in``) name, so kernel/board_prs.py puts it on those cards.

No GitHub remote gives ``None`` (there is nothing to read). gh not installed, not signed in, or no answer in time is
not measured, with the sign-in step (``enforcement_pipeline.SIGN_IN``) as why: never 0 pull requests.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from kernel.work_structures import CODE

REMOTE = re.compile(r"github\.com[:/]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?\Z")
BRANCH_CODE = re.compile(r"(?:^|/)([a-z][a-z0-9]{0,9}-\d{1,5})(?:[-_/]|$)")
LIMIT = 50
FIELDS = "number,title,state,headRefName,url,updatedAt"
TIMEOUT = 15


def slug_of(folder: Path | str) -> str | None:
    """The folder's GitHub repository (owner/name) from its origin remote, else None."""
    from kernel.material_git import git

    url = (git(Path(folder), "remote", "get-url", "origin", timeout=10) or "").strip()
    m = REMOTE.search(url)
    return m.group(1) if m else None


def codes(branch: str, title: str) -> list[str]:
    """The item codes a pull request carries: in its branch's name and in its title."""
    got = [m.group(1).upper() for m in BRANCH_CODE.finditer(str(branch or "").lower())]
    return sorted(set(got + CODE.findall(str(title or ""))))[:8]


def _safe_url(raw: Any) -> str:
    url = str(raw or "").strip()
    return url if url.lower().startswith(("https://", "http://")) else ""


def _row(pr: dict[str, Any]) -> dict[str, Any]:
    return {"number": pr.get("number"), "title": str(pr.get("title") or "")[:200],
            "state": str(pr.get("state") or "").lower(), "branch": str(pr.get("headRefName") or "")[:120],
            "url": _safe_url(pr.get("url")), "updated_at": pr.get("updatedAt"),
            "codes": codes(str(pr.get("headRefName") or ""), str(pr.get("title") or ""))}


def read(folder: Path | str, slug: str | None = None) -> dict[str, Any] | None:
    """``{measured, slug, prs, count}``, or ``{measured: False, why}``; None when the folder has no GitHub remote."""
    from kernel import enforcement_pipeline, gh_run

    slug = slug or slug_of(folder)
    if not slug:
        return None
    try:
        got = gh_run.run(["pr", "list", gh_run.repo_arg(slug), "--state", "all", "--limit", str(LIMIT), "--json",
                          FIELDS], timeout=TIMEOUT)
    except (gh_run.GhRefused, ValueError) as exc:
        return {"measured": False, "slug": slug, "why": str(exc)[:200]}
    if got["verdict"] != "ok":
        why = (got.get("err") or "").strip().splitlines()[-1:] if got["verdict"] == "failed" else [got["verdict"]]
        return {"measured": False, "slug": slug, "why": f"{enforcement_pipeline.SIGN_IN} ({(why or [''])[0][:160]})"}
    try:
        rows = json.loads(got["out"] or "[]")
    except ValueError:
        return {"measured": False, "slug": slug, "why": "gh answered something that is not a list of pull requests"}
    prs = [_row(r) for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
    return {"measured": True, "slug": slug, "prs": prs, "count": len(prs)}


__all__ = ["codes", "read", "slug_of"]
