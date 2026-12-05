"""The area tours (FR-WLK2, kernel/walkthrough_areas.py, kernel/walkthrough_areas_more.py): a walkthrough per area of
the cockpit, each stop read from the project's real state, taking the person there, ending in the area's fix as a
proposal confirmed and signed through the operation's own cockpit route.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from data_fixture import adopted  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import walkthrough as wk  # noqa: E402
from kernel.assistant import ui_map  # noqa: E402
from kernel.assistant_rules import CONTROL_PAGES  # noqa: E402
from kernel.walkthrough_areas_more import FLOWS  # noqa: E402
from kernel.walkthrough_intent import CONTROLS, recognise  # noqa: E402

P, R = "Aino Example", "developer"
TOURS = ("agents", "automations", "data", "health", "graph", "project", "square")


def rihma(w: dict) -> list[dict]:
    return [m for m in w["messages"] if m["from"] == "rihma"]


def walk_all(factory, name: str, said: str = "") -> tuple[dict, list[dict]]:
    """A tour from its first stop to its end, pressing Next at each; every stop's message."""
    w = wk.start(factory, name, person=P, persona=R, said=said)
    stops = [rihma(w)[-1]]
    while w["state"] == "active":
        w = wk.reply(factory, w["id"], person=P, persona=R, choice="next")
        stops.append(rihma(w)[-1])
    return w, stops


class AreaToursTest(FactoryTestCase):
    def test_FR_WLK2_AC_1_each_area_tour_reads_the_project_now_and_takes_the_person_there(self):
        p = adopted(self)
        self.assertEqual(tuple(FLOWS), TOURS)
        for name in TOURS:
            w, stops = walk_all(self.factory, name)
            self.assertEqual((w["state"], w["outcome"]), ("done", "done"), name)
            n = len(FLOWS[name].stops)
            for i, m in enumerate(stops[:n], 1):
                self.assertTrue(m["text"].startswith(f"{i} of {n}. Loans of the data desk: "), (name, m["text"]))
                route = m["navigate"]["route"]
                self.assertTrue(route == "#/square" or route.startswith(f"#/p/{p.pid}/"), (name, route))
                self.assertTrue(m["navigate"]["control"], (name, m))
                self.assertEqual([o["id"] for o in m["options"]][0], "next")     # Back is the engine's own
            self.assertIn("The other area tours", stops[-1]["text"])
        # the counts come from the project's own state: the data tour names its sources, old or missing first
        _, stops = walk_all(self.factory, "data")
        self.assertRegex(stops[0]["text"], r"comes from \d+ sources: \d+ old or missing")

    def test_FR_WLK2_AC_1_not_measured_is_said_apart_and_never_as_failing(self):
        adopted(self)
        _, stops = walk_all(self.factory, "project")
        strip = stops[1]["text"]
        self.assertIn("not counted as failing", strip)
        self.assertNotIn("failing:", strip.lower())

    def test_FR_WLK2_AC_1_the_project_named_is_toured_else_the_newest_and_none_points_to_new_project(self):
        w, stops = walk_all(self.factory, "health")
        self.assertIn("There is no project yet", stops[0]["text"])
        self.assertEqual(stops[0]["navigate"], {"route": "#/projects", "control": "new_project"})
        first = self.new(title="Harbour tickets")
        adopted(self)
        _, stops = walk_all(self.factory, "health", said="why is health red on Harbour tickets?")
        self.assertIn("Harbour tickets:", stops[0]["text"])
        self.assertIn(first.pid, stops[0]["navigate"]["route"])

    def test_FR_WLK2_AC_2_a_stop_with_a_fix_proposes_it_and_nothing_is_written_before_confirm(self):
        p = adopted(self)
        before = len(p.ledger().records())
        w = wk.start(self.factory, "health", person=P, persona=R)
        w = wk.reply(self.factory, w["id"], person=P, persona=R, choice="next")
        prop = wk.proposal(w)
        self.assertEqual(prop["action"], "act")
        self.assertEqual(prop["args"]["op"], "apply_fixes")
        self.assertEqual(prop["args"]["args"]["projects"], [p.pid])
        self.assertEqual(rihma(w)[-1]["navigate"]["control"], "fixes_apply")
        w = wk.start(self.factory, "automations", person=P, persona=R, replace=True)
        w = wk.reply(self.factory, w["id"], person=P, persona=R, choice="next")
        self.assertEqual(wk.proposal(w)["args"]["op"], "accept_suggestion")
        self.assertEqual(len(p.ledger().records()), before)          # proposed only: nothing written

    def test_FR_WLK2_AC_2_on_the_command_line_a_fix_is_refused_with_nothing_changed(self):
        from kernel.walkthrough_cli import runner

        p = adopted(self)
        w = wk.start(self.factory, "automations", person=P, persona=R)
        w = wk.reply(self.factory, w["id"], person=P, persona=R, choice="next")
        before = len(p.ledger().records())
        w = wk.confirm(self.factory, w["id"], person=P, persona=R, run=runner(self.factory, P, R, lambda: None))
        self.assertIn("in the cockpit or Ask Rihma", w["refused"])
        self.assertEqual(len(p.ledger().records()), before)

    def test_FR_WLK2_AC_3_plain_words_in_english_and_finnish_name_each_area_tour(self):
        cases = {"give me a tour of the agents": "agents", "agenttien kierros": "agents",
                 "walk me through the automations": "automations", "read the automation matrix": "automations",
                 "what do the agents know?": "data", "mitä agentit tietävät?": "data",
                 "why is health red?": "health", "miksi terveys on punainen": "health",
                 "explore my project as a map": "graph", "help me understand this project": "project",
                 "where do my users tell me things": "square", "how do I get started": "tour",
                 "give me a tour": "tour", "Where is the ledger?": None}
        for said, name in cases.items():
            self.assertEqual(recognise(said), name, said)
        for name in TOURS:
            self.assertEqual(CONTROLS[f"walk_{name}"], name)

    def test_FR_WLK2_AC_3_get_started_names_the_area_tours_and_the_map_has_each(self):
        self.new()
        w, stops = walk_all(self.factory, "tour")
        for f in FLOWS.values():
            self.assertIn(f.label, stops[-1]["text"])
        controls = {c["id"]: c for c in ui_map()["controls"]}
        for f in FLOWS.values():
            self.assertEqual(controls[f.control]["label"], f.label)
            self.assertEqual(CONTROL_PAGES[f.control], (None, None))
        self.assertEqual([x["name"] for x in wk.catalogue()][-len(TOURS):], list(TOURS))
        # Finding 9: the 7 existing-UI map controls exist in ui_map and CONTROL_PAGES, and stops target page controls
        for cid in ("swarm_connect", "swarm_drawer", "health_explain", "health_mark_fixture",
                    "health_confirm_real", "automations_map", "automations_trace"):
            self.assertIn(cid, controls, cid)
            self.assertIn(cid, CONTROL_PAGES, cid)
        p = adopted(self)
        _, ag_stops = walk_all(self.factory, "agents")
        self.assertEqual(ag_stops[0]["navigate"]["control"], "swarm_connect")
        _, au_stops = walk_all(self.factory, "automations")
        self.assertEqual(au_stops[0]["navigate"]["control"], "automations_map")
        self.assertEqual(au_stops[2]["navigate"]["control"], "automations_trace")
        _, gr_stops = walk_all(self.factory, "graph")
        self.assertEqual(gr_stops[1]["navigate"]["control"], "graph_fix")
        self.assertTrue(p.pid)


