"""The cockpit's routes for this build group: the fix queue, which project needs attention, capacity and its two
writes, the play-test issue and producer/judge/decider (FR-FIX1-AC-9, FR-STA1-AC-15, FR-F1, FR-QTA1, FR-INS2-AC-10,
FR-JDG1). Reads write nothing; writes are signed by a person and persona and recorded; a refusal is a 400."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import insights_lens_fixture as fx  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import shared_quota  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

AINO = "Aino Example"


class RoutesTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        fx.clear()
        self.addCleanup(fx.clear)
        self.shop = self.new(title="Shop")

    def test_FR_FIX1_AC_9_and_FR_STA1_AC_15_reads(self):
        status, body, _ = self.call("GET", "/api/fixes/queue?persona=it")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["persona"], "it")
        status, _, _ = self.call("GET", "/api/fixes/queue?persona=wizard")
        self.assertEqual(status, 400)
        status, body, _ = self.call("GET", "/api/attention?persona=operations")
        self.assertEqual(status, 200, body)
        self.assertIn("line", body)
        status, body, _ = self.call("GET", f"/api/attention?persona=operations&project={self.shop.pid}")
        self.assertEqual(body["project"], self.shop.pid)

    def test_FR_F1_AC_2_capacity_read_and_mode_signed(self):
        status, body, _ = self.call("GET", "/api/capacity")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["setting"]["mode"], "shadow")
        self.assertFalse(body["quota"]["configured"])
        status, body, _ = self.call("POST", "/api/capacity/mode", {"mode": "sideways", "person": AINO,
                                                                    "persona": "it"})
        self.assertEqual(status, 400, body)
        status, body, _ = self.call("POST", "/api/capacity/mode", {"mode": "applied", "project": self.shop.pid,
                                                                    "person": AINO, "persona": "it"})
        self.assertEqual(status, 200, body)
        self.assertEqual(body["setting"]["projects"][self.shop.pid], "applied")
        self.assertTrue(factory_project(self.factory).ledger().of_kind("capacity_mode_set"))

    def test_FR_QTA1_AC_2_quota_signed(self):
        root = tempfile.mkdtemp(prefix="gf-quota-", dir=self.tmp)
        env = {k: v for k, v in os.environ.items() if k != shared_quota.ENV}
        with mock.patch.dict(os.environ, env, clear=True):
            status, body, _ = self.call("POST", "/api/capacity/quota", {"resource": "gpu-box", "slots": "two",
                                                                         "person": AINO, "persona": "it"})
            self.assertEqual(status, 400)
            status, body, _ = self.call("POST", "/api/capacity/quota", {"resource": "gpu-box", "slots": 2,
                                                                         "shared": root, "person": AINO,
                                                                         "persona": "it"})
            self.assertEqual(status, 200, body)
            self.assertEqual(body["quota"]["resources"][0]["slots"], 2)

    def test_FR_INS2_AC_10_and_FR_JDG1_playtest_issue_and_pjd(self):
        game = fx.game(self)
        status, body, _ = self.call("POST", f"/api/projects/{game.pid}/playtest/issue",
                                    {"subsystem": "ford", "text": "stuck at the gate", "person": AINO,
                                     "persona": "end_user"})
        self.assertEqual(status, 201, body)
        self.assertTrue(body["card"])
        status, body, _ = self.call("POST", f"/api/projects/{game.pid}/playtest/issue",
                                    {"subsystem": "nowhere", "text": "x", "person": AINO, "persona": "end_user"})
        self.assertEqual(status, 400)
        card = Canon(self.shop).card("approval", "Change the auth flow")
        status, body, _ = self.call("GET", f"/api/projects/{self.shop.pid}/judgement/pjd")
        self.assertEqual([c["card"] for c in body["cards"]], [card["id"]])
        status, body, _ = self.call("GET", f"/api/projects/{self.shop.pid}/judgement/pjd?card={card['id']}")
        self.assertEqual(body["card"], card["id"])
        status, _, _ = self.call("GET", f"/api/projects/{self.shop.pid}/judgement/pjd?card=C-9999")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
