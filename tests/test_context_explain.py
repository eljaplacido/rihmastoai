"""Plain sentences per persona on Context and Data (FR-DAT1-AC-9, kernel/context_explain.py).

Every card of a project's Context view and of the Data and context page starts with what it tells and what to do,
built from its own numbers, and why it matters for the persona reading it; an empty card says so and gives a step;
the routes carry the sentences for the persona asked; Ask Rihma answers "why does this matter for me" by rule.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402
from test_context import HELD, ContextCase  # noqa: E402

from kernel import context_audit, context_explain, context_map, context_packs  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.people import PERSONAS  # noqa: E402


def all_sentences(exs):
    return [s for ex in exs.values() for s in (ex["tells"], ex["do"], ex["why"])]


class WhyTableTest(unittest.TestCase):
    def test_FR_DAT1_AC_9_every_card_has_a_why_for_every_persona_and_never_says_compliant(self):
        table = context_explain.table()
        for card in context_explain.CARDS:
            self.assertIn(card, table, f"{card} has no row in kernel/context_why.json")
            for persona in PERSONAS:
                line = context_explain.why(card, persona)
                self.assertTrue(line.strip(), f"{card} has no why for {persona}")
                self.assertNotIn("compliant", line.lower())
            self.assertNotEqual(context_explain.why(card, "developer"), context_explain.why(card, "business_owner"))
            self.assertNotEqual(context_explain.why(card, "it"), context_explain.why(card, "business_owner"))
        # a persona the table does not name reads its lens family's line
        self.assertEqual(context_explain.why("cx-records", "stakeholder"),
                         context_explain.why("cx-records", "business_owner"))
        for row in table.values():
            for line in row.values():
                self.assertNotIn(HELD, line)
        # the reserved cards of what each agent knows, how fresh, how deep and across projects are in the table
        for card in ("cx-reach", "cx-lanes", "cx-depth", "data-coverage"):
            self.assertIn(card, table)


class CardsTest(ContextCase):
    def test_FR_DAT1_AC_9_each_card_tells_its_own_numbers_says_what_to_do_and_why_for_the_persona(self):
        m = context_map.context_map(self.factory, self.p)
        rows, _, _ = context_packs.rows(self.factory, self.p)
        audit = context_audit.audit(self.factory, self.p.pid, commands=False)
        exs = context_explain.cards(m, rows, audit, "developer")
        self.assertEqual(set(exs), set(context_explain.CONTEXT_CARDS))
        rec = m["records"]
        self.assertIn(f"{rec['decisions']['total']:,} decision", exs["cx-records"]["tells"])
        self.assertIn(f"{rec['questions'].get('open', 0):,} open question", exs["cx-records"]["tells"])
        self.assertIn(f"{m['spec']['requirements']:,} requirement", exs["cx-records"]["tells"])
        self.assertIn(f"{m['contract']['tasks']:,} task", exs["cx-records"]["tells"])
        built = sum(1 for r in rows if not r.get("unavailable"))
        self.assertIn(f"{built} of {len(rows)} pack", exs["cx-packs"]["tells"])
        self.assertIn(f"{len(m['freshness'])} record", exs["cx-fresh"]["tells"])
        self.assertIn(context_explain._kb(m["stores"]["bytes"]), exs["cx-kept"]["tells"])
        for card, ex in exs.items():
            self.assertTrue(ex["do"], card)
            self.assertEqual(ex["why"], context_explain.why(card, "developer"))
            self.assertEqual(ex["persona"], "developer")
        # an over-budget pack is named with its tokens against its budget
        over = [{"id": "handoff", "label": "Hand-off brief", "over_budget": True, "with_system": 6543,
                 "budget": 6000}] + [{"id": "spec", "label": "Spec", "over_budget": False, "with_system": 10,
                                      "budget": 8000}]
        tells = context_explain.cards(m, over, None, "it")["cx-packs"]["tells"]
        self.assertIn("1 of 2 packs over budget: the Hand-off brief is 6,543 of 6,000 tokens", tells)
        # a stale spec says what is stale and why
        stale = dict(m, freshness=[{"what": "the spec", "stale": True, "why": "a question was answered after it"}])
        ex = context_explain.cards(stale, rows, None, "product_owner")["cx-fresh"]
        self.assertIn("1 of 1 record stale: the spec (a question was answered after it)", ex["tells"])
        # nothing quotes a record's content or a holdout
        self.p.holdouts_dir.mkdir(parents=True, exist_ok=True)
        (self.p.holdouts_dir / "scenario.json").write_text(json.dumps({"text": HELD}), encoding="utf-8")
        said = " ".join(all_sentences(context_explain.cards(context_map.context_map(self.factory, self.p), rows,
                                                            audit, "compliance")))
        self.assertNotIn(HELD, said)
        self.assertNotIn("compliant", said.lower())


class EmptyTest(FactoryTestCase):
    def test_FR_DAT1_AC_9_an_empty_project_gets_empty_state_sentences_with_a_step(self):
        p = self.new(title="Nothing yet")
        m = context_map.context_map(self.factory, p)
        rows, _, _ = context_packs.rows(self.factory, p)
        exs = context_explain.cards(m, rows, {"findings": []}, "business_owner")
        self.assertIn("Nothing is recorded about this project yet", exs["cx-records"]["tells"])
        self.assertIn("Overview", exs["cx-records"]["do"])
        self.assertIn("Nothing is written yet to be stale", exs["cx-fresh"]["tells"])
        unbuilt = sum(1 for r in rows if r.get("unavailable"))
        self.assertIn(f"{unbuilt} not built yet", exs["cx-packs"]["tells"])
        none = context_explain.cards(m, [{"id": "spec", "label": "Spec", "unavailable": "there is no brief yet"}], None,
                                     "it")["cx-packs"]
        self.assertIn("No agent's pack can be built yet: there is no brief yet", none["tells"])
        self.assertIn("Overview", none["do"])
        self.assertIn("No action needed", exs["cx-findings"]["do"])
        for ex in exs.values():
            self.assertTrue(ex["tells"] and ex["do"] and ex["why"])
            self.assertNotRegex(ex["tells"], r"\b0 (packs|records)\b")
        # Context health with nothing measured says not measured yet, never 0
        h = context_explain.health({"health": [{"label": "Builder", "measured": 0}], "projects": []}, "it")
        self.assertIn("Not measured yet", h["tells"])


class RoutesTest(CockpitTestCase):
    def test_FR_DAT1_AC_9_the_routes_carry_each_cards_sentences_for_the_persona_asked(self):
        p = self.new(title="Seen by two")
        _, dev, _ = self.call("GET", f"/api/projects/{p.pid}/context-map?persona=developer")
        _, boss, _ = self.call("GET", f"/api/projects/{p.pid}/context-map?persona=business_owner")
        self.assertEqual(dev["explain"]["cx-records"]["why"], context_explain.why("cx-records", "developer"))
        self.assertNotEqual(dev["explain"]["cx-records"]["why"], boss["explain"]["cx-records"]["why"])
        self.assertEqual(dev["explain"]["cx-records"]["tells"], boss["explain"]["cx-records"]["tells"])
        status, d, _ = self.call("GET", "/api/data?persona=it")
        self.assertEqual(status, 200, d)
        for key, card in context_explain.DATA_CARDS.items():
            if key in d["explain"]:
                self.assertEqual(d["explain"][key]["why"], context_explain.why(card, "it"))
        status, s, _ = self.call("GET", "/api/data/sources?persona=developer")
        self.assertEqual((status, s["why"]), (200, context_explain.why("data-sources", "developer")))
        _, s2, _ = self.call("GET", "/api/data/sources?persona=business_owner")
        self.assertNotEqual(s["why"], s2["why"])
        status, h, _ = self.call("GET", "/api/context/health?persona=it")
        self.assertEqual((status, h["explain"]["card"]), (200, "cx-health"))
        status, a, _ = self.call("GET", f"/api/projects/{p.pid}/context/audit?persona=developer")
        self.assertEqual((status, a["explain"]["card"]), (200, "cx-findings"))
        status, src, _ = self.call("GET", f"/api/projects/{p.pid}/data/sources?persona=developer")
        self.assertEqual((status, src["why"]), (200, context_explain.why("cx-sources", "developer")))


class ChatTest(FactoryTestCase):
    def test_FR_DAT1_AC_9_ask_rihma_says_why_the_data_page_matters_for_the_persona_named(self):
        p = self.new(title="Field notes")
        out = ask(self.factory, "why does the Data page matter for me as IT?", persona="developer")
        self.assertEqual(out["navigate"]["route"], "#/data", out)
        self.assertIn(context_explain.why("data-stores", "it"), out["answer"])
        self.assertNotIn(context_explain.why("data-stores", "developer"), out["answer"])
        self.assertTrue(any(x.get("why") == "Take me there" for x in out["propose"]))
        out = ask(self.factory, "explain the Context view", persona="developer", project_id=p.pid)
        self.assertEqual(out["navigate"]["route"], f"#/p/{p.pid}/context", out)
        self.assertIn(context_explain.why("cx-records", "developer"), out["answer"])
        out = ask(self.factory, "what does this page tell me?", persona="product_owner", project_id=p.pid,
                  view="context")
        self.assertIn(context_explain.why("cx-packs", "product_owner"), out["answer"])


if __name__ == "__main__":
    unittest.main()
