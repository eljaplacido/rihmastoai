"""Start here leads with the suggestion hub's first fix (FR-FIX1-AC-6): the same ranked list Rihma suggests, from any
area, the step naming the area and the impact; a P3 improvement never leads; one check still asks Health."""

from __future__ import annotations

import contextlib
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from factory_fakes import FactoryTestCase  # noqa: E402
from fixes_fakes import provide, tags_fix  # noqa: E402

from kernel import start_here  # noqa: E402
from kernel.start_here_facts import health_fix, health_step  # noqa: E402


def as_step(sid, label, why, route, control, **extra):
    return {"id": sid, "label": label, "why": why, "route": route, "control": control, **extra}


class HubStepTest(FactoryTestCase):
    def test_FR_FIX1_AC_6_start_here_leads_with_the_hubs_first_fix_from_any_area_with_its_impact(self):
        p, q = self.new(title="Loans"), self.new(title="Rooms")
        provide(self, [tags_fix([p.pid, q.pid], priority="P1", cause="untagged"),
                       tags_fix([p.pid], fid="test-area.later", priority="P2", cause="later")])
        fix = health_fix(p)
        self.assertEqual((fix["id"], fix["area"], fix["priority"]), ("test-area.tags", "test-area", "P1"))
        got = health_step(p, as_step)
        self.assertEqual((got["id"], got["label"], got["control"]), ("health_fix", "Tag the project", "fixes_apply"))
        self.assertTrue(got["why"].startswith("Test area suggests"), got["why"])
        self.assertIn("(P1, a real failure, on 1 project)", got["why"])          # this project's share
        self.assertEqual(got["route"], f"#/p/{p.pid}/overview")
        self.assertEqual(got["fix"]["id"], "test-area.tags")
        self.assertIsNone(health_fix(p, "tests"))                 # one check asks Health's own fixes only

    def test_FR_FIX1_AC_6_an_improvement_never_leads_start_here(self):
        p = self.new(title="Loans")
        provide(self, [tags_fix([p.pid], priority="P3")])
        self.assertIsNone(health_fix(p))
        self.assertIsNone(health_step(p, as_step))

    def _steps(self, p, **more):
        own = {name: as_step(name.strip("_"), name, "its own step", f"#/p/{p.pid}/overview", None)
               for name in ("_kind_step", "_upstream_step", "_wip_step")}
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(start_here, "_kind_step", lambda project, canon: own["_kind_step"]))
            stack.enter_context(mock.patch.object(start_here, "_upstream_step",
                                                  lambda project, canon: own["_upstream_step"]))
            stack.enter_context(mock.patch.object(start_here, "_wip_step", lambda project: own["_wip_step"]))
            stack.enter_context(mock.patch("kernel.test_gap.gap", lambda project: None))
            for k, v in more.items():
                stack.enter_context(mock.patch.object(start_here, k, v))
            return start_here.steps(p)[0]

    def test_FR_FIX1_AC_6_another_areas_p2_is_never_pushed_out_by_three_steps_of_the_projects_own(self):
        p = self.new(title="Loans")
        p.update_meta(source_kind="adopted")
        provide(self, [tags_fix([p.pid], priority="P2", cause="untagged")])
        got = self._steps(p, _findings_step=lambda project: None)       # no step of its own is the hub's fix
        self.assertEqual([s["id"] for s in got], ["kind_step", "upstream_step", "health_fix"])
        self.assertNotEqual(got[2]["fix"]["area"], "health")             # another area's P2, first as the hub has it
        self.assertEqual(got[2]["fix"]["priority"], "P2")
        lead = self._steps(p, _findings_step=lambda project: None,
                           _health_step=lambda project: as_step("health_fix", "Fix it", "Health says", "#/", None,
                                                                fix={"id": "health.x", "area": "health",
                                                                     "priority": "P2"}))
        self.assertEqual(lead[0]["id"], "health_fix")                      # Health's own P2 leads

    def test_FR_FIX1_AC_6_a_step_that_is_the_hubs_fix_stands_for_it_where_it_is(self):
        p = self.new(title="Loans")
        p.update_meta(source_kind="adopted")
        got = self._steps(p, _upstream_step=lambda project, canon: None,  # never assessed: the hub's first
                          _sources_step=lambda project: None)
        self.assertEqual([s["id"] for s in got], ["kind_step", "wip_step", "assess"])
        self.assertEqual(got[2]["covers"], "data.assessment.missing")

    def test_FR_FIX1_AC_6_health_s_own_p2_leads_before_another_area_s_p2_and_a_p1_before_both(self):
        p = self.new(title="Loans")
        mine = tags_fix([p.pid], fid="health.tests_native", priority="P2", cause="tests_not_native")
        own = mine.as_dict() | {"area": "health"}
        # the hub lists both, another area's first by its id: Health's own P2 still leads Start here
        provide(self, [mine, tags_fix([p.pid], fid="data.assessment", priority="P2", cause="missing")])
        with mock.patch("kernel.start_here_facts._health_fix", lambda project, check: own):
            self.assertEqual(health_fix(p)["id"], "health.tests_native")
            provide(self, [mine, tags_fix([p.pid], fid="data.assessment", priority="P1", cause="real")])
            self.assertEqual(health_fix(p)["id"], "data.assessment")


if __name__ == "__main__":
    unittest.main()
