"""Every in-cockpit link names a view that exists, and every icon a symbol that exists (FR-T1).

A link to a view the cockpit does not know falls back to the project's default view without a word: the
Visual map button once pointed at "mycelium" while the map is registered as "map", so it opened Overview.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "cockpit" / "static"


def _views(scripts: dict[str, str]) -> set[str]:
    core = scripts["core.js"]
    start = core.index("export const VIEWS = {")
    views = set(re.findall(r"^\s*(\w+):\s*\{", core[start:core.index("};", start)], re.M))
    for text in scripts.values():
        views |= set(re.findall(r'registerView\(\{\s*id:\s*"(\w+)"', text))
    return views


def _where(text: str, at: int) -> int:
    return text[:at].count("\n") + 1


class LinkTargetsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.scripts = {p.name: p.read_text(encoding="utf-8") for p in STATIC.glob("*.js")}

    def test_FR_T1_AC_19_every_project_link_names_a_view_the_cockpit_has(self) -> None:
        views = _views(self.scripts)
        self.assertIn("map", views)
        unknown = [f"{name}:{_where(text, m.start())} {m.group(1)}"
                   for name, text in sorted(self.scripts.items())
                   for m in re.finditer(r'\blink\([^,()]+,\s*"([\w-]+)"', text) if m.group(1) not in views]
        self.assertEqual(unknown, [], "links to views that do not exist (they open the default view instead)")

    def test_FR_T1_AC_19_every_icon_names_a_symbol_the_page_has(self) -> None:
        icons = set(re.findall(r'id="i-([\w-]+)"', (STATIC / "index.html").read_text(encoding="utf-8")))
        self.assertIn("graph", icons)
        unknown = [f"{name}:{_where(text, m.start())} {m.group(1)}"
                   for name, text in sorted(self.scripts.items())
                   for m in re.finditer(r'\bicon\("([\w-]+)"', text) if m.group(1) not in icons]
        self.assertEqual(unknown, [], "icons with no symbol (they draw nothing)")


if __name__ == "__main__":
    unittest.main()
