"""The pull requests the scan read, put on the Board's cards by the item codes they carry (FR-STA1-AC-21).

kernel/pr_links.py reads a folder's pull requests with their codes (from the branch and the title); ``attach``
gives every card whose code a pull request carries ``prs: [{number, state, url, title}]`` (open ones first), and
``linked`` says how many pull requests were read and how many cards they reached. Reading writes nothing.
"""

from __future__ import annotations

from typing import Any

ORDER = {"open": 0, "draft": 0, "merged": 1, "closed": 2}


def by_code(prs: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for pr in prs or []:
        for code in pr.get("codes") or []:
            row = {k: pr.get(k) for k in ("number", "state", "url", "title", "branch")}
            out.setdefault(str(code).upper(), []).append(row)
    for rows in out.values():
        rows.sort(key=lambda r: (ORDER.get(str(r.get("state")), 3), -int(r.get("number") or 0)))
    return out


def attach(cards: list[dict[str, Any]], prs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The cards, each whose code a pull request carries with ``prs`` (at most 4)."""
    codes = by_code(prs)
    if not codes:
        return cards
    return [c | {"prs": codes[str(c.get("code") or "").upper()][:4]} if str(c.get("code") or "").upper() in codes
            else c for c in cards]


def linked(cards: list[dict[str, Any]], prs: list[dict[str, Any]]) -> dict[str, int]:
    """``{read, linked_cards}``: the pull requests read and the cards they reached."""
    return {"read": len(prs or []), "linked_cards": sum(1 for c in cards if c.get("prs"))}


__all__ = ["attach", "by_code", "linked"]
