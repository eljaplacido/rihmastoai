"""The nature-inspired features explained (FR-NAT1): each organism Rihmasto's design borrows a mechanism from, in
English and Finnish, the mechanism, and where it lives now (a view of the cockpit's map and a module that exists) or
the open item it waits on; the cockpit reads it from GET /api/organisms and Ask Rihma answers in the question's
language with a Take me there per organism."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from cockpit.about_routes import ROUTES, AboutRoutes  # noqa: E402
from kernel import organisms, organisms_chat  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.assistant_rules import ui_map  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class TableTest(unittest.TestCase):
    def test_FR_NAT1_AC_1_every_organism_says_its_mechanism_and_where_it_lives_or_waits_in_both_languages(self):
        views = {v["id"] for v in ui_map()["views"]}
        en, fi = organisms.rows("en"), organisms.rows("fi")
        self.assertEqual([r["key"] for r in en], [r["key"] for r in fi])
        self.assertGreaterEqual(len(en), 8)
        for a, b in zip(en, fi):
            self.assertIn(a["view"], views, a["key"])                     # each has its Take me there
            self.assertTrue((ROOT / a["module"]).exists(), a["module"])  # and names a module that exists
            self.assertNotEqual(a["mechanism"], b["mechanism"])           # said in each language
            self.assertEqual((a["name"], b["name"]), (a["en"], a["fi"]))
            if a["status"] != organisms.BUILT:
                self.assertTrue(a["open"], a["key"])                      # honest: the open item is named
        self.assertIn("mycelium", [r["en"] for r in en])
        self.assertIn("sienirihmasto", [r["fi"] for r in fi])
        self.assertIn(("GET", r"/api/organisms", "get_organisms"), ROUTES)

    def test_FR_NAT1_AC_1_the_route_reads_in_english_or_finnish(self):
        class Fake(AboutRoutes):
            factory = None

        st, out = Fake().get_organisms(query={"lang": "fi"})
        self.assertEqual((st, out["lang"]), (200, "fi"))
        self.assertIn("rakennettu", out["line"])
        st, out = Fake().get_organisms(query={})
        self.assertEqual(out["lang"], "en")
        self.assertEqual(out["guide"], "docs/guides/nature-inspired.md")
        self.assertTrue((ROOT / out["guide"]).exists())


class ChatTest(FactoryTestCase):
    def test_FR_NAT1_AC_2_ask_rihma_explains_them_in_the_questions_language_with_take_me_there(self):
        en = organisms_chat.answer(self.factory, "explain the nature-inspired features", None, "developer")
        self.assertIn("slime-mould trail", en["answer"])
        self.assertIn("not built yet", en["answer"])
        self.assertTrue(all(p["action"] == "open" for p in en["propose"]))
        self.assertTrue(en["propose"])
        fi = organisms_chat.answer(self.factory, "mitkä eliöt inspiroivat Rihmastoa?", None, "developer")
        self.assertIn("luonnosta inspiroituneet", fi["answer"])
        self.assertIn("sienirihmasto", fi["answer"])
        one = organisms_chat.answer(self.factory, "what is the slime-mould trail?", None, "developer")
        self.assertIsNotNone(one)
        self.assertTrue(one["answer"].split(": ", 1)[1].startswith("slime-mould trail"))
        asked_one = ask(self.factory, "what is the slime-mould trail?", persona="developer")
        self.assertTrue(asked_one["answer"].split(": ", 1)[1].startswith("slime-mould trail"))
        self.assertEqual(asked_one.get("by"), "rule")
        fi_one = ask(self.factory, "mikä on limasienen jälki?", persona="developer")
        self.assertTrue(fi_one["answer"].split(": ", 1)[1].startswith("limasienen jälki"))
        self.assertIsNone(organisms_chat.answer(self.factory, "what needs me on the mycelium map?", None, "developer"))
        self.assertIsNone(organisms_chat.answer(self.factory, "what failed today?", None, "developer"))
        asked = ask(self.factory, "which organisms inspired Rihmasto?", persona="developer")   # first, by rule
        self.assertIn("mycelium", asked["answer"])
        self.assertEqual(asked.get("by"), "rule")


if __name__ == "__main__":
    unittest.main()
