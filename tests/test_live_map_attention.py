"""The Live map's live state and "things need you" (FR-LMP1, kernel/mycelium_spec.py, kernel/map_attention.py,
kernel/mycelium_chat.py): the spec node says what is verified and untested and what the repository proposed, every
node that needs you has its place to fix it and why, and Ask Rihma says the same list with Take me there.

Every project, contract and alignment scan here is invented in a temporary home; the local agents' sessions are a
stand-in (no trace found), so nothing reads the person's own home.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import assistant, map_attention, mycelium, mycelium_chat  # noqa: E402
from kernel.canon import Canon  # noqa: E402

NO_TRACE = {"measured": False, "sessions": [], "cannot_see": ["no local Claude Code, Cursor or Codex trace found"]}


def contract(*criteria: str) -> dict:
    reqs: dict[str, list] = {}
    for cid in criteria:
        reqs.setdefault(cid.rsplit("-AC-", 1)[0], []).append(
            {"id": cid, "given": "g", "when": "w", "then": "t", "check": {"kind": "test"}})
    return {"requirements": [{"id": r, "statement": f"{r} holds", "acceptance": acs} for r, acs in reqs.items()],
            "tasks": [{"id": "T-001", "title": "All", "criteria": list(criteria)}]}


def scan(*items: tuple[str, str]) -> dict:
    return {"proposal": {"items": [{"id": i, "group": g, "fingerprint": f"fp-{i}",
                                    "proposal": {"id": f"R-{i}", "statement": "proposed", "refs": []}}
                                   for i, g in items]}}


class LiveMapCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        for target, value in (("kernel.agent_sessions.project_view", NO_TRACE), ("kernel.mycelium._repo_files", [])):
            patcher = mock.patch(target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.p = self.new(title="Loans")

    def nodes(self, project=None) -> dict:
        return {n["id"]: n for n in mycelium.graph(project or self.p)["nodes"]}

    def with_tests(self, names: list[str]):
        """The project's own tests, as main names them."""
        self.p.path("repo.git").mkdir(parents=True, exist_ok=True)
        return mock.patch("kernel.status._main_test_names", return_value=names)

    def adopted(self, alignment: dict | None = None):
        p = self.new(title="Shop")
        p.update_meta(source_kind="adopted", upstream=str(self.tmp / "shop"))
        if alignment is not None:
            p.write("alignment/scan.json", alignment)
        return p


