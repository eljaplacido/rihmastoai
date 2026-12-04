"""FR-S2-AC-7 (M-227): an epic holds the project's own rules by ref (kernel/epics_native.py, kernel/epics.py).

On a game-shaped project whose own rules were read (tests/graph_map_fixture.py: ford.cross, ford.wade, bow.draw), a
product owner makes an epic of only its own rules, the cockpit's route included; an unknown ref is refused with the
known ones; a developer is still refused; the ledger carries the refs; the tree lists each rule with its title and
path:line; and linking replaces them as a whole.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from graph_map_fixture import rich  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import epics  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402

PO = {"person": "Pia Product", "persona": "product_owner"}


class NativeEpicTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self)

    def test_FR_S2_AC_7_an_epic_holds_the_projects_own_rules_by_ref_and_unknown_refs_are_refused(self):
        epic = epics.add(self.p, title="The ford", native_refs=["rule:ford.cross", "ford.wade"], **PO)
        self.assertEqual(epic["native_refs"], ["ford.cross", "ford.wade"])      # the map's rule: prefix is dropped
        made = self.p.ledger().of_kind("epic_created")[-1]["event"]["payload"]
        self.assertEqual(made["native_refs"], ["ford.cross", "ford.wade"])
        with self.assertRaises(ValueError) as refused:
            epics.add(self.p, title="Nothing", native_refs=["ford.swim"], **PO)
        self.assertIn("no rule ford.swim", str(refused.exception))
        self.assertIn("bow.draw, ford.cross, ford.wade", str(refused.exception))
        with self.assertRaises(DecisionRefused):
            epics.add(self.p, title="Mine", native_refs=["bow.draw"], person="Dev Tester", persona="developer")
        tree = epics.tree(self.p)
        row = next(e for e in tree["epics"] if e["id"] == epic["id"])
        self.assertEqual([(r["ref"], r["path"], r["line"]) for r in row["native_refs"]],
                         [("ford.cross", "apps/game/data/laws/ford.json", 3),
                          ("ford.wade", "apps/game/data/laws/ford.json", 9)])
        self.assertEqual(row["native_refs"][0]["title"], "A traveller crosses the ford only at low water")
        linked = epics.link(self.p, epic["id"], native_refs=["bow.draw"], **PO)
        self.assertEqual(linked["native_refs"], ["bow.draw"])
        last = self.p.ledger().of_kind("epic_linked")[-1]["event"]["payload"]
        self.assertEqual(last["native_refs"], ["bow.draw"])

    def test_FR_S2_AC_7_the_cockpit_passes_native_refs_and_refuses_an_unknown_one(self):
        base = f"/api/projects/{self.p.pid}/epics"
        status, out, _ = self.call("POST", base, {"title": "The bow", "native_refs": ["rule:bow.draw"], **PO})
        self.assertEqual(status, 201, out)
        self.assertEqual(out["epic"]["native_refs"], ["bow.draw"])
        status, out, _ = self.call("POST", base, {"title": "Nope", "native_refs": "ford.swim", **PO})
        self.assertEqual(status, 400, out)
        status, out, _ = self.call("POST", f"{base}/E-1", {"native_refs": "ford.cross,ford.wade", **PO})
        self.assertEqual(status, 200, out)
        self.assertEqual(out["epic"]["native_refs"], ["ford.cross", "ford.wade"])


if __name__ == "__main__":
    unittest.main()
