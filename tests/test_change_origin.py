"""FR-SIG1-AC-17 (M-249): a change made from a Square theme says where it came from (kernel/change_origin.py,
cockpit/static/change_origin.js, docs/guides/square-and-signals.md)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from signal_act_fixture import NOTES, WHO, SquareBase  # noqa: E402

from kernel import change_origin, signal_themes  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.canon import Canon  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class OriginTest(SquareBase):
    def setUp(self) -> None:
        super().setUp()
        self.connect()
        self.connect(NOTES)

    def test_FR_SIG1_AC_17_a_change_made_from_a_theme_says_where_it_came_from(self):
        made = signal_themes.to_change(self.factory, self.game, "area:boats", **WHO)
        card = Canon(self.game).get_card(made["card"])
        got = change_origin.origin(card, self.game.pid)
        self.assertEqual((got["theme"], got["count"]), ("area:boats", made["signals"]))
        self.assertTrue(got["said"].startswith(f"From the Square theme \u201c{made['label']}\u201d"))
        self.assertIn(f"project={self.game.pid}", got["route"])
        out = ask(self.factory, f"Where did {made['card']} come from?", persona="product_owner",
                  project_id=self.game.pid)
        self.assertIn(got["said"], out["answer"])
        self.assertEqual(out["navigate"]["route"], got["route"])
        self.assertIsNone(change_origin.origin({"payload": {"person": "Aino"}}, self.game.pid))
        js = (ROOT / "cockpit/static/change_origin.js").read_text(encoding="utf-8")
        self.assertIn("pl.theme_label", js)
        self.assertIn("originLine(pid, c)", (ROOT / "cockpit/static/project.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
