"""The Team settings card has its own slot on the Settings page (CO-12, FR-TSL1): screens.js lists teamOwnSettingsSlot()
right after teamsSettingsCard(); teams.js no longer nests the card; the slot reads /api/teams itself and draws nothing
for a person working alone (FR-TM7). Read from the static files, as other static-JS checks do."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "cockpit" / "static"


def read(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


class TeamSettingsSlotTest(unittest.TestCase):
    def test_FR_TSL1_AC_1_screens_lists_the_team_settings_slot_after_teams(self):
        screens = read("screens.js")
        self.assertRegex(screens, r'import \{ teamOwnSettingsSlot \} from "\./team_settings\.js"')
        calls = [m.group(1) for m in re.finditer(r"^\s*(\w+)\(\),", screens, re.M)]
        self.assertIn("teamOwnSettingsSlot", calls)
        self.assertEqual(calls[calls.index("teamsSettingsCard") + 1], "teamOwnSettingsSlot")

    def test_FR_TSL1_AC_1_teams_no_longer_nests_the_team_settings_card(self):
        teams = read("teams.js")
        self.assertNotIn("teamSettingsCard", teams)
        self.assertNotIn("settingsCardOf", teams)
        self.assertIn("remoteAccessCard()", teams)        # Open from another device stays beside Teams

    def test_FR_TSL1_AC_2_the_slot_reads_teams_itself_and_draws_nothing_working_alone(self):
        own = read("team_settings.js")
        body = own[own.index("export function teamOwnSettingsSlot"):]
        body = body[:body.index("\n}\n")]
        self.assertIn('api("GET", "/api/teams")', body)
        self.assertIn("d.solo ? null : teamSettingsCard(d)", body)
        self.assertIn("rihma:teams-changed", body)
        self.assertIn("slot.isConnected", body)
        self.assertIn("removeEventListener", body)
        teams = read("teams.js")
        self.assertIn('new CustomEvent("rihma:teams-changed")', teams)


if __name__ == "__main__":
    unittest.main()