class AreaTourCockpitTest(CockpitTestCase):
    def test_FR_WLK2_AC_2_confirm_carries_the_fix_through_its_own_route_signed_by_the_person(self):
        p = adopted(self)
        status, out, _ = self.call("POST", "/api/walkthroughs", {"name": "automations", "person": P, "persona": R})
        self.assertEqual(status, 201, out)
        wid = out["walkthrough"]["id"]
        status, out, _ = self.call("POST", f"/api/walkthroughs/{wid}/reply", {"choice": "next", "person": P,
                                                                             "persona": R})
        self.assertEqual(out["walkthrough"]["awaiting"]["action"], "act", out)
        status, out, _ = self.call("POST", f"/api/walkthroughs/{wid}/confirm", {"person": P, "persona": R})
        self.assertEqual(status, 200, out)
        self.assertNotIn("refused", out)
        self.assertIn("Done, signed with your name", rihma(out["walkthrough"])[-2]["text"])
        signed = [r["event"] for r in p.ledger().records()
                  if r["event"]["kind"].startswith("automation") and P in str(r["event"]["payload"])]
        self.assertTrue(signed, [r["event"]["kind"] for r in p.ledger().records()][-5:])

    def test_FR_WLK2_AC_3_the_page_carries_each_area_tour_s_map_control(self):
        js = self.page_js()
        for name in TOURS:
            self.assertRegex(js, rf'data-control"\s*:\s*"walk_{name}"')
        for cid in ("swarm_connect", "swarm_drawer", "health_explain", "health_mark_fixture",
                    "health_confirm_real", "automations_map", "automations_trace"):
            self.assertRegex(js, rf'(?:data-control"|control)\s*:\s*"{cid}"', cid)


if __name__ == "__main__":
    unittest.main()
