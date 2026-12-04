"""What a project should have, changed by a person (FR-RDY1-AC-4): for all projects or one, signed with a reason,
previewed first (recording nothing), recorded in the ledger, undone, and said everywhere as the shipped default, all
projects or this project."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import readiness, readiness_score, scope_table  # noqa: E402
from kernel import readiness_override as ro  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.learn import factory_project  # noqa: E402


def source(factory, project) -> str:
    return next(r for r in scope_table.rows(factory, project) if r["id"] == "readiness")["source"]


class OverrideTest(FactoryTestCase):
    def test_FR_RDY1_AC_4_all_projects_then_one_signed_previewed_ledgered_and_undone(self):
        a, b = self.new(title="Loans"), self.new(title="Rooms")
        self.assertEqual(source(self.factory, a), "default")
        seen = ro.preview(self.factory, None, "docs", "strict")
        self.assertEqual(seen["scope"], "home")
        self.assertEqual({m["project"] for m in seen["moves"]}, {a.pid, b.pid})
        self.assertIsNone(factory_project(self.factory, create=False))   # a preview records nothing
        with self.assertRaises(ValueError):                              # a change needs its reason
            ro.set_level(self.factory, None, "docs", "strict", person="Aino Example", persona="developer")
        with self.assertRaises(DecisionRefused):                         # a persona that does not set it
            ro.set_level(self.factory, None, "docs", "strict", person="Aino Example", persona="stakeholder",
                         reason="docs matter")
        ro.set_level(self.factory, None, "docs", "strict", person="Aino Example", persona="developer",
                     reason="every project is read by others")
        self.assertEqual(readiness.expected(self.factory, b)["docs"]["source"], "home")
        self.assertEqual(source(self.factory, b), "home")
        ro.set_level(self.factory, a, "docs", "basic", person="Aino Example", persona="product_owner",
                     reason="an internal tool")
        mine = readiness.expected(self.factory, a)["docs"]
        self.assertEqual((mine["level"], mine["source"], mine["reason"]), ("basic", "project", "an internal tool"))
        self.assertEqual(source(self.factory, a), "project")
        rec = a.ledger().of_kind(ro.EVENT)[-1]["event"]["payload"]
        self.assertEqual((rec["person"], rec["persona"], rec["scope"], rec["to"]),
                         ("Aino Example", "product_owner", "project", "basic"))
        home = factory_project(self.factory).ledger().of_kind(ro.EVENT)
        self.assertEqual(home[-1]["event"]["payload"]["scope"], "home")
        back = ro.undo(self.factory, a, person="Aino Example", persona="developer")
        self.assertEqual(back["area"], "docs")
        self.assertEqual(readiness.expected(self.factory, a)["docs"]["source"], "home")
        self.assertEqual(a.ledger().of_kind(ro.UNDONE)[-1]["event"]["payload"]["person"], "Aino Example")
        with self.assertRaises(ValueError):
            ro.undo(self.factory, a, person="Aino Example", persona="developer")   # nothing left to undo here
        ro.set_level(self.factory, None, "docs", "inherit", person="Aino Example", persona="it",
                     reason="back to the shipped default")
        self.assertEqual(readiness.expected(self.factory, b)["docs"]["source"], "default")

    def test_FR_RDY1_AC_4_ask_rihma_proposes_the_signed_change_for_one_project_or_all(self):
        p = self.new(title="Loans")
        one = ask(self.factory, "set docs to strict for this project", persona="developer", project_id=p.pid)
        op = one["propose"][0]
        self.assertEqual((op["args"]["op"], op["args"]["area"], op["args"]["level"], op["args"]["project"]),
                         ("set_readiness_expectation", "docs", "strict", p.pid))
        self.assertEqual(op["scope"], "project")
        every = ask(self.factory, "set ci to solid for all projects", persona="developer", project_id=p.pid)
        self.assertEqual(every["propose"][0]["scope"], "platform")
        self.assertNotIn("project", every["propose"][0]["args"])
        no = ask(self.factory, "set ci to solid for all projects", persona="stakeholder", project_id=p.pid)
        self.assertEqual(no["propose"], [])
        self.assertIn("You cannot confirm it", no["answer"])
        self.assertIsNone(factory_project(self.factory, create=False))   # asking changed nothing

    def test_FR_RDY1_AC_4_can_undo_flags_scope_link_inherit_and_undo_chat_guards(self):
        p = self.new(title="Loans")
        row = next(r for r in scope_table.rows(self.factory, None) if r["id"] == "readiness")
        self.assertEqual(row["change_for_team"], {"route": "#/projects", "control": "readiness_expect"})
        t0 = readiness_score.table(self.factory, p)
        self.assertFalse(t0["can_undo"])
        self.assertFalse(t0["can_undo_home"])
        self.assertFalse(readiness_score.across(self.factory)["can_undo_home"])
        empty_undo = ask(self.factory, "undo the last readiness change", persona="developer", project_id=p.pid)
        self.assertEqual(empty_undo["propose"], [])
        self.assertIn("Nothing to undo", empty_undo["answer"])
        ro.set_level(self.factory, p, "docs", "strict", person="Aino Example", persona="developer", reason="needed")
        self.assertTrue(readiness_score.table(self.factory, p)["can_undo"])
        non_setter_undo = ask(self.factory, "undo the last readiness change", persona="stakeholder", project_id=p.pid)
        self.assertEqual(non_setter_undo["propose"], [])
        self.assertNotIn("Confirm it below", non_setter_undo["answer"])
        self.assertIn("developer", non_setter_undo["answer"])
        setter_undo = ask(self.factory, "undo the last readiness change", persona="developer", project_id=p.pid)
        self.assertEqual(setter_undo["propose"][0]["args"]["op"], "undo_readiness_expectation")
        inh = ask(self.factory, "set docs to inherit for this project", persona="developer", project_id=p.pid)
        self.assertEqual(inh["matches"], ["readiness"])
        self.assertEqual((inh["propose"][0]["args"]["area"], inh["propose"][0]["args"]["level"]), ("docs", "inherit"))
        ro.undo(self.factory, p, person="Aino Example", persona="developer")
        t1 = readiness_score.table(self.factory, p)
        self.assertFalse(t1["can_undo"])
        self.assertTrue(any(x["kind"] == ro.EVENT for x in t1["history"]))   # ledger keeps history; flag is False


class OverrideRoutesTest(CockpitTestCase):
    def test_FR_RDY1_AC_4_the_cockpit_previews_without_recording_and_signs_the_change(self):
        p = self.new(title="Loans")
        status, seen, _ = self.call("GET", f"/api/readiness/preview?area=tests&level=strict&project={p.pid}")
        self.assertEqual((status, seen["scope"], seen["to"]), (200, "project", "strict"))
        self.assertEqual(p.ledger().of_kind(ro.EVENT), [])
        status, out, _ = self.call("PUT", f"/api/projects/{p.pid}/readiness/expectations",
                                   {"area": "tests", "level": "strict", "reason": "customers rely on it",
                                    "person": "Aino Example", "persona": "developer"})
        self.assertEqual((status, out["changed"]), (200, True), out)
        status, got, _ = self.call("GET", f"/api/projects/{p.pid}/readiness")
        tests = next(r for r in got["rows"] if r["area"] == "tests")
        self.assertEqual((tests["should"], tests["source"]), ("strict", "project"))
        status, out, _ = self.call("POST", "/api/readiness/expectations/undo",
                                   {"project": p.pid, "person": "Aino Example", "persona": "developer"})
        self.assertEqual((status, out["undone"]), (200, True), out)
        status, out, _ = self.call("PUT", "/api/readiness/expectations",
                                   {"area": "tests", "level": "loud", "reason": "x", "person": "Aino Example",
                                    "persona": "developer"})
        self.assertEqual(status, 400, out)


if __name__ == "__main__":
    unittest.main()
