"""How clear each view is (FR-CLR1): the seven criteria of kernel/view_rubric.py, per view, worst first.

    python tools/view_rubric.py                  the table: score, view, what it misses and the one next step
    python tools/view_rubric.py --view checks    one view
    python tools/view_rubric.py --json           the rows as JSON

Reads files only; nothing is written. Exit 0 always: the rubric says, the tests hold the floor
(tests/test_view_rubric.py).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kernel import view_rubric  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="how clear each view is, by seven criteria")
    ap.add_argument("--view", default=None, help="one view, by id or label")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    rows = view_rubric.score(a.view)
    if a.json:
        print(json.dumps([r | {"fix": view_rubric.fix(r)} for r in rows], indent=2))
        return 0
    for r in rows:
        miss = ", ".join(f"{k} {view_rubric.CRITERIA[k]}" for k in r["missing"]) or "meets all seven"
        print(f"{r['score']}/7  {r['label']} ({r['view']}): {miss}")
        if r["missing"]:
            print(f"      next: {view_rubric.fix(r)}")
    if not rows:
        print(f"No view is named {a.view!r}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
