"""Fixes and batch apply (F2, FR-FIX1): every area's fixes in one ranked list, applied to one project or to many,
signed once, each project checked and recorded on its own; Ask Rihma's "what should I fix first?"."""

from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from factory_fakes import FactoryTestCase  # noqa: E402
from fixes_fakes import provide, tags_fix  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assistant_ops, fixes, fixes_chat, fixes_hub  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.learn import FACTORY_PID  # noqa: E402
from kernel.progress import Reporter  # noqa: E402


def kinds(project) -> list[str]:
    return [r["event"]["kind"] for r in project.ledger().records()]


class Ran:
    """A stand-in for the cockpit's runner: records each call, refuses the projects named."""

    def __init__(self, refuse: tuple[str, ...] = ()) -> None:
        self.calls: list[tuple[str, str, dict, str, str]] = []
        self.refuse = refuse

    def __call__(self, op: str, pid: str, args: dict, person: str, persona: str) -> dict:
        if pid in self.refuse:
            raise fixes.FixRefused(f"{person} is not granted the {persona} persona on {pid}")
        self.calls.append((op, pid, args, person, persona))
        return {"ok": True}


class RankTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.a, self.b, self.c = (self.new(title=t).pid for t in ("Loans", "Rooms", "Desks"))

    def test_FR_FIX1_AC_1_every_areas_fixes_in_one_list_one_per_project_and_cause_priority_then_reach(self):
        many = tags_fix([self.a, self.b, self.c], fid="x.many", priority="P3")
        few = tags_fix([self.a], fid="x.few", priority="P3", cause="untagged")
        twin = tags_fix([self.a, self.c], fid="z.twin", priority="P3")     # x.many's cause, ranked after it
        real = tags_fix([self.b], fid="x.real", priority="P1", cause="ci_link")
        same = tags_fix([self.a, self.b], fid="y.same", priority="P2", cause="ci_link")   # another area, same cause

        def broken(factory, project):
            raise RuntimeError("its records are unreadable")

        provide(self, [many, few, real, same, twin])
        fixes.register("broken-area", broken)
        self.addCleanup(fixes.unregister, "broken-area")
        view = fixes_hub.view(self.factory)
        self.assertEqual([f["id"] for f in view["fixes"]], ["x.real", "y.same", "x.many", "x.few"])
        self.assertEqual(view["fixes"][1]["projects"], [self.a])          # b's ci_link is x.real's: one fix there
        self.assertEqual(view["fixes"][0]["impact"], "P1, a real failure, on 1 project")
        self.assertEqual(view["fixes"][2]["impact"], "P3, an improvement, on 3 projects")
        self.assertEqual([f["rank"] for f in view["fixes"]], [1, 2, 3, 4])
        self.assertTrue(any(p.startswith("broken-area: RuntimeError") for p in view["problems"]), view)
        one = fixes_hub.suggest(self.factory, self.factory.project(self.c))
        self.assertEqual([(f["id"], f["projects"]) for f in one], [("x.many", [self.c])])   # within one project
        with self.assertRaises(ValueError):
            fixes.Fix(id="Bad id", area="x", kind="k", title="t", op="set_tags", projects=[])
        provide(self, [tags_fix([self.a]), fixes.Fix(id="x.bad", area="x", kind="k", title="t", op="apply_fixes",
                                                     projects=[self.a])])
        view = fixes_hub.view(self.factory)
        self.assertEqual([f["id"] for f in view["fixes"]], ["test-area.tags"])   # a fix never applies fixes
        self.assertTrue(any("apply_fixes" in p for p in view["problems"]))


class ApplyTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.a, self.b, self.c = (self.new(title=t).pid for t in ("Loans", "Rooms", "Desks"))
        provide(self, [tags_fix([self.a, self.b, self.c])])

    def test_FR_FIX1_AC_2_one_signature_one_record_per_project_a_refusal_said_and_any_project_left_out(self):
        run = Ran(refuse=(self.b,))
        rep = Reporter("fixes")
        out = fixes.apply(self.factory, ["test-area.tags"], person="Aino", persona="developer", run=run,
                          skip=[{"fix": "test-area.tags", "project": self.c}], progress=rep)
        self.assertEqual([c[1] for c in run.calls], [self.a])
        self.assertEqual(run.calls[0], ("set_tags", self.a, {"tags": ["fixed-by-rihma"]}, "Aino", "developer"))
        self.assertEqual([r["project"] for r in out["refused"]], [self.b])
        self.assertIn("not granted", out["refused"][0]["why"])
        self.assertEqual(out["held"], [{"fix": "test-area.tags", "project": self.c, "why": fixes.LEFT_OUT}])
        self.assertEqual(out["batch"], "FXB-0001")
        self.assertIn("1 applied, 1 refused", out["said"])
        self.assertEqual(kinds(self.factory.project(self.a)).count("fix_applied"), 1)   # one record per project
        self.assertNotIn("fix_applied", kinds(self.factory.project(self.b)))
        batch = self.factory.project(FACTORY_PID).ledger().of_kind("fixes_applied")[-1]["event"]["payload"]
        self.assertEqual((batch["person"], batch["applied"], batch["refused"], batch["held"]),
                         ("Aino", [f"test-area.tags@{self.a}"], [f"test-area.tags@{self.b}"],
                          [f"test-area.tags@{self.c}"]))
        self.assertEqual(rep.state, "done")
        self.assertEqual({s: rep.steps[s]["state"] for s in rep.steps},
                         {f"test-area.tags@{self.a}": "done", f"test-area.tags@{self.b}": "failed"})
        again = fixes.apply(self.factory, ["test-area.tags"], person="Aino", persona="developer", run=Ran(),
                            projects=[self.c])                          # only the project named
        self.assertEqual([a["project"] for a in again["applied"]], [self.c])
        self.assertEqual(again["batch"], "FXB-0002")

    def test_FR_FIX1_AC_2_a_non_person_or_an_unknown_fix_is_refused_and_writes_nothing(self):
        before = {p.pid: len(p.ledger().records()) for p in self.factory.projects()}
        with self.assertRaises(DecisionRefused):
            fixes.apply(self.factory, ["test-area.tags"], person="factory", persona="developer", run=Ran())
        with self.assertRaises(DecisionRefused):
            fixes.apply(self.factory, ["test-area.tags"], person="Aino", persona="wizard", run=Ran())
        with self.assertRaises(ValueError) as said:
            fixes.apply(self.factory, ["gone.fix"], person="Aino", persona="developer", run=Ran())
        self.assertIn("no such fix now: gone.fix", str(said.exception))
        with self.assertRaises(ValueError):
            fixes.apply(self.factory, ["test-area.tags"], person="Aino", persona="developer", run=Ran(),
                        projects=["elsewhere-000000"])
        self.assertEqual({p.pid: len(p.ledger().records()) for p in self.factory.projects()}, before)

    def test_FR_FIX1_AC_3_a_critical_fix_is_never_applied_in_a_batch(self):
        provide(self, [tags_fix([self.a, self.b], fid="x.critical", critical=True)])
        run = Ran()
        with self.assertRaises(ValueError) as said:
            fixes.apply(self.factory, ["x.critical"], person="Aino", persona="developer", run=run)
        self.assertIn(fixes.CRITICAL_ALONE, str(said.exception))
        self.assertEqual(run.calls, [])
        out = fixes.apply(self.factory, ["x.critical"], person="Aino", persona="developer", run=run,
                          projects=[self.a])                            # on its own: one project
        self.assertEqual([a["project"] for a in out["applied"]], [self.a])
        provide(self, [tags_fix([self.a], fid="x.critical", critical=True), tags_fix([self.b], fid="x.plain")])
        mixed = fixes.apply(self.factory, ["x.critical", "x.plain"], person="Aino", persona="developer", run=run)
        self.assertEqual([a["fix"] for a in mixed["applied"]], ["x.plain"])
        self.assertEqual(mixed["held"], [{"fix": "x.critical", "project": self.a, "why": fixes.CRITICAL_ALONE}])


