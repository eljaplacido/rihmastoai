"""FR-OBD1-AC-4: the Board's lane choices are kept per person and project on the server, outside every ledger.

The cockpit's route keeps a person's group, folded lanes, "+N more" per cell and compact choice; another person's
choices are their own; bad choices and an unsigned save are refused; Ask Rihma proposes the same save. Every person
and project is invented here.
"""

from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import board_prefs_chat  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}
MIRA = {"person": "Mira Example", "persona": "product_owner"}


class PrefsRouteTest(CockpitTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Bookings")
        self.q = self.new(title="Reports")

    def put(self, prefs, who=DANA, scope=None, **more):
        return self.call("PUT", "/api/board/prefs", {"scope": scope or self.p.pid, "prefs": prefs, **who, **more})

    def get(self, who=DANA, scope=None):
        status, out, _ = self.call("GET", f"/api/board/prefs?scope={scope or self.p.pid}&person={quote(who['person'])}")
        self.assertEqual(status, 200, out)
        return out

    def test_FR_OBD1_AC_4_a_persons_choices_round_trip_per_project_and_are_merged(self):
        self.assertEqual((self.get()["prefs"], self.get()["saved"]), ({}, False))
        status, out, _ = self.put({"by": "owner", "folded": ["main"], "more": {"main|backlog": 26}, "compact": None})
        self.assertEqual(status, 200, out)
        self.put({"open": ["main|done"]})
        got = self.get()
        self.assertTrue(got["saved"])
        self.assertEqual(got["prefs"], {"by": "owner", "folded": ["main"], "more": {"main|backlog": 26},
                                        "compact": None, "open": ["main|done"]})
        self.assertEqual(self.get(scope=self.q.pid)["prefs"], {})           # per project
        self.assertEqual(self.get(MIRA)["prefs"], {})                         # per person
        self.put({"by": "epic"}, MIRA)
        self.assertEqual(self.get()["prefs"]["by"], "owner")
        self.assertEqual(self.get(MIRA)["prefs"], {"by": "epic"})

    def test_FR_OBD1_AC_4_reset_drops_the_projects_choices_only(self):
        self.put({"by": "owner"})
        self.put({"by": "source"}, scope=self.q.pid)
        status, out, _ = self.call("PUT", "/api/board/prefs", {"scope": self.p.pid, "reset": True, **DANA})
        self.assertEqual((status, out["saved"]), (200, False))
        self.assertEqual(self.get()["prefs"], {})
        self.assertEqual(self.get(scope=self.q.pid)["prefs"], {"by": "source"})

    def test_FR_OBD1_AC_4_bad_choices_and_an_unsigned_save_are_refused_and_nothing_is_ledgered(self):
        n = len(self.p.ledger().records())
        for bad in ({"by": "colour"}, {"folded": ["x" * 121]}, {"folded": [str(i) for i in range(201)]},
                    {"more": {"main|backlog": 4000}}, {"compact": "yes"}, {"theme": "dark"}, "owner"):
            status, out, _ = self.put(bad)
            self.assertEqual(status, 400, (bad, out))
        status, out, _ = self.put({"by": "owner"}, {"person": "", "persona": "developer"})
        self.assertEqual(status, 403, out)
        status, out, _ = self.put({"by": "owner"}, scope="no-such-project")
        self.assertEqual(status, 404, out)
        self.put({"by": "owner"})
        self.assertEqual(len(self.p.ledger().records()), n)                  # a person's view, not a record


class PrefsChatTest(FactoryTestCase):
    def test_FR_OBD1_AC_4_ask_rihma_proposes_the_same_save_and_takes_you_to_the_board(self):
        p = self.new(title="Bookings")
        out = board_prefs_chat.answer(self.factory, "group my board by owner", p, "developer")
        args = out["propose"][0]["args"]
        self.assertEqual((args["op"], args["call"]["method"], args["call"]["path"]),
                         ("save_board_prefs", "PUT", "/api/board/prefs"))
        self.assertEqual(args["call"]["body"], {"scope": p.pid, "prefs": {"by": "owner"}})
        self.assertEqual(out["navigate"], {"route": f"#/p/{p.pid}/board?group=owner", "control": "board_prefs"})
        fold = board_prefs_chat.answer(self.factory, "fold the done lanes", p, "developer")
        self.assertEqual(fold["propose"][0]["args"]["prefs"], {"open": []})
        self.assertIsNone(board_prefs_chat.answer(self.factory, "what is done?", p, "developer"))


if __name__ == "__main__":
    import unittest

    unittest.main()
