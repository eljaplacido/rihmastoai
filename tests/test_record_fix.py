"""What fixes a traced record (FR-DAT2-AC-3, kernel/record_fix.py): every record a number drills to says its next
step by rule from its kind and state, the trail route carries it, Ask Rihma's "trace X" names it and proposes it,
and reading writes nothing. Context health's rows carry each project's size for the role, largest first.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import data_chat, record_fix, record_trail  # noqa: E402
from kernel.canon import Canon  # noqa: E402

AINO, DEV, PO = "Aino Example", "developer", "product_owner"


def fix_of(p, ref):
    return record_fix.fix(p, record_trail.record(p, ref))


class RecordFixTest(FactoryTestCase):
    def test_FR_DAT2_AC_3_each_kind_and_state_gets_its_fix(self):
        p = self.new()
        c = Canon(p)
        q = c.add_question("Which loan period?", "business", blocking=True)
        card = c.card("change", "Add a return date")
        a = c.add_assumption("Loans last 14 days", "business")
        f = fix_of(p, q["id"])
        self.assertEqual((f["label"], f["also"]["action"]), ("Answer it", "let_rihma_assume"))
        f = fix_of(p, card["id"])
        self.assertEqual((f["label"], f["href"]), ("Decide it", f"#/p/{p.pid}/inbox?card={card['id']}"))
        self.assertEqual(fix_of(p, a["id"])["label"], "Confirm or overturn it")
        c.decide(card["id"], "accept", person=AINO, persona=PO)
        self.assertEqual(fix_of(p, card["id"]), {"none": "nothing to fix: it is decided"})
        did = c.decisions()[-1]["id"]
        self.assertIn("decided and current", fix_of(p, did)["none"])
        with c._edit("decisions.json") as items:
            items[-1].update(stale=True, stale_reason="the requirement changed")
        f = fix_of(p, did)
        self.assertEqual(f["label"], f"Give it again on {card['id']}")
        seq = p.ledger().records()[-1]["event"]
        led = record_fix.fix(p, record_trail.record(p, f"L-{p.ledger().records()[-1]['seq']}"))
        self.assertTrue(led.get("label", "").startswith("Open ") or led.get("none"), (seq, led))

    def test_FR_DAT2_AC_3_ask_rihma_names_the_next_step_and_proposes_it_and_reading_writes_nothing(self):
        p = self.new()
        q = Canon(p).add_question("Which loan period?", "business", blocking=True)
        before = len(p.ledger().records())
        a = data_chat.answer(self.factory, f"trace {q['id']}", p, DEV)
        self.assertIn("Next: Answer it:", a["answer"])
        self.assertEqual(a["propose"][0]["action"], "let_rihma_assume")
        card = Canon(p).card("change", "Add a return date")
        Canon(p).decide(card["id"], "accept", person=AINO, persona=PO)
        a = data_chat.answer(self.factory, f"trace {card['id']}", p, DEV)
        self.assertIn("Nothing to fix", a["answer"])
        self.assertEqual(len(p.ledger().records()), before + 2)       # the card and its decision, not the reads


class TrailRouteTest(CockpitTestCase):
    def test_FR_DAT2_AC_3_the_trail_route_carries_the_fix(self):
        p = self.new()
        card = Canon(p).card("change", "Add a return date")
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/trail?ref={card['id']}")
        self.assertEqual(status, 200, out)
        self.assertEqual(out["fix"]["label"], "Decide it")

    def test_FR_DAT2_AC_3_context_health_rows_carry_each_project_s_size_largest_first(self):
        from kernel import context_audit

        self.new(title="Equipment loans")
        self.new(title="Harbour tickets")
        rows = context_audit.audit(self.factory, commands=False)["health"]
        measured = [r for r in rows if r.get("by_project")]
        self.assertTrue(measured, rows)
        for r in measured:
            sizes = [x["tokens"] for x in r["by_project"]]
            self.assertEqual(sizes, sorted(sizes, reverse=True))
            self.assertEqual(r["worst"]["tokens"], sizes[0])
            self.assertEqual(len(r["by_project"]), 2)


if __name__ == "__main__":
    unittest.main()
