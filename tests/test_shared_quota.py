"""Leases and quotas shared across homes (FR-QTA1): off by default, a fair split by yield with a floor of one slot,
an expired lease freed, the lane lease wrapped in a slot, IT's signed setting, the panel's view and Ask Rihma."""

import datetime as dt
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import shared_quota as sq  # noqa: E402
from kernel import yield_chat  # noqa: E402
from kernel.learn import factory_project  # noqa: E402
from kernel.store import FixedClock  # noqa: E402

AINO = "Aino Example"


class QuotaTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.clock = FixedClock(dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.factory.clock = self.clock
        self.root = Path(tempfile.mkdtemp(prefix="gf-quota-", dir=self.tmp))
        env = {k: v for k, v in os.environ.items() if k != sq.ENV}
        self.env = mock.patch.dict(os.environ, env, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    def quota(self, n):
        sq._write(self.root / "quota.json", {"resources": {"gpu-box": {"slots": n}}})

    def test_FR_QTA1_AC_1_off_by_default_nothing_changes(self):
        self.assertIsNone(sq.folder(self.factory))
        with sq.held("lane-1"):
            pass
        v = sq.view(self.factory)
        self.assertFalse(v["configured"])
        self.assertIn("No shared quota", v["said"])

    def test_FR_QTA1_AC_1_fair_split_with_a_floor_of_one(self):
        self.assertEqual(sq.shares(4, {"a": None, "b": None}), {"a": 2, "b": 2})
        self.assertEqual(sq.shares(4, {"a": 3.0, "b": 1.0}), {"a": 3, "b": 1})
        self.assertEqual(sq.shares(2, {"a": 100.0, "b": 0.1})["b"], 1)
        # largest-remainder distributes every slot when len(asking) <= total
        self.assertEqual(sum(sq.shares(3, {"a": None, "b": None}).values()), 3)
        self.assertEqual(sq.shares(5, {"a": 3.0, "b": 1.0}), {"a": 4, "b": 1})
        s = sq.shares(4, {"a": 100.0, "b": 0.1, "c": 0.1})
        self.assertEqual(s, {"a": 2, "b": 1, "c": 1})

    def test_FR_QTA1_AC_1_idle_home_after_release_does_not_throttle_another(self):
        self.quota(4)
        sq.acquire(self.root, "home-a", "a1")
        sq.release(self.root, "home-a", "a1")
        sq.acquire(self.root, "home-b", "b1")
        sq.acquire(self.root, "home-b", "b2")
        sq.acquire(self.root, "home-b", "b3")     # home-a is idle: home-b may take slots 3 and 4
        sq.acquire(self.root, "home-b", "b4")
        with self.assertRaises(sq.QuotaFull):
            sq.acquire(self.root, "home-b", "b5")

    def test_FR_QTA1_AC_1_lane_lease_waits_for_shared_quota_slot(self):
        import threading

        from kernel.lanes import Lanes

        self.quota(1)
        sq.acquire(self.root, "home-other", "other-1")

        def free_later():
            time.sleep(0.08)
            sq.release(self.root, "home-other", "other-1")

        t = threading.Thread(target=free_later, daemon=True)
        t.start()
        with mock.patch.dict(os.environ, {sq.ENV: str(self.root), "GF_LANES": str(self.tmp / "lanes")}):
            lanes = Lanes(self.tmp / "lanes", size=2)
            with lanes.lease("cell-wait", wait=2.0, poll=0.02):
                self.assertEqual(sq.view(self.factory)["resources"][0]["taken"], 1)
        t.join(timeout=2)

    def test_FR_QTA1_AC_2_set_quota_does_not_persist_unwritable_or_overridden_folder(self):
        bad = self.tmp / "not-a-dir"
        bad.write_text("file", encoding="utf-8")
        with self.assertRaises((sq.QuotaRefused, OSError)):
            sq.set_quota(self.factory, "gpu-box", 2, person=AINO, persona="it", shared=str(bad))
        self.assertIsNone(sq.folder(self.factory), "failed set_quota must not persist broken path")
        other = Path(tempfile.mkdtemp(prefix="gf-quota-other-", dir=self.tmp))
        with mock.patch.dict(os.environ, {sq.ENV: str(self.root)}):
            with self.assertRaises(sq.QuotaRefused):
                sq.set_quota(self.factory, "gpu-box", 2, person=AINO, persona="it", shared=str(other))
        self.assertIsNone(sq.folder(self.factory), "env override refusal must not write capacity.json")

    def test_FR_QTA1_AC_1_two_homes_share_slots_and_an_expired_lease_frees(self):
        self.quota(2)
        sq.acquire(self.root, "home-a", "a1")
        sq.acquire(self.root, "home-b", "b1")
        with self.assertRaises(sq.QuotaFull):
            sq.acquire(self.root, "home-a", "a2")
        sq.release(self.root, "home-b", "b1")
        with mock.patch.object(time, "time", return_value=time.time() + sq.TTL_S + 5):
            sq.acquire(self.root, "home-b", "b2")     # home-a's lease expired: its slot is free
            sq.acquire(self.root, "home-a", "a3")

    def test_FR_QTA1_AC_1_the_lane_lease_holds_a_slot(self):
        from kernel.lanes import Lanes

        self.quota(1)
        with mock.patch.dict(os.environ, {sq.ENV: str(self.root), "GF_LANES": str(self.tmp / "lanes")}):
            lanes = Lanes(self.tmp / "lanes", size=2)
            with lanes.lease("cell-1"):
                v = sq.view(self.factory)
                self.assertEqual(v["resources"][0]["taken"], 1)
            self.assertEqual(sq.view(self.factory)["resources"][0]["taken"], 0)

    def test_FR_QTA1_AC_1_a_held_slot_is_heartbeated_past_the_ttl(self):
        from kernel.lanes import Lanes

        self.quota(1)
        clock = [time.time()]
        env = {sq.ENV: str(self.root), "RIHMASTO_HOME": str(self.factory.home)}
        with mock.patch.dict(os.environ, env), mock.patch.object(sq, "BEAT_S", 0.02), \
                mock.patch.object(time, "time", side_effect=lambda: clock[0]):
            with Lanes(self.tmp / "lanes", size=2).lease("cell-1"):
                clock[0] += sq.TTL_S + 5                     # a build longer than the lease's time to live
                path = self.root / "leases" / f"{sq.home_id(self.factory.home)}.json"
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline and not any(
                        float(h.get("beat") or 0) >= clock[0] for h in sq._read(path, {}).get("held") or []):
                    time.sleep(0.02)
                with self.assertRaises(sq.QuotaFull):        # still held: another home gets no slot
                    sq.acquire(self.root, "home-b", "b1")
            sq.acquire(self.root, "home-b", "b2")            # released at the end of the lease

    def test_FR_QTA1_AC_2_it_s_platform_folder_and_the_yield_reach_the_lane_lease(self):
        from kernel.lanes import Lanes
        from test_yield_sched import runs

        runs(self.new(title="Shop"), "good-model", 9, 1)
        sq.set_quota(self.factory, "gpu-box", 1, person=AINO, persona="it", shared=str(self.root))
        with mock.patch.dict(os.environ, {"RIHMASTO_HOME": str(self.factory.home)}):
            self.assertNotIn(sq.ENV, os.environ)
            with Lanes(self.tmp / "lanes", size=2).lease("cell-1"):
                row = sq.view(self.factory)["resources"][0]
                self.assertEqual((row["taken"], row["holders"][0]["mine"]), (1, True))
                lease = sq._read(self.root / "leases" / f"{sq.home_id(self.factory.home)}.json", {})
                self.assertGreater(lease["yield"], 0, "the home's yield goes into the fair split")
            self.assertEqual(sq.view(self.factory)["resources"][0]["taken"], 0)

    def test_FR_QTA1_AC_2_it_sets_the_quota_signed_and_recorded(self):
        from kernel import teams

        with mock.patch.object(teams, "is_solo", return_value=False):
            with self.assertRaises(sq.QuotaRefused):
                sq.set_quota(self.factory, "gpu-box", 2, person=AINO, persona="developer", shared=str(self.root))
            out = sq.set_quota(self.factory, "gpu-box", 2, person=AINO, persona="it", shared=str(self.root))
        self.assertTrue(out["quota"]["configured"])
        self.assertEqual(out["quota"]["resources"][0]["slots"], 2)
        self.assertTrue(factory_project(self.factory).ledger().of_kind("shared_quota_set"))
        self.assertNotIn(str(self.factory.home), (self.root / "quota.json").read_text(encoding="utf-8"))

    def test_FR_QTA1_AC_3_ask_rihma_says_who_holds_and_proposes_the_quota(self):
        got = yield_chat.answer(self.factory, "who holds the gpu box?", None, "it")
        self.assertIn("No shared quota", got["answer"])
        sq.set_quota(self.factory, "gpu-box", 2, person=AINO, persona="it", shared=str(self.root))
        sq.acquire(self.root, sq.home_id(self.factory.home), "cell-1")
        got = yield_chat.answer(self.factory, "who holds the gpu box?", None, "it")
        self.assertIn("this home", got["answer"])
        prop = yield_chat.answer(self.factory, "share the gpu-box with 3 slots", None, "it")
        act = [p for p in prop["propose"] if p["action"] == "act"]
        self.assertEqual(act[0]["args"]["call"]["body"], {"resource": "gpu-box", "slots": 3})


if __name__ == "__main__":
    unittest.main()
