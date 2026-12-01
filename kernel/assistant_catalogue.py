"""How Ask Rihma's catalogue names the cockpit's controls (kernel/assistant_rules.py ``catalogue_lists``).

Every assistant prompt starts with the catalogue, word for word, so it is said again in every question: the
controls are named by id under the view or page they are on, and a label only where the id does not say it.
Where each control is and what it does is given whole for the map entries that match the question
(kernel/assistant_rules.py ``hint``, FR-CTX1). Kept apart so new controls grow this line by a few characters
each, which leaves the Ask Rihma pack room under its ceiling (tests/test_context.py).
"""

from __future__ import annotations

from collections.abc import Collection

ANYWHERE = "anywhere"     # the group of controls that are on every page (the header, the side bar, the walk-through)


def control_groups(m: dict, hidden: Collection[str] = ()) -> dict[str, list[str]]:
    """The controls the catalogue names, grouped under the view (in a project) or page they are on, ANYWHERE for
    the ones on every page, in the map's order. A control is named by its id; its label follows in brackets only
    when it shares no word with the id or its view, since the id then does not say what the person sees (a label
    that repeats the id's words is left out). A control that only shows something is left out: the views and the
    matched hints cover it. ``m`` is the map as kernel/assistant_rules.py ``ui_map`` gives it, each control with
    its "view" and "page"."""
    from kernel.assistant_rules import words
    from kernel.parity import READS

    groups: dict[str, list[str]] = {}
    for c in m["controls"]:
        if c["id"] in hidden or c["id"] in READS:
            continue
        where = c.get("view") or c.get("page") or ANYWHERE
        said = words(c["id"].replace("_", " ")) | words(where.replace("_", " "))
        groups.setdefault(where, []).append(c["id"] if words(c["label"]) & said else f"{c['id']} ({c['label']})")
    return groups


def controls_line(m: dict, hidden: Collection[str] = ()) -> str:
    """The catalogue's controls part: one line per view or page, its controls by id (``control_groups``)."""
    return "\n".join(f"- {where}: {', '.join(names)}" for where, names in control_groups(m, hidden).items())
