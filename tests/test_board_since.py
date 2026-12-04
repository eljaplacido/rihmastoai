"""What changed on the Board since yesterday, or this week (FR-STA1-AC-17).

Scans kept with a fake clock: each leaves a digest, the newest scan older than a day survives many rescans, and
``since`` gives the new, moved and closed cards against the right baseline; one scan alone is not measured. The
route and Ask Rihma say the same, and the development trace keeps "what did the agents do since yesterday?".
Every card here is invented.
"""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import board_fakes as bf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import board_facts_chat, project_scan, scan_history  # noqa: E402
from kernel.store import FixedClock  # noqa: E402


def keep(project, cards):
    """A scan kept as kernel/project_scan.py keeps one: numbered, its digest appended, old scans pruned."""
    cols = ("backlog", "in_progress", "review", "done")
    doc = {"at": project.factory.clock.stamp(), "cards": cards, "structure": {}, "missing": [],
           "counts": {c: sum(1 for x in cards if x["column"] == c) for c in cols}}
    return project_scan._keep(project, doc)


A = bf.card("own-a", "S1-1", "Log in", "backlog")
B = bf.card("own-b", "S1-2", "Remember the device", "backlog")
C = bf.card("own-c", "S1-3", "Report export", "in_progress")


class SinceTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.factory.clock = FixedClock("2026-12-01T08:00:00Z")
        self.p = self.factory.new_project("Bookings", mode="mixed", maturity="demo")

    def test_FR_STA1_AC_17_one_scan_alone_is_not_measured_never_zeros(self):
        out = scan_history.since(self.p)
        self.assertFalse(out["measured"])
        self.assertIn("never scanned", out["why"])
        keep(self.p, [A, B])
        out = scan_history.since(self.p)
        self.assertFalse(out["measured"])
        self.assertEqual(out["why"], "one scan kept: the next scan gives a comparison")
        self.assertNotIn("new", out)
        self.assertEqual(scan_history.badges(out), {})

    def test_FR_STA1_AC_17_new_moved_and_closed_cards_against_a_day_old_baseline(self):
        first = keep(self.p, [A, B, C])
        self.factory.clock.advance(hours=20)
        keep(self.p, [A, dict(B, column="review"), C])
        self.factory.clock.advance(hours=6)
        d = bf.card("own-d", "S1-4", "Report filters", "in_progress")
        last = keep(self.p, [dict(A, column="in_progress"), dict(B, column="review"), d])
        out = scan_history.since(self.p, 24)
        self.assertTrue(out["measured"])
        self.assertEqual(out["baseline"]["id"], first["id"])          # the newest scan at least a day older
        self.assertTrue(out["baseline"]["old_enough"])
        self.assertEqual(out["latest"]["id"], last["id"])
        self.assertEqual([c["code"] for c in out["new"]], ["S1-4"])
        self.assertEqual({c["code"]: c["from"] for c in out["moved"]}, {"S1-1": "backlog", "S1-2": "backlog"})
        self.assertEqual([(c["code"], c["gone"]) for c in out["closed"]], [("S1-3", True)])
        self.assertEqual(out["delta"]["backlog"], -2)
        self.assertEqual(scan_history.badges(out)["own-d"], "new")
        self.assertEqual(scan_history.badges(out)["own-a"], "moved from backlog")
        week = scan_history.since(self.p, 168)                        # nothing a week old: the oldest, said so
        self.assertEqual(week["baseline"]["id"], first["id"])
        self.assertFalse(week["baseline"]["old_enough"])
        self.assertIn("compared with the oldest scan kept", week["baseline"]["said"])

    def test_FR_STA1_AC_17_a_day_old_scan_survives_pruning_after_twelve_rescans(self):
        first = keep(self.p, [A])
        self.factory.clock.advance(hours=25)
        for _ in range(12):
            keep(self.p, [A, B])
            self.factory.clock.advance(minutes=10)
        kept = project_scan._numbers(self.p)
        self.assertIn(int(first["id"].split("-")[1]), kept)            # the day-old baseline is still there
        self.assertLessEqual(len(kept), project_scan.KEEP + 1)
        out = scan_history.since(self.p, 24)
        self.assertEqual(out["baseline"]["id"], first["id"])
        self.assertEqual([c["code"] for c in out["new"]], ["S1-2"])
        self.assertLessEqual(len(scan_history.read(self.p)), scan_history.MAX_DIGESTS)

    def test_FR_STA1_AC_17_ask_rihma_says_what_changed_and_leaves_the_agents_question_alone(self):
        from kernel import assistant

        keep(self.p, [A, B])
        self.factory.clock.advance(hours=25)
        keep(self.p, [dict(A, column="in_progress"), B, C])
        out = assistant.ask(self.factory, "what changed on the board since yesterday?", persona="developer",
                            project_id=self.p.pid)
        self.assertEqual(out["by"], "rule")
        self.assertIn("1 new, 1 moved", out["answer"])
        self.assertIn("Next: open S1-3 (in progress)", out["answer"])
        self.assertEqual(out["navigate"]["control"], "board_since")
        week = board_facts_chat.since(self.factory, self.p, "developer", "what's new on the board this week?")
        self.assertIn("this week", week["answer"])
        fi = assistant.ask(self.factory, "mitä uutta taululla?", persona="developer", project_id=self.p.pid)
        self.assertEqual(fi["navigate"]["control"], "board_since")
        self.assertIn("1 new", fi["answer"])
        fi_week = assistant.ask(self.factory, "mitä uutta taululla tällä viikolla?", persona="developer",
                                project_id=self.p.pid)
        self.assertEqual(fi_week["navigate"]["control"], "board_since")
        self.assertIn("this week", fi_week["answer"])
        self.assertIsNone(board_facts_chat.since(self.factory, self.p, "developer",
                                                 "what did the agents do since yesterday?"))
        agents = assistant.ask(self.factory, "what did the agents do since yesterday?", persona="developer",
                               project_id=self.p.pid)
        self.assertNotEqual(agents["navigate"].get("control") if agents.get("navigate") else None, "board_since")
        self.factory.clock.advance(days=2)
        stale = board_facts_chat.since(self.factory, self.p, "developer", "what changed on the board since yesterday?")
        self.assertIn("scan now", stale["answer"])
        self.assertEqual(stale["propose"][0]["args"]["op"], "scan_project")


class RouteTest(CockpitTestCase):
    def test_FR_STA1_AC_17_the_route_and_the_chat_agree(self):
        p = self.new(title="Bookings")
        keep(p, [A, B])
        self.factory.clock.advance(hours=25)
        keep(p, [dict(A, column="review"), B, C])
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/board/since?hours=24")
        self.assertEqual(status, 200, out)
        self.assertEqual(out["counts"], {"new": 1, "moved": 1, "closed": 0})
        self.assertEqual(out["badges"], {"own-c": "new", "own-a": "moved from backlog"})
        said = board_facts_chat.since(self.factory, p, "developer", "what changed on the board since yesterday?")
        self.assertIn(f"{out['counts']['new']} new, {out['counts']['moved']} moved", said["answer"])
        status, week, _ = self.call("GET", f"/api/projects/{p.pid}/board/since?hours=168")
        self.assertEqual(week["window"], "this week")
