"""Every agent across every project (FR-SWV1-AC-8, M-131): one list, filtered by project, tool, band and state, with
what each costs; archived projects left out and named; asked of Rihma with no project open."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from swarm_view_fixture import PERSON, SID, ViewCase, serve, tree  # noqa: E402

from kernel import assistant, swarm_across  # noqa: E402
from kernel.project_archive import archive  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class AcrossTest(ViewCase):
    def setUp(self) -> None:
        super().setUp()
        self.session(self.main, SID, minutes_ago=1)
        self.presence(SID, 1, waiting=True)
        self.other = self.new(title="Garden")
        self.other.log("automation_ran", {"automation": "nightly", "outcome": "failed", "summary": "x",
                                          "person": "Rihma", "persona": "developer"})

    def test_FR_SWV1_AC_8_lanes_of_every_live_project_in_one_list_with_totals(self):
        a = swarm_across.across(self.factory, "24h")
        projects = {r["project"] for r in a["lanes"]}
        self.assertEqual(projects, {self.p.pid, self.other.pid})
        self.assertEqual(a["lanes"][0]["state"], "waiting")             # the lanes that need you come first
        self.assertEqual(a["lanes"][0]["label"], "Claude Code 1a2b3c4d")
        self.assertFalse(any(r["band"] == "people" for r in a["lanes"]))
        self.assertGreaterEqual(a["totals"]["not_measured"], 1)
        self.assertIn("not measured", a["said"])

    def test_FR_SWV1_AC_8_filters_by_project_tool_band_and_state(self):
        self.assertEqual({r["project"] for r in swarm_across.across(self.factory, project=self.other.pid)["lanes"]},
                         {self.other.pid})
        self.assertEqual({r["tool"] for r in swarm_across.across(self.factory, tool="claude-code")["lanes"]},
                         {"claude-code"})
        failed = swarm_across.across(self.factory, state="failed")["lanes"]
        self.assertTrue(failed)
        self.assertTrue(all(r["project"] == self.other.pid for r in failed))
        with self.assertRaises(ValueError):
            swarm_across.across(self.factory, state="sleepy")

    def test_FR_SWV1_AC_8_an_archived_project_is_left_out_and_named(self):
        archive(self.factory, self.other.pid, person=PERSON, persona="business_owner", reason="done")
        a = swarm_across.across(self.factory)
        self.assertNotIn(self.other.pid, {r["project"] for r in a["lanes"]})
        self.assertEqual(a["archived_skipped"], [self.other.pid])
        self.assertIn("Archived, left out", a["said"])

    def test_FR_SWV1_AC_8_ask_rihma_with_no_project_open(self):
        got = assistant.ask(self.factory, "which projects have agents waiting on me?", persona="developer")
        self.assertIn("Shop: Claude Code 1a2b3c4d (waiting)", got["answer"])
        self.assertEqual(got["navigate"], {"route": "#/agents?state=waiting", "control": "swarm_across"})
        with_proj = assistant.ask(self.factory, "which projects have agents waiting on me?",
                                  project_id=self.p.pid, persona="developer")
        self.assertEqual(with_proj["navigate"], {"route": "#/agents?state=waiting", "control": "swarm_across"})
        cost = assistant.ask(self.factory, "which agent costs the most?", persona="developer")
        self.assertIn("never counted as $0", cost["answer"])
        self.assertEqual(cost["navigate"], {"route": "#/agents?window=24h", "control": "swarm_across"})
        week = assistant.ask(self.factory, "which coding session costs the most this week across all projects?",
                             persona="developer")
        self.assertIn("never counted as $0", week["answer"])
        self.assertEqual(week["navigate"]["route"], "#/agents?window=7d")

    def test_FR_SWV1_AC_8_a_broken_project_becomes_an_error_row_and_does_not_stop_the_rest(self):
        from unittest import mock

        from kernel import swarm_plus

        real = swarm_plus.view

        def boom(p, window="24h", **kw):
            if p.pid == self.other.pid:
                raise OSError("disk unreadable")
            return real(p, window, **kw)

        with mock.patch("kernel.swarm_plus.view", side_effect=boom):
            a = swarm_across.across(self.factory, "24h")
        broken = next(p for p in a["projects"] if p["project"] == self.other.pid)
        self.assertIn("disk unreadable", broken["error"])
        self.assertTrue(any(r["project"] == self.p.pid for r in a["lanes"]))
        self.assertIn("could not be read", a["said"])

    def test_FR_SWV1_AC_8_the_route_filters_and_writes_nothing(self):
        call = serve(self)
        before = tree(self.factory.home)
        status, a, _ = call("GET", f"/api/swarm?window=24h&project={self.p.pid}&state=waiting")
        self.assertEqual(status, 200, a)
        self.assertEqual([r["key"] for r in a["lanes"]], ["claude-code:1a2b3c4d"])
        self.assertEqual(call("GET", "/api/swarm?state=sleepy")[0], 400)
        self.assertEqual(tree(self.factory.home), before)
        js = (ROOT / "cockpit" / "static" / "swarm_across.js").read_text(encoding="utf-8")
        for needle in ('"data-control": "swarm_across"', '"data-control": "swarm_across_filter"', "/api/swarm?"):
            self.assertIn(needle, js)


if __name__ == "__main__":
    unittest.main()
