"""An issue found in play, reported from the play-test map (FR-INS2-AC-10, M-199): filed signed as a defect card for
the developer, tied to its part and the build, shown back on the map's row; refused (nothing written) for a non-person,
a persona that does not play-test, empty or too long text, or an unknown part; Ask Rihma proposes it from words."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import insights_lens_fixture as fx  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import insights_chat, insights_playtest, playtest_issue, playtest_issue_chat  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.insights_playtest import PlaytestRefused  # noqa: E402

AINO = "Aino Example"


class IssueTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        fx.clear()
        self.addCleanup(fx.clear)
        self.game = fx.game(self)

    def test_FR_INS2_AC_10_an_issue_is_filed_for_the_developer_tied_to_its_part(self):
        out = playtest_issue.report(self.game, subsystem="ford", text="the followers get stuck at the gate",
                                    person=AINO, persona="end_user")
        card = Canon(self.game).get_card(out["card"])
        self.assertIn("Play-test issue in", card["title"] + card.get("body", ""))
        rec = self.game.ledger().of_kind(playtest_issue.KIND)[-1]["event"]["payload"]
        self.assertEqual((rec["card"], rec["subsystem"], rec["person"], rec["persona"]),
                         (out["card"], "ford", AINO, "end_user"))
        view = insights_playtest.view(self.game)
        ford = next(r for r in view["rows"] if r["key"] == "ford")
        self.assertEqual(ford["reported"]["count"], 1)
        self.assertEqual(ford["reported"]["items"][0]["card"], out["card"])
        self.assertEqual(view["reported"]["count"], 1)

    def test_FR_INS2_AC_10_refused_reports_write_nothing(self):
        before = len(self.game.ledger().of_kind())
        bad = [dict(person="assistant", persona="end_user", subsystem="ford", text="x"),
               dict(person=AINO, persona="it", subsystem="ford", text="x"),
               dict(person=AINO, persona="end_user", subsystem="ford", text="  "),
               dict(person=AINO, persona="end_user", subsystem="ford", text="x" * 2001),
               dict(person=AINO, persona="end_user", subsystem="nowhere", text="x")]
        for kw in bad:
            with self.assertRaises(PlaytestRefused, msg=kw):
                playtest_issue.report(self.game, **kw)
        self.assertEqual(len(self.game.ledger().of_kind()), before)

    def test_FR_INS2_AC_10_ask_rihma_proposes_the_report_signed(self):
        self.assertEqual(playtest_issue_chat.found("report an issue in the ford: wolves run away")[1],
                         "wolves run away")
        got = insights_chat.answer(self.factory, "report an issue in the ford: wolves run away", self.game, "end_user")
        acts = [p for p in got["propose"] if p.get("action") == "act"]
        self.assertEqual(acts[0]["args"]["op"], "report_playtest_issue")
        self.assertEqual(acts[0]["args"]["call"]["path"], f"/api/projects/{self.game.pid}/playtest/issue")
        self.assertEqual(acts[0]["args"]["call"]["body"], {"subsystem": "ford", "text": "wolves run away"})
        self.assertEqual(got["navigate"]["control"], "playtest_report")

    def ops(self, question, persona, project):
        from kernel import assistant

        out = assistant.ask(self.factory, question, persona=persona, project_id=project.pid)
        return [p["args"].get("op") if p.get("action") == "act" else p.get("action") for p in out.get("propose") or []]

    def test_FR_INS2_AC_10_the_whole_chain_keeps_a_generic_report_a_change(self):
        plain = fx.plain(self)
        for persona in ("it", "developer"):
            got = self.ops("report an issue: the login page freezes", persona, plain)
            self.assertNotIn("report_playtest_issue", got, persona)
            self.assertIn("report_change", got, persona)
        got = self.ops("report an issue in the ford: wolves run away", "it", self.game)
        self.assertNotIn("report_playtest_issue", got, "IT does not record play-tests")
        self.assertIsNone(playtest_issue_chat.answer(self.factory, "report an issue: the login page freezes", plain,
                                                     "developer"), "no play word and not a game: not this rule's")

    def test_FR_INS2_AC_10_the_whole_chain_files_a_play_test_issue_in_play(self):
        self.assertIn("report_playtest_issue", self.ops("report an issue: the save button does nothing", "end_user",
                                                        self.game))
        self.assertIn("report_playtest_issue", self.ops("report a play-test issue: the boats sink", "developer",
                                                        self.game))
        self.assertIn("report_playtest_issue", self.ops("report an issue in the ford: wolves run away", "end_user",
                                                        self.game))


if __name__ == "__main__":
    unittest.main()
