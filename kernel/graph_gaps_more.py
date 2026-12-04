"""Two more facts of what is missing from a project's knowledge (FR-GRV2-AC-10; kernel/graph_gaps.py's rules).

- ``untested(found)``: the open requirements none of whose criteria a test or a holdout checks (the graph's
  ``untested`` issue), by short id (R-4) with their node, in id order. The rule ``untested`` asks a coding agent for
  their tests, one request per project naming them all (never one per requirement), and places a dashed "Missing:
  a test for R-4" beside each of the first twelve. ``asked(project, ids)`` is that request while it waits in the
  channel for a coding agent: the rule then offers no fix (the placeholders stay, saying when it was asked), so a
  second Apply never posts the same request again;
- ``sources_detected(project, mapped)``: for an adopted or attached project with none of its own sources mapped,
  what detection finds in its repository (kernel/native_sources.py ``proposals``: rule files, findings, task lists,
  test results, test roots). Detection reads the repository, so the answer is kept per project with the mark of what
  it was read from (kernel/kept_answers.py): a graph read does not walk the repository again until the project or
  its code changes. None when it could not be measured (no repository, git failing): the rule then never fires.
  The rule ``sources_unmapped`` proposes mapping the first one found (``map_source``).

Reading only.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import kept_answers

SHORT = re.compile(r"^([A-Z][A-Z0-9]*-\d+)")
MAX_GHOSTS = 12
MAX_NAMED = 20
ASK_HEAD = "Write tests for the criteria of "
_DETECTED = kept_answers.Kept("graph sources detected", size=256)


def _order(short: str) -> tuple[str, int]:
    head, _, num = short.partition("-")
    return head, int(num) if num.isdigit() else 0


def untested(found: dict[str, Any]) -> list[tuple[str, str]]:
    """(short id, node id) of each open requirement with no test, in id order."""
    out: dict[str, str] = {}
    for nid, n in found["nodes"].items():
        if n.get("kind") != "requirement" or n.get("state") != "open" or "untested" not in (n.get("issues") or []):
            continue
        got = SHORT.match(str(n.get("short") or n.get("node") or nid))
        short = got.group(1) if got else str(n.get("short") or nid)
        out.setdefault(short, nid)
    return sorted(out.items(), key=lambda kv: _order(kv[0]))


def ask_text(ids: list[str]) -> str:
    """The one request to a coding agent for a project's missing tests, put to whichever coding agent reads the
    channel next (kernel/channel_consult.py ``ANY``): a question waiting for it, shown when its session starts."""
    from kernel.channel_consult import ANY

    named = ", ".join(ids[:MAX_NAMED]) + (f" and {len(ids) - MAX_NAMED} more" if len(ids) > MAX_NAMED else "")
    n = len(ids)
    return (f"@{ANY} {ASK_HEAD}{named} ({n} open requirement{'s have' if n != 1 else ' has'} "
            "no test). Name each test after the criterion it checks, so Rihmasto can trace it.")


_NAMED = re.compile(r"^(.*?)(?: and (\d+) more)? \((\d+) open requirement")


def asked(project: Any, ids: list[str]) -> dict[str, Any] | None:
    """The request for these requirements' tests that waits in the channel for a coding agent (kernel/channel_consult.py
    ``waiting``): one that names every requirement of ``ids`` (beyond the first twenty, its count holds them), else
    None. While it waits the rule ``untested`` is not offered again: one request, never one per Apply."""
    from kernel.channel_consult import ANY, waiting

    head = f"@{ANY} {ASK_HEAD}"
    for ask in reversed(waiting(project)):
        text = str(ask.get("text") or "")
        got = _NAMED.match(text[len(head):]) if text.startswith(head) else None
        if not got:
            continue
        named = {x.strip() for x in got.group(1).split(",")}
        if set(ids[:MAX_NAMED]) <= named and len(ids) <= int(got.group(3)):
            return ask
    return None


def untested_facts(project: Any, found: dict[str, Any]) -> dict[str, Any]:
    """The open requirements with no test, by short id, and when the request for their tests was put to a coding
    agent while it still waits (None when it was not, or was answered)."""
    ids = [short for short, _ in untested(found)]
    waiting = asked(project, ids) if ids else None
    return {"untested_ids": ids, "untested_asked": (waiting or {}).get("at")}


def _detect(project: Any) -> list[dict[str, Any]]:
    from kernel import native_sources

    got = native_sources.proposals(project)
    return [{"key": p["key"], "kind": p.get("kind"), "label": str(p.get("label") or p.get("kind") or p["key"])}
            for p in got.get("proposals") or [] if p.get("key")]


def sources_detected(project: Any, mapped: int) -> list[dict[str, Any]] | None:
    """What detection finds to map in an adopted project with none mapped; [] when nothing applies, None when it
    could not be measured."""
    from kernel import native_sources

    if mapped or not native_sources.applies(project):
        return []
    key = (str(project.factory.home), project.pid)
    try:
        return list(_DETECTED.get(key, kept_answers.project_mark(project), lambda: _detect(project)).value)
    except Exception:   # noqa: BLE001 - detection that fails is not measured: the rule never fires on it
        return None


def labels(found: list[dict[str, Any]]) -> str:
    """The sources found, in a few words."""
    words = list(dict.fromkeys(f["label"] for f in found))
    return ", ".join(words[:3]) + (f" and {len(words) - 3} more" if len(words) > 3 else "")


__all__ = ["MAX_GHOSTS", "ask_text", "asked", "labels", "sources_detected", "untested", "untested_facts"]
