"""FR-SET1-AC-10: every control the cockpit draws is on the map and classified.

tests/test_cockpit.py checks one direction (every control of the map is drawn); this checks the other: whatever
cockpit/static/*.js draws with a ``data-control`` (or hands a drawing helper as ``control: "x"``) is a control of
cockpit/ui_map.json, and kernel/parity.py says what it is: a read, or how Ask Rihma does the same, or a closed reason.
A control drawn tomorrow without its map entry and its class fails here."""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from cockpit.server import STATIC_DIR  # noqa: E402
from kernel import parity, parity_more  # noqa: E402
from kernel.assistant_rules import ui_map  # noqa: E402

DRAWN = (re.compile(r"""data-control(?:="|"\s*:\s*")([a-z0-9_]+)\""""), re.compile(r"""\bcontrol:\s*"([a-z0-9_]+)\""""))


def drawn() -> dict[str, str]:
    """Every control id the page's scripts draw, with the first file that draws it."""
    found: dict[str, str] = {}
    for path in sorted(STATIC_DIR.glob("*.js")):
        text = path.read_text(encoding="utf-8")
        for pattern in DRAWN:
            for cid in pattern.findall(text):
                found.setdefault(cid, path.name)
    return found


class DrawnTest(unittest.TestCase):
    def test_FR_SET1_AC_10_every_control_drawn_in_the_cockpit_is_on_the_map(self):
        on_map = {c["id"] for c in ui_map()["controls"]}
        found = drawn()
        self.assertGreater(len(found), 300, "the scripts were read")
        missing = sorted(f"{cid} ({where})" for cid, where in found.items() if cid not in on_map)
        self.assertEqual(missing, [], "add these to cockpit/ui_map.json with a label, where, does and synonyms")

    def test_FR_SET1_AC_10_every_drawn_control_is_classified_a_read_or_its_chat_path(self):
        found = drawn()
        unclassified = sorted(c for c in found if c not in parity.READS and c not in parity.CHAT)
        self.assertEqual(unclassified, [], "classify them in kernel/parity_more.py (DRAWN_READS or CHAT_MORE)")

    def test_FR_SET1_AC_10_the_nineteen_controls_drawn_without_a_map_entry_now_have_one_with_words(self):
        controls = {c["id"]: c for c in ui_map()["controls"]}
        added = set(parity_more.DRAWN_READS) | {"scan_as_material", "np_start", "allow_folder_add",
                                                "allow_folder_remove", "allow_root_yes", "pick_allow", "allow_root"}
        for cid in sorted(added):
            self.assertIn(cid, controls, cid)
            c = controls[cid]
            self.assertTrue(c["label"] and c["where"] and c["does"], cid)
            self.assertTrue(c.get("synonyms"), f"{cid}: Ask Rihma finds it by its words")
        for cid in parity_more.DRAWN_READS:
            self.assertNotIn(cid, parity.CHAT, f"{cid} is a read: it changes nothing")


if __name__ == "__main__":
    unittest.main()