class SpecNodeTest(LiveMapCase):
    def test_FR_LMP1_AC_1_the_spec_node_says_verified_and_untested_and_needs_you_when_criteria_are_untested(self):
        self.p.write("contract.json", contract("R-1-AC-1", "R-1-AC-2", "R-2-AC-1"))
        with self.with_tests(["test_R_1_AC_1_works"]):
            self.assertEqual(self.nodes()["spec"]["sub"], "2 reqs · 0 verified · 1 with a test · 2 untested")
        self.p.log("gate", {"task": "T-001", "verdict": "passed", "round": 1})
        self.p.log("merged", {"task": "T-001", "warranted": "passed", "revision": "abc123"})
        with self.with_tests(["test_R_1_AC_1_works", "test_R_1_AC_2_works"]):
            spec = self.nodes()["spec"]
        self.assertEqual(spec["sub"], "2 reqs · 2 verified · 1 untested")
        self.assertEqual(spec["state"], "attention")
        self.assertEqual(spec["route"], f"#/p/{self.p.pid}/spec")
        self.assertIn("Write tests for 1 untested criterion", spec["why_missing"])
        self.assertEqual(spec["metrics"]["criteria"], {"verified": 2, "claimed": 0, "untested": 1})
        with self.with_tests(["test_R_1_AC_1_a", "test_R_1_AC_2_a", "test_R_2_AC_1_a"]):
            calm = self.nodes()["spec"]
            listed = [i["id"] for i in map_attention.needs_you(self.p)]
        self.assertEqual((calm["state"], calm["why_missing"]), ("healthy", None))      # all proven: nothing to do
        self.assertEqual(calm["sub"], "2 reqs · 3 verified · 0 untested")
        self.assertNotIn("spec", listed)

    def test_FR_LMP1_AC_1_criteria_whose_tests_cannot_be_read_are_not_measured_never_zero_or_untested(self):
        self.p.write("contract.json", contract("R-1-AC-1"))
        spec = self.nodes()["spec"]                       # no repository of its own to read tests from
        self.assertEqual(spec["sub"], "1 req · criteria not measured")
        self.assertEqual(spec["state"], "healthy")
        self.assertEqual(spec["metrics"]["criteria"], "not measured")
        self.assertNotIn("0 verified", spec["sub"])

    def test_FR_LMP1_AC_1_requirements_proposed_from_the_repository_wait_on_you_with_alignment_as_the_place(self):
        shop = self.adopted(scan(("A-1", "requirements"), ("A-2", "requirements"), ("A-3", "gaps")))
        spec = self.nodes(shop)["spec"]
        self.assertEqual(spec["state"], "attention")
        self.assertEqual(spec["sub"], "No contract · 2 requirements proposed · 1 open gap")
        self.assertTrue(spec["why_missing"].startswith("Accept 2 requirements proposed from your repository"))
        self.assertEqual(spec["route"], f"#/p/{shop.pid}/align")
        self.assertEqual((spec["metrics"]["proposed"], spec["metrics"]["open_gaps"]), (2, 1))

    def test_FR_LMP1_AC_1_no_contract_and_no_reading_offers_read_the_repository(self):
        shop = self.adopted()
        spec = self.nodes(shop)["spec"]
        self.assertEqual(spec["state"], "missing")
        self.assertIn("Read the repository", spec["why_missing"])
        self.assertEqual((spec["route"], spec["metrics"]["next_op"]), (f"#/p/{shop.pid}/align", "align_scan"))
        own = self.nodes()["spec"]                        # a project Rihmasto builds itself: its intake
        self.assertEqual(own["state"], "missing")
        self.assertIn("finish the intake", own["why_missing"])

    def test_FR_LMP1_AC_1_gaps_a_person_accepted_no_longer_ask_for_a_decision(self):
        shop = self.adopted(scan(("A-1", "gaps"), ("A-2", "gaps")))
        self.assertIn("Decide 2 open alignment gaps", self.nodes(shop)["spec"]["why_missing"])
        shop.write("alignment/decisions.json", {"A-1": {"verdict": "accept", "fingerprint": "fp-A-1", "group": "gaps"}})
        self.assertIn("Decide 1 open alignment gap:", self.nodes(shop)["spec"]["why_missing"])
        shop.write("alignment/decisions.json", {k: {"verdict": "accept", "fingerprint": f"fp-{k}", "group": "gaps"}
                                                for k in ("A-1", "A-2")})
        spec = self.nodes(shop)["spec"]
        self.assertNotIn("Decide", spec["why_missing"] or "")
        self.assertEqual(spec["metrics"]["open_gaps"], 0)

    def test_FR_LMP1_AC_1_a_scan_that_holds_only_gaps_needs_you_and_says_the_gaps(self):
        shop = self.adopted(scan(("A-1", "gaps"), ("A-2", "gaps")))
        spec = self.nodes(shop)["spec"]
        self.assertEqual(spec["state"], "attention")
        self.assertEqual(spec["sub"], "No contract yet · 2 open gaps")
        self.assertTrue(spec["why_missing"].startswith("Decide 2 open alignment gaps"))
        self.assertEqual(spec["route"], f"#/p/{shop.pid}/align")

    def test_FR_LMP1_AC_1_every_node_that_needs_you_has_its_place_and_why(self):
        Canon(self.p).card("question", "Which region first?")
        items = map_attention.needs_you(self.p)
        graph_ids = [n["id"] for n in mycelium.graph(self.p)["nodes"] if n["state"] in ("attention", "missing")]
        self.assertEqual(sorted(i["id"] for i in items), sorted(graph_ids))
        states = [i["state"] for i in items]
        self.assertEqual(states, sorted(states, key=("attention", "missing").index))   # attention first
        for i in items:
            self.assertTrue(i["route"].startswith(f"#/p/{self.p.pid}/"), i)
            self.assertTrue(i["why_missing"] or i["state"] == "attention", i)
            self.assertIn(i["layer_word"], ("your IDE and tools", "Rihmasto", "where it runs"))


