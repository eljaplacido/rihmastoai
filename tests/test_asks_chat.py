"""Ask Rihma places a self-hosted runner label on the machine it runs on (FR-AUM1, FR-CNX1): the map's runner band
asks "Add the runner label X to the machine it runs on", and the answer proposes the label added to a listed machine
(its other labels kept), or this computer, signed; a label a machine carries already is said with that machine.

The fixtures are generic: machines named laptop and build-server added in a temporary home.
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from console_fakes import PERSON  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import asks_chat, machines  # noqa: E402
from kernel.assistant import ask  # noqa: E402

BAND = "Add the runner label build-box to the machine it runs on"


def adds(out):
    """Each machine the answer proposes to add or change, with its labels (this computer may come as the CI runner's
    register_machine of kernel/connect_chat.py, its label said alone)."""
    out_ = []
    for p in out["propose"]:
        a = p.get("args") or {}
        if p["action"] == "machine_add" or a.get("op") == "register_machine":
            labels = a.get("labels")
            out_.append((a["name"], [labels] if isinstance(labels, str) else labels))
    return out_


class RunnerLabelTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)
        machines.add(self.factory, {"name": "laptop", "reach": "hand", "labels": ["gpu"]}, person=PERSON,
                     persona="developer")
        machines.add(self.factory, {"name": "build-server", "reach": "ssh", "address": "build-server"},
                     person=PERSON, persona="developer")
        here = mock.patch("socket.gethostname", return_value="desk-one")
        here.start()
        self.addCleanup(here.stop)

    def test_FR_AUM1_AC_1_the_runner_bands_words_propose_each_listed_machine_and_this_computer(self):
        p = self.new(title="Loans")
        for project in (None, p.pid):
            out = ask(self.factory, BAND, persona="developer", project_id=project)
            self.assertEqual(out["by"], "rule", out)
            self.assertNotIn("I can only point the way", out["answer"])
            got = adds(out)
            self.assertIn(("laptop", ["gpu", "build-box"]), got, out["propose"])        # its own labels kept
            self.assertIn(("build-server", ["build-box"]), got)
            self.assertIn(("desk-one", ["build-box"]), got, "this computer, reached by hand")
            self.assertIn("build-box", out["answer"])

    def test_FR_AUM1_AC_1_a_named_listed_machine_gets_the_label_with_its_other_labels_kept(self):
        for q in ("add the runner label build-box to laptop", "put the runner label build-box on the machine laptop"):
            out = asks_chat.answer(self.factory, q, None, "developer")
            self.assertEqual(adds(out), [("laptop", ["gpu", "build-box"])], q)
            self.assertEqual(out["propose"][0]["args"].get("reach"), None, "only its labels change")
        out = asks_chat.answer(self.factory, "add the runner label build-box to this computer", None, "developer")
        self.assertEqual(adds(out), [("desk-one", ["build-box"])])

    def test_FR_AUM1_AC_1_a_label_a_machine_carries_already_is_said_with_that_machine(self):
        machines.add(self.factory, {"name": "build-server", "labels": ["build-box"]}, person=PERSON,
                     persona="developer")
        for q in (BAND, "which machine runs the runner label build-box?", "add the runner label build-box to laptop"):
            out = asks_chat.answer(self.factory, q, None, "developer")
            self.assertIn("build-server", out["answer"], q)
            self.assertIn("already", out["answer"], q)
            self.assertEqual(adds(out), [], q)

    def test_FR_AUM1_AC_1_which_machine_runs_a_label_no_machine_carries_offers_where_to_add_it(self):
        out = asks_chat.answer(self.factory, "which machine runs the runner label build-box?", None, "developer")
        self.assertIn("No machine in your list carries", out["answer"])
        self.assertIn(("laptop", ["gpu", "build-box"]), adds(out))


if __name__ == "__main__":
    unittest.main()
