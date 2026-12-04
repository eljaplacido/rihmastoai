"""FR-SET1-AC-13: the full feature set per project, each by one click. The seven items of the Set up checklist that
only opened their place (kernel/project_setup_more.py) now each have their state read from the records and a doer that
writes through the feature's own signed path, keeping that path's refusals. The IDE hand-off is tested with the IDE's
own command replaced: nothing here starts a program."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_setup import AINO, Shapes  # noqa: E402

from kernel import modules  # noqa: E402
from kernel import project_setup as setup  # noqa: E402
from kernel import project_setup_more as more  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

SEVEN = ("insights_review", "ai_tools", "posture", "outputs", "destinations", "agent_observability", "gnomon_audits")
OWNER = {"person": "Aino Example", "persona": "product_owner"}


def items(factory, pid):
    return {i["id"]: i for i in setup.checklist(factory, pid)["items"]}


def kinds(project):
    return [r["event"]["kind"] for r in project.ledger().records()]


class SetupMoreTest(Shapes):
    def test_FR_SET1_AC_13_every_item_is_done_by_one_click_through_its_own_signed_path(self):
        self.assertEqual(set(more.DOERS), set(SEVEN))
        self.assertTrue(set(SEVEN) <= set(setup.DOERS), "the checklist's doers include the seven")
        for iid in SEVEN:
            self.assertIn(iid, items(self.factory, self.new(title=f"Shape {iid}").pid))

    def test_FR_SET1_AC_13_insights_and_review_turn_on_the_module_that_shows_them(self):
        p = self.new()
        owner = modules.owner("views", "insights")
        needs = modules.needed_by(owner, modules.enabled(p))
        modules.set_modules(p, person="Aino Example", persona="it", disable=[owner, *needs], reason="off for the test")
        self.assertEqual(items(self.factory, p.pid)["insights_review"]["state"], "offered")
        self.assertEqual(items(self.factory, p.pid)["insights_review"]["action"]["kind"], "do")
        setup.do(self.factory, p.pid, "insights_review", person="Aino Example", persona="it")
        self.assertIn(owner, modules.enabled(self.factory.project(p.pid)))
        self.assertEqual(items(self.factory, p.pid)["insights_review"]["state"], "set_up")

    def test_FR_SET1_AC_13_the_recommended_posture_is_previewed_then_applied_signed_by_a_setter_only(self):
        p = self.new()
        item = items(self.factory, p.pid)["posture"]
        name = more.recommended_posture(p)
        self.assertEqual((item["state"], item["action"]["posture"]), ("offered", name))
        self.assertIn(f"{name} is recommended", item["why"])
        with self.assertRaises(ValueError):
            setup.do(self.factory, p.pid, "posture", **AINO)                # a developer chooses no posture
        setup.do(self.factory, p.pid, "posture", **OWNER)
        self.assertEqual(self.factory.project(p.pid).meta["posture"]["name"], name)
        self.assertEqual(items(self.factory, p.pid)["posture"]["state"], "set_up")
        self.assertIn("posture_changed", kinds(p))

    def test_FR_SET1_AC_13_the_outputs_proposed_for_its_audiences_are_chosen(self):
        from kernel.outputs import chosen, proposed_targets

        p = self.new()
        proposed = proposed_targets(p)
        item = items(self.factory, p.pid)["outputs"]
        self.assertEqual(item["state"], "offered")
        self.assertTrue(proposed, "a new project's audiences propose outputs")
        self.assertEqual(item["action"]["kind"], "do")
        setup.do(self.factory, p.pid, "outputs", **OWNER)
        self.assertEqual(sorted(chosen(self.factory.project(p.pid))), sorted(proposed))
        self.assertEqual(items(self.factory, p.pid)["outputs"]["state"], "set_up")

    def test_FR_SET1_AC_13_gnomon_audits_enable_the_security_audit_daily(self):
        p = self.attached()
        item = items(self.factory, p.pid)["gnomon_audits"]
        self.assertEqual((item["state"], item["action"]["kind"], item["action"]["view"]), ("offered", "do",
                                                                                          "gnomon_posture"))
        setup.do(self.factory, p.pid, "gnomon_audits", **AINO)
        self.assertIn(more.GNOMON_CHECK, cstore.enabled(self.factory.project(p.pid)))
        self.assertEqual(items(self.factory, p.pid)["gnomon_audits"]["state"], "set_up")
        self.assertIn("check_enabled", kinds(p))

    def test_FR_SET1_AC_13_destinations_are_read_from_its_files_and_checked_signed(self):
        p = self.attached()
        before = items(self.factory, p.pid)["destinations"]
        if before["state"] == "set_up":                              # its files already say where it runs
            self.assertIn("where it runs", before["why"])
            return
        self.assertEqual(before["action"]["kind"], "do")
        setup.do(self.factory, p.pid, "destinations", **AINO)
        self.assertIn("destinations_checked", kinds(p))
        self.assertEqual(items(self.factory, p.pid)["destinations"]["state"], "set_up")

    def test_FR_SET1_AC_13_agent_observability_maps_it_to_the_hub_id_read_from_its_repository(self):
        from kernel.agentobs.mapping import candidates, current

        p = self.attached()
        found = candidates(p)
        self.assertTrue(found, "an attached repository on this machine has at least its folder's name")
        item = items(self.factory, p.pid)["agent_observability"]
        self.assertEqual((item["state"], item["action"]["kind"]), ("offered", "do"))
        self.assertIn(found[0]["id"], item["why"])
        setup.do(self.factory, p.pid, "agent_observability", **AINO)
        self.assertEqual(current(self.factory.project(p.pid))["hub_project"], found[0]["id"])
        self.assertEqual(items(self.factory, p.pid)["agent_observability"]["state"], "set_up")

    def test_FR_SET1_AC_13_ai_tools_connect_the_ide_in_its_folder_or_say_why_not(self):
        idea = self.new()
        self.assertEqual(items(self.factory, idea.pid)["ai_tools"]["state"], "not_applicable")
        p = self.attached()
        ran = []
        with mock.patch("kernel.ide_connect._find", return_value="claude"), \
                mock.patch("kernel.ide_connect._claude", side_effect=lambda *a, **k: ran.append(a) or "added"):
            item = items(self.factory, p.pid)["ai_tools"]
            self.assertEqual((item["state"], item["action"]["kind"]), ("offered", "do"))
            self.assertIn("Claude Code", item["action"]["label"])
            out = setup.do(self.factory, p.pid, "ai_tools", **AINO)
        self.assertEqual(len(ran), 1, "the IDE's own command, once (replaced here)")
        self.assertIn("ide_connected", kinds(p))
        self.assertEqual(out["checklist"]["items"][[i["id"] for i in out["checklist"]["items"]].index("ai_tools")]
                         ["state"], "set_up")

    def test_FR_SET1_AC_13_ask_rihma_proposes_the_same_steps_by_rule(self):
        p = self.attached()
        answer = ask(self.factory, "set up this project", persona="product_owner", project_id=p.pid,
                     person="Aino Example")
        made = {x["args"]["item"] for x in answer.get("propose") or []
                if x.get("action") == "act" and x["args"].get("op") == "setup_step"}
        offered = {iid for iid, i in items(self.factory, p.pid).items()
                   if i["state"] == "offered" and i["action"]["kind"] == "do"}
        self.assertTrue({"posture", "gnomon_audits"} & made, answer["answer"])
        self.assertTrue(made <= offered, "Ask Rihma proposes only what the checklist offers by one click")

    def test_FR_SET1_AC_13_a_step_is_never_proposed_to_a_persona_its_own_path_refuses(self):
        p = self.attached()
        offered = {iid for iid, i in items(self.factory, p.pid).items()
                   if i["state"] == "offered" and i["action"]["kind"] == "do"}
        self.assertTrue({"posture", "outputs", "agent_observability"} <= offered, offered)
        refused = {"developer": {"posture"}, "product_owner": {"agent_observability"},
                   "operations": {"posture", "outputs", "agent_observability"}}
        for persona, never in refused.items():
            with self.subTest(persona=persona):
                answer = ask(self.factory, "set up this project", persona=persona, project_id=p.pid,
                             person="Aino Example")
                made = {x["args"]["item"] for x in answer.get("propose") or []
                        if x.get("action") == "act" and x["args"].get("op") == "setup_step"}
                self.assertFalse(made & never, f"{persona} is offered {made & never}")
                self.assertIn("persona", answer["answer"], "it says whose step it is")
                for iid in never:
                    item = items(self.factory, p.pid)[iid]
                    self.assertNotIn(persona, item["may"], iid)
                    self.assertIn(item["label"], answer["answer"], "the step refused is named with whose it is")
        for iid in offered:      # the checklist says who may do each one-click step it offers
            self.assertIn("may", items(self.factory, p.pid)[iid], iid)

if __name__ == "__main__":
    unittest.main()