class ChatTest(FactoryTestCase):
    def test_FR_FIX1_AC_5_what_should_i_fix_first_ranks_across_projects_and_proposes_one_confirmation(self):
        from kernel.assistant import ask

        a, b = self.new(title="Loans"), self.new(title="Rooms")
        none = ask(self.factory, "What should I fix first?", persona="developer")
        self.assertIn("Nothing to fix that Rihma knows of", none["answer"])
        provide(self, [tags_fix([a.pid, b.pid], priority="P1"), tags_fix([b.pid], fid="x.critical", critical=True,
                                                                         priority="P3", cause="other")])
        out = ask(self.factory, "What should I fix first?", persona="developer")
        self.assertEqual(out["by"], "rule")
        self.assertIn("1. Tag the project (P1, a real failure, on 2 projects): 2 project(s) have no tag", out["answer"])
        self.assertEqual(out["navigate"], {"route": "#/projects", "control": "fixes_apply"})
        first, second = out["propose"]
        self.assertEqual(first["args"]["op"], "apply_fixes")
        self.assertEqual(first["args"]["call"], {"method": "POST", "path": "/api/fixes/apply",
                                                 "body": {"fixes": ["test-area.tags"], "projects": [a.pid, b.pid],
                                                          "background": True}})
        self.assertEqual(second["args"]["projects"], [b.pid])            # a critical fix: one project, on its own
        self.assertIn("critical", second["args"]["summary"])
        self.assertIsNone(assistant_ops.check(self.factory, None, "developer", dict(first["args"])))
        self.assertTrue(fixes_chat.asks("mitä korjaan ensin?"))
        self.assertFalse(fixes_chat.asks("How is the project going?"))

    def test_FR_FIX1_AC_5_within_a_project_its_fixes_come_first_and_its_assessment_follows(self):
        from kernel.assistant import ask

        p = self.new(title="Loans")
        before = ask(self.factory, "what should I fix first?", persona="developer", project_id=p.pid)
        self.assertIn("not been assessed yet", before["answer"])          # no fix here: the assessment's answer
        self.assertNotIn("Rihma suggests", before["answer"])
        provide(self, [tags_fix([p.pid])])
        out = ask(self.factory, "what should I fix first?", persona="developer", project_id=p.pid)
        self.assertTrue(out["answer"].startswith("Rihma suggests, in Loans"), out["answer"])
        self.assertIn("not been assessed yet", out["answer"])
        self.assertEqual(out["navigate"]["route"], f"#/p/{p.pid}/assessment")
        self.assertEqual(out["propose"][0]["args"]["fixes"], ["test-area.tags"])


class RouteTest(CockpitTestCase):
    def test_FR_FIX1_AC_4_the_cockpit_applies_each_fix_through_its_own_route_and_reads_the_list(self):
        a, b = self.new(title="Loans"), self.new(title="Rooms")
        provide(self, [tags_fix([a.pid, b.pid])])
        status, view, _ = self.call("GET", "/api/fixes")
        self.assertEqual((status, [f["id"] for f in view["fixes"]]), (200, ["test-area.tags"]))
        status, mine, _ = self.call("GET", f"/api/fixes?project={b.pid}")
        self.assertEqual(mine["fixes"][0]["projects"], [b.pid])
        status, out, _ = self.call("POST", "/api/fixes/apply", {"fixes": ["test-area.tags"], "person": "factory",
                                                                 "persona": "developer"})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("POST", f"/api/projects/{b.pid}/archive", {"reason": "done", "person": "Aino",
                                                                             "persona": "business_owner"})
        self.assertEqual(status, 200, out)
        status, out, _ = self.call("POST", "/api/fixes/apply", {"fixes": ["test-area.tags"], "person": "Aino",
                                                                 "persona": "developer"})
        self.assertEqual(status, 200, out)
        self.assertEqual([x["project"] for x in out["applied"]], [a.pid])
        self.assertEqual([x["project"] for x in out["refused"]], [b.pid])
        self.assertIn("archived", out["refused"][0]["why"])
        self.assertEqual(self.factory.project(a.pid).meta.get("tags"), ["fixed-by-rihma"])   # the real operation
        recs = self.factory.project(a.pid).ledger().of_kind("fix_applied")
        self.assertEqual(recs[-1]["event"]["payload"]["person"], "Aino")
        status, out, _ = self.call("POST", "/api/fixes/apply", {"fixes": "test-area.tags", "person": "Aino",
                                                                 "persona": "developer"})
        self.assertEqual(status, 400, out)


if __name__ == "__main__":
    unittest.main()
