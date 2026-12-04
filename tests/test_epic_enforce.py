"""FR-S2-AC-5: "work belongs to an epic" is one of Rihmasto's conventions, Off, Advise or Enforce per project and
for all projects, with the existing preview, Inbox card and repo gate.

On a copy of the demo's shipment webhook (a project Rihmasto builds; this convention is Advise by default for every
kind of project, so nobody's project gets a new card until a person raises it) with a saved scan of its own
items (tests/epic_fakes.py): the convention finds the requirements and own items under no epic and the merged tasks
under an epic not accepted; Advise opens no card, Enforce opens one card of kind structure, withdrawn once the work is
under an accepted epic; the platform's level for projects Rihmasto builds is followed until the project sets its own;
Ask Rihma says the level and proposes a change, previewed first.
"""

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from acc_fakes import WEBHOOK, copy_home, pid_of  # noqa: E402
from epic_fakes import own_scan  # noqa: E402

from kernel import assistant, epics, epics_accept  # noqa: E402
from kernel import structure_cards as cards  # noqa: E402
from kernel import structure_policy as sp  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.store import Factory  # noqa: E402

PO = {"person": "Pia Product", "persona": "product_owner"}


class EpicEnforceTest(unittest.TestCase):
    def setUp(self):
        if shutil.which("git") is None:
            raise unittest.SkipTest("git is needed to build the demo home")
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-epic-enforce-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.factory = Factory(copy_home(self.tmp))
        self.p = self.factory.project(pid_of(self.factory, WEBHOOK))
        own_scan(self.p)

    def card(self, state: str = "open") -> list:
        return [c for c in Canon(self.p).cards(state=state, kind=cards.KIND)
                if (c.get("refs") or {}).get("structure") == "epic_links"]

    def test_FR_S2_AC_5_advise_opens_no_card_enforce_opens_one_and_it_goes_when_the_work_is_under_accepted_epics(self):
        found = [f["title"] for f in sp.findings(self.p)["epic_links"]]
        self.assertEqual(found, ["R-1 is under no epic", "R-2 is under no epic", "R-3 is under no epic",
                                 "S-3 (own item) is under no epic"])
        row = sp.row(self.factory, self.p, "epic_links")
        self.assertEqual((row["level"], row["scope"], row["label"]), ("advise", "default", "Work belongs to an epic"))
        self.assertEqual(sp.row(self.factory, None, "epic_links", kind="own")["level"], "advise")
        cards.sync(self.factory, self.p)
        self.assertEqual(self.card(), [])                       # warn first: no card, no gate line by default
        gate = sp.gate_part(self.factory, self.p) or {"enforced": []}
        self.assertNotIn("epic_links", [x["convention"] for x in gate["enforced"]])
        sp.set_levels(self.factory, self.p, {"epic_links": "advise"}, reason="we are still sorting the epics", **PO)
        self.assertEqual(self.card(), [])
        out = sp.set_levels(self.factory, self.p, {"epic_links": "enforce"}, reason="every story has its epic", **PO)
        [opened] = self.card()
        self.assertEqual(out["cards"]["opened"], [opened["id"]])
        self.assertEqual(opened["payload"]["count"], 4)
        self.assertIn("Work belongs to an epic", opened["title"])
        logged = self.p.ledger().of_kind("structure_set")[-1]["event"]["payload"]
        self.assertEqual((logged["changes"][0]["convention"], logged["reason"]),
                         ("epic_links", "every story has its epic"))
        epics.add(self.p, title="Incoming stock is right", requirements=["R-1", "R-2", "R-3"], **PO)
        left = [f["title"] for f in sp.findings(self.p)["epic_links"]]
        self.assertIn("T-001 is merged under E-1, which is not accepted yet", left)
        self.assertNotIn("R-1 is under no epic", left)
        epics_accept.accept(self.p, "E-1", **PO)
        from kernel import epics_own

        epics_own.link_own(self.p, "CHECKOUT", "E-1", **PO)
        epics_own.link_own(self.p, "Alerts", "E-1", **PO)
        self.assertEqual([f["title"] for f in sp.findings(self.p)["epic_links"]],
                         ["S-3 (own item) is under no epic"])
        cards.sync(self.factory, self.p)
        [renewed] = self.card()                                  # what it covers changed: a new card asks again
        self.assertEqual(renewed["payload"]["count"], 1)
        self.assertEqual(sp.gate_part(self.factory, self.p)["enforced"][-1],
                         {"convention": "epic_links", "label": "Work belongs to an epic", "open": 1})

    def test_FR_S2_AC_5_the_platform_level_is_followed_until_the_project_sets_its_own(self):
        sp.set_levels(self.factory, None, {"epic_links": "off"}, reason="epics are optional here", kind="built", **PO)
        row = sp.row(self.factory, self.p, "epic_links")
        self.assertEqual((row["level"], row["scope"]), ("off", "platform"))
        sp.set_levels(self.factory, self.p, {"epic_links": "advise"}, reason="this one has epics", **PO)
        row = sp.row(self.factory, self.p, "epic_links")
        self.assertEqual((row["level"], row["scope"], row["platform"]["level"]), ("advise", "project", "off"))
        sp.set_levels(self.factory, self.p, {"epic_links": "inherit"}, reason="as all projects", **PO)
        self.assertEqual(sp.row(self.factory, self.p, "epic_links")["scope"], "platform")
        tree = epics.tree(self.p)
        self.assertEqual((tree["epic_links"]["level"], tree["epic_links"]["scope"]), ("off", "platform"))

    def test_FR_S2_AC_5_ask_rihma_says_the_level_and_proposes_a_change_previewed_first(self):
        def ask(question: str, persona: str = "product_owner") -> dict:
            return assistant.ask(self.factory, question, persona=persona, project_id=self.p.pid, view="board",
                                 person="Pia Product")

        said = ask("is work under epics enforced here?")
        self.assertIn("Work belongs to an epic is Advise here (Rihmasto's default): 4 open", said["answer"])
        self.assertEqual(said["propose"], [])
        out = ask("set epic links to enforce because every story has its epic")
        [prop] = out["propose"]
        self.assertEqual((prop["action"], prop["args"]["levels"], prop["args"]["reason"]),
                         ("structure_set", {"epic_links": "enforce"}, "every story has its epic"))
        self.assertIn("Work belongs to an epic: Advise to Enforce for this project", out["answer"])
        self.assertEqual(self.p.ledger().of_kind("structure_set"), [])       # a proposal writes nothing
        self.assertEqual(ask("set epic links to enforce", persona="end_user")["propose"], [])


if __name__ == "__main__":
    unittest.main()