class LiveMapChatTest(LiveMapCase):
    def test_FR_LMP1_AC_2_ask_rihma_says_the_views_list_with_take_me_there_and_proposals_by_rule(self):
        shop = self.adopted()
        Canon(shop).card("question", "Which region first?")
        for q in ("what needs me on the live map?", "things need you", "what does the visual map say?",
                  "blind spots on the map"):
            got = assistant.ask(self.factory, q, persona="developer", project_id=shop.pid)
            self.assertEqual(got["sources"], ["the live map"], (q, got["answer"]))
            self.assertEqual(got["navigate"], {"route": f"#/p/{shop.pid}/map", "control": "map_attention"}, q)
            self.assertEqual(got["map_attention"], map_attention.needs_you(shop), q)   # the view's own list
            for i in got["map_attention"]:
                self.assertIn(f"- {i['label']} (", got["answer"])
                self.assertIn(f"Open: {i['route']}", got["answer"])
            self.assertIn("not connected yet (a blind spot, not a failure)", got["answer"])
            ops = [p["args"]["op"] for p in got["propose"]]
            self.assertIn("align_scan", ops, q)              # the spec was never read from the repository
            self.assertIn("ide_connect", ops, q)             # no IDE or terminal agent trace
            self.assertEqual(got["by"], "rule")

    def test_FR_LMP1_AC_2_nothing_needs_you_only_when_the_list_is_empty(self):
        calm = {"nodes": [{"id": "hitl", "layer": "core", "label": "People in the loop", "sub": "No blockers waiting",
                           "state": "healthy", "route": "#/p/x/loop"}]}
        with mock.patch("kernel.mycelium.graph", return_value=calm):
            got = mycelium_chat.answer(self.factory, "what needs me on the live map?", self.p, "developer")
        self.assertIn("Nothing on Loans's Live map needs you right now", got["answer"])
        self.assertEqual(got["propose"], [])
        self.assertIsNone(mycelium_chat.answer(self.factory, "what needs me?", self.p, "developer"))   # the Inbox's
        self.assertEqual(json.loads(json.dumps(got))["map_attention"], [])

    def test_FR_LMP1_AC_2_where_or_what_the_live_map_is_and_the_inbox_question_keep_their_own_answers(self):
        shop = self.adopted()
        for q in ("what is the live map?", "where is the agent map?", "open the live map", "show me the live map",
                  "which things need me today?", "the thing that needs me most"):
            got = assistant.ask(self.factory, q, persona="developer", project_id=shop.pid)
            self.assertNotEqual(got["sources"], ["the live map"], (q, got["answer"]))
            self.assertNotIn("map_attention", got, q)
            self.assertNotEqual((got.get("navigate") or {}).get("control"), "map_attention", (q, got["answer"]))
            self.assertEqual(got["propose"], [], q)
            self.assertFalse(mycelium_chat.asks(q), q)
        for q in ("what is the live map?", "where is the agent map?", "open the live map"):
            got = assistant.ask(self.factory, q, persona="developer", project_id=shop.pid)
            self.assertEqual(got["navigate"]["route"], f"#/p/{shop.pid}/map", q)    # the map's own explanation

if __name__ == "__main__":
    import unittest

    unittest.main()
