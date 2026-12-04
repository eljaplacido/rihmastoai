"""Merge two versions of cockpit/ui_map.json by id: the union of views and controls, in order (C24).

Used when parallel branches each added views and controls to the cockpit's map. Each side's entries keep their
order; an entry only theirs has is placed right after the entry it follows on their side (or at the end when that
one is not in ours). An id both sides hold with the same text is kept once. An id both sides hold with different
text is refused, unless a common base is given and only one side changed it: then that side's text wins. An id
defined twice within one file is refused too. The output keeps the file's own layout (one entry per line).

    python tools/merge_ui_map.py OURS.json THEIRS.json [--base BASE.json] > cockpit/ui_map.json

Exit codes: 0 merged (what was added or taken is reported on stderr), 1 refused (each conflict named), 2 usage.
"""

from __future__ import annotations

import json
import sys
from typing import Any

SECTIONS = ("views", "controls")


class MergeRefused(ValueError):
    """Entries the merge cannot settle by itself, each named."""


def _by_id(entries: list[dict[str, Any]], where: str) -> dict[str, dict[str, Any]]:
    seen: dict[str, dict[str, Any]] = {}
    twice = []
    for e in entries:
        if e["id"] in seen:
            twice.append(e["id"])
        seen[e["id"]] = e
    if twice:
        raise MergeRefused(f"{where}: defined twice in one file: {', '.join(sorted(set(twice)))}")
    return seen


def _settle(key: str, mine: dict[str, Any], theirs: dict[str, Any], base: dict[str, Any] | None,
            notes: list[str]) -> dict[str, Any] | None:
    """The entry to keep when both sides hold ``key``; None when it cannot be settled."""
    if mine == theirs:
        return mine
    if base is not None and base == mine:
        notes.append(f"{key}: theirs changed it")
        return theirs
    if base is not None and base == theirs:
        return mine
    return None


def merge_section(ours: list[dict[str, Any]], theirs: list[dict[str, Any]], base: list[dict[str, Any]] | None,
                  name: str, notes: list[str]) -> list[dict[str, Any]]:
    mine, other = _by_id(ours, f"ours {name}"), _by_id(theirs, f"theirs {name}")
    before = _by_id(base or [], f"base {name}") if base is not None else None
    order = [e["id"] for e in ours]
    kept = dict(mine)
    conflicts = []
    previous: str | None = None
    for e in theirs:
        key = e["id"]
        if key in kept:
            got = _settle(f"{name} {key}", kept[key], e, (before or {}).get(key) if before is not None else None, notes)
            if got is None:
                conflicts.append(key)
            else:
                kept[key] = got
        else:
            order.insert(order.index(previous) + 1 if previous in order else len(order), key)
            kept[key] = e
            notes.append(f"{name} {key} added")
        previous = key
    if conflicts:
        raise MergeRefused(f"{name}: both sides define these with different text: {', '.join(conflicts)}")
    assert set(other) <= set(kept)
    return [kept[k] for k in order]


def merge(ours: dict[str, Any], theirs: dict[str, Any], base: dict[str, Any] | None = None
          ) -> tuple[dict[str, Any], list[str]]:
    notes: list[str] = []
    out = dict(ours)
    problems = []
    for name in SECTIONS:
        try:
            out[name] = merge_section(ours.get(name) or [], theirs.get(name) or [],
                                      (base.get(name) or []) if base is not None else None, name, notes)
        except MergeRefused as exc:
            problems.append(str(exc))
    if problems:
        raise MergeRefused("; ".join(problems))
    return out, notes


def dump(doc: dict[str, Any]) -> str:
    """The map in its own layout: the comment, then each section with one entry per line."""
    lines = ["{"]
    keys = list(doc)
    for i, key in enumerate(keys):
        end = "," if i < len(keys) - 1 else ""
        value = doc[key]
        if key in SECTIONS and isinstance(value, list):
            lines.append(f"  {json.dumps(key)}: [")
            lines += [f"    {json.dumps(e, ensure_ascii=False)}" + ("," if j < len(value) - 1 else "")
                      for j, e in enumerate(value)]
            lines.append(f"  ]{end}")
        else:
            lines.append(f"  {json.dumps(key)}: {json.dumps(value, ensure_ascii=False)}{end}")
    return "\n".join(lines) + "\n}\n"


def _load(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    base = None
    if "--base" in args:
        i = args.index("--base")
        if i + 1 >= len(args):
            print(__doc__, file=sys.stderr)
            return 2
        base = _load(args[i + 1])
        del args[i:i + 2]
    if len(args) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        out, notes = merge(_load(args[0]), _load(args[1]), base)
    except MergeRefused as exc:
        print(f"merge_ui_map: refused: {exc}", file=sys.stderr)
        return 1
    for note in notes:
        print(note, file=sys.stderr)
    sys.stdout.buffer.write(dump(out).encode("utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
