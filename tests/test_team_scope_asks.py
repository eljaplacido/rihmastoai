"""Ask Rihma keeps a team's own settings (FR-TM8) and opening the cockpit from another device (FR-RMT1) to their own
questions, through assistant.ask: "where is it set for my team?" is the scope table's answer with the team's link, a
change "for all teams" is the platform's, and a phone or localhost question about something else is left to its own
answer. Invented fixtures."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from test_team_settings import IT, PROD_GOV, TeamsFixture  # noqa: E402

from kernel import assistant, remote_access_chat, team_settings, team_settings_chat, teams_chat  # noqa: E402


class TeamScopeAsksTest(TeamsFixture):
    def ask(self, question: str, persona: str = "it", project=None):
        return assistant.ask(self.factory, question, persona=persona,
                             project_id=(project or self.loans).pid)

    def test_FR_TM8_AC_8_where_is_it_set_for_my_team_is_the_scope_tables_answer(self):
        self.two_teams()
        for q in ("where is the vocabulary set for my team?", "where are runners set for our team?",
                  "which settings are per team?"):
            out = self.ask(q)
            self.assertNotIn("team_settings", out["matches"], q)
            self.assertIn("teams", out["matches"], q)
            self.assertNotIn("The builder uses", out["answer"], q)
            self.assertIsNone(team_settings_chat.asks(q), q)
        said = self.ask("where is the vocabulary set for my team?")
        self.assertIn("Vocabulary", said["answer"])
        for q in ("where is enforcement set for my team?", "which model does team Platform use?",
                  "what does team Platform set?"):
            self.assertEqual(team_settings_chat.asks(q), "show", q)

    def test_FR_TM8_AC_8_a_change_for_all_teams_is_not_one_teams(self):
        self.two_teams()
        for q in ("set enforcement to the strict preset for all teams", "use the strict preset for every team",
                  "make each team require review in prod", "set enforcement platform-wide to the strict preset",
                  "use the strict preset for all projects"):
            self.assertIsNone(team_settings_chat.asks(q), q)
            out = self.ask(q)
            actions = [(p["action"], p["args"].get("team")) for p in out.get("propose") or []]
            self.assertNotIn("team_settings_set", [a for a, _ in actions], q)
        out = self.ask("set enforcement to the strict preset for all teams")
        self.assertIn("enforcement", out["matches"])
        self.assertTrue(all(p.get("project") is None for p in out.get("propose") or []), out.get("propose"))
        named = self.ask("use the strict preset for team Platform")                      # one team named: still its own
        self.assertEqual([p["action"] for p in named["propose"]], ["team_settings_set"])

    def test_FR_TM8_AC_7_where_answer_offers_the_teams_own_link_when_the_value_is_the_teams(self):
        self.two_teams()
        team_settings.set(self.factory, self.platform, enforcement={"levels": PROD_GOV}, **IT)
        out = teams_chat.where_answer(self.factory, self.loans, "where are enforcement levels set?")
        self.assertEqual(out["navigate"], {"route": "#/settings", "control": "team_settings"})
        self.assertIn("for the team", out["steps"][0]["text"])
        other = teams_chat.where_answer(self.factory, self.orders, "where are enforcement levels set?")
        self.assertNotEqual(other["navigate"], {"route": "#/settings", "control": "team_settings"})

    def test_FR_RMT1_AC_4_other_phone_and_localhost_questions_keep_their_own_answers(self):
        self.two_teams()
        for q in ("can I see notifications on my phone?", "open the review link on my phone",
                  "why does the preview link point to localhost", "the app on localhost:3000 does not open on my phone",
                  "deploy the preview so I can open it on my phone"):
            self.assertIsNone(remote_access_chat.asks(q), q)
            out = self.ask(q, persona="developer")
            self.assertNotIn("Links made now point at", out["answer"], q)                 # not the walkthrough
        for q in ("open the review link on my phone", "why does the preview link point to localhost"):
            self.assertNotIn("reach_address", self.ask(q, persona="developer")["matches"], q)
        for q in ("Open Rihmasto on my phone", "why does my link say 127.0.0.1?", "can I use the cockpit on my tablet",
                  "my links only open on this machine", "open the Rihmasto app on my phone",
                  "can I use it from another computer?"):
            self.assertEqual(remote_access_chat.asks(q), "where", q)


if __name__ == "__main__":
    unittest.main()
