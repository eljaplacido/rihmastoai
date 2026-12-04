"""Which project needs attention first (FR-STA1-AC-15, AC-16; M-239): ranked by real problems with reasons and the
first next step, fine projects counted not listed, not measured never called failing, and Ask Rihma's answers and
the scan batch proposed signed once. Reading writes nothing.

Chat ops depending on unbuilt items (accept/dismiss_scan_proposal: M-235, set_expectation: M-232,
add_destination: M-234) are left to those items."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import attention, attention_chat, incidents, project_origin  # noqa: E402


def ledger_size(project):
    return len(project.ledger().of_kind())


class AttentionTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        project_origin.clear_cache()
        self.addCleanup(project_origin.clear_cache)
        self.shop = self.new(title="Shop")
        src = self.tmp / "shop-src"
        src.mkdir()
        (src / "app.py").write_text("print('ok')\n", encoding="utf-8")
        self.shop.write("adopted.json", {"source": str(src), "source_kind": "folder"})
        self.quiet = self.new(title="Quiet notes")
        incidents.open_incident(self.factory, kind="product_not_running", where="api", message="the order page fails",
                                project=self.shop.pid)

    def test_FR_STA1_AC_15_projects_ranked_by_real_problems_with_reasons_and_next_step(self):
        before = ledger_size(self.shop)
        got = attention.needs_attention(self.factory, "operations")
        self.assertEqual(got["rows"][0]["project"], self.shop.pid, got["rows"])
        first = got["rows"][0]
        self.assertTrue(any("Incident" in r for r in first["reasons"]), first["reasons"])
        self.assertLessEqual(len(first["reasons"]), attention.MAX_REASONS)
        self.assertTrue(first["next"]["route"].startswith("#/p/"), first["next"])
        self.assertIn("Shop first", got["line"])
        for row in got["rows"]:     # an area not measured is never a reason: only failing or needs a look
            for i in row["items"]:
                if i["kind"] == "area":
                    self.assertRegex(i["said"], r"is failing|needs a look")
        self.assertEqual(ledger_size(self.shop), before, "reading writes nothing")

    def test_FR_STA1_AC_15_a_project_without_problems_is_counted_as_fine(self):
        got = attention.needs_attention(self.factory, "developer")
        listed = {r["project"] for r in got["rows"]}
        self.assertEqual(got["fine"] + len(listed), 2)
        for r in got["rows"]:
            if r["project"] == self.quiet.pid:
                self.assertTrue(all(i["kind"] in ("scan", "area", "sync") for i in r["items"]), r)

    def test_FR_STA1_AC_15_inside_one_project_its_problems_in_order(self):
        got = attention.needs_attention(self.factory, "operations", self.shop)
        self.assertEqual(got["project"], self.shop.pid)
        items = got["rows"][0]["items"]
        self.assertEqual(items, sorted(items, key=lambda r: -r["weight"]))
        self.assertIn("need attention in Shop", got["line"])

    def test_FR_STA1_AC_16_ask_rihma_ranks_and_proposes_the_next_step(self):
        got = attention_chat.answer(self.factory, "Which project is most at risk?", None, "operations")
        self.assertEqual(got["by"], "rule")
        self.assertEqual(got["navigate"]["control"], "project_attention")
        self.assertIn("1. Shop", got["answer"])
        self.assertTrue(got["propose"])
        fi = attention_chat.answer(self.factory, "mikä projekti tarvitsee huomiota?", None, "operations")
        self.assertIsNotNone(fi)
        here = attention_chat.answer(self.factory, "what needs attention here?", self.shop, "operations")
        self.assertIn("Shop", here["answer"])
        self.assertIsNone(attention_chat.answer(self.factory, "which project needs attention first?", None, "it"),
                          "the portfolio keeps its own words")

    def test_FR_STA1_AC_16_scan_the_stale_projects_is_one_signed_batch(self):
        self.assertIn(self.shop.pid, attention.needs_attention(self.factory, "it")["stale"])
        got = attention_chat.answer(self.factory, "scan the stale projects", None, "it")
        acts = [p for p in got["propose"] if p.get("action") == "act"]
        self.assertEqual(len(acts), 1, got)
        self.assertEqual(acts[0]["args"]["op"], "apply_fixes")
        self.assertEqual(acts[0]["args"]["fixes"], ["status.scan"])
        self.assertIn(self.shop.pid, acts[0]["args"]["projects"])

    def test_FR_STA1_AC_16_the_chain_answers_by_rule(self):
        from kernel import assistant

        for q in ("which project needs me most?", "which project needs attention?", "which projects need attention?"):
            got = assistant.ask(self.factory, q, persona="operations")
            self.assertEqual(got.get("matches"), ["project_attention"], (q, got.get("answer")))
            self.assertIn("Shop", got["answer"])

    def test_FR_STA1_AC_16_what_should_i_fix_first_on_named_project(self):
        from kernel import assistant

        other_src = self.tmp / "quiet-src"
        other_src.mkdir()
        (other_src / "readme.md").write_text("# Quiet\n", encoding="utf-8")
        self.quiet.write("adopted.json", {"source": str(other_src), "source_kind": "folder"})
        got = assistant.ask(self.factory, "what should I fix first on Shop?", persona="it")
        self.assertEqual(got.get("by"), "rule", got)
        self.assertIn("Shop", got["answer"])
        self.assertTrue(got.get("fixes"), got)
        for row in got["fixes"]:
            self.assertEqual(row["projects"], [self.shop.pid], row)


if __name__ == "__main__":
    unittest.main()
