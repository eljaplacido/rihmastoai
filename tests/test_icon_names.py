"""Every icon the cockpit names draws a symbol the page has (FR-T1-AC-19), including the icons given as options.

tests/test_ui_links.py checks the literal ``icon("x")`` calls. An icon is also named as an option of a button, a drawer
or a card (``{ icon: "x" }``), as a value in a ``..._ICON`` or ``..._ICONS`` map, and as the second argument of
``chip(tone, "x")``: a name with no ``<symbol id="i-x">`` in cockpit/static/index.html draws nothing. This test is
static (it reads the files, never a browser), so builders run it with the kernel tests.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "cockpit" / "static"
# ``icon: "x"`` in an object literal (never ``icon: x ? "a" : "b"``, whose names the maps or chips carry)
AS_OPTION = re.compile(r"""\bicon\s*:\s*"([\w-]+)\"""")
# ``const SRC_ICON = { a: "x", b: "y" }`` and ``const KIND_ICONS = {...}``
ICON_MAP = re.compile(r"""\bconst\s+[A-Z_]*ICONS?\s*=\s*\{([^{}]*)\}""")
MAP_VALUE = re.compile(r""":\s*"([\w-]*)\"""")
# ``chip(tone, "x"`` with a literal second argument
AS_CHIP = re.compile(r"""\bchip\(\s*[^,()]+,\s*"([\w-]+)\"""")


def symbols() -> set[str]:
    return set(re.findall(r'id="i-([\w-]+)"', (STATIC / "index.html").read_text(encoding="utf-8")))


def _line(text: str, at: int) -> int:
    return text[:at].count("\n") + 1


def named(text: str) -> list[tuple[int, str]]:
    """Each icon name the script gives as an option, in an icon map or to a chip, with its line."""
    out = [(_line(text, m.start()), m.group(1)) for m in AS_OPTION.finditer(text)]
    out += [(_line(text, m.start()), m.group(1)) for m in AS_CHIP.finditer(text)]
    for block in ICON_MAP.finditer(text):
        out += [(_line(text, block.start(1) + v.start()), v.group(1)) for v in MAP_VALUE.finditer(block.group(1))
                if v.group(1)]
    return out


class IconNamesTest(unittest.TestCase):
    def test_FR_T1_AC_19_icons_given_as_options_and_in_icon_maps_name_a_symbol(self) -> None:
        have = symbols()
        self.assertIn("graph", have)
        unknown = sorted(f"{p.name}:{line} {name}" for p in STATIC.glob("*.js")
                         for line, name in named(p.read_text(encoding="utf-8")) if name not in have)
        self.assertEqual(unknown, [], "icons with no symbol in index.html (they draw nothing)")

    def test_FR_T1_AC_19_the_reader_finds_an_option_a_map_value_and_a_chip(self) -> None:
        """The reader is read, not trusted: each of the three forms is found."""
        text = 'x({ icon: "nope-a" });\nconst A_ICON = { k: "nope-b", none: "" };\nchip("warning", "nope-c");'
        self.assertEqual(sorted(n for _, n in named(text)), ["nope-a", "nope-b", "nope-c"])


if __name__ == "__main__":
    unittest.main()
