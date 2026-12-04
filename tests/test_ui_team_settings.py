"""A team's own settings in a real browser (FR-TM8): headless Chrome over the DevTools protocol, as
tests/test_ui_drive.py drives it. Fixtures are invented.

With two teams, IT opens Settings > Teams, picks the Platform team in the Team settings card, sets production to enforce
for governance (a preview first, then confirmed, signed), sees the cell say "from the team" and the project's gate cell
follow, then undoes it. A person working alone sees no team settings card (FR-TM7). Every view fits dark and light at
1440 and 390 pixels with nothing scrolling sideways, and no step leaves a console error, a failed request or a CSP
violation. ``RIHMA_UI_SHOTS=<folder>`` keeps a screenshot per step; ``RIHMA_TEAMS_UI_PORT`` fixes the cockpit's port.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from settings_ui_case import SettingsUiCase  # noqa: E402
from test_ui_drive import PERSON  # noqa: E402

from kernel import enforcement as ke  # noqa: E402
from kernel import team_settings, teams  # noqa: E402

CARD = "#set-team-settings-h"
READY = f"!!document.querySelector('{CARD}') && !!document.querySelector('[data-key=tss-save]')"


class UiTeamSettingsTest(SettingsUiCase):
    SHOT_PREFIX = "team-settings"
    PORT_ENV = "RIHMA_TEAMS_UI_PORT"

    def before_server(self) -> None:
        self.loans = self.factory.new_project("Equipment loans", mode="mixed", maturity="demo")

    def test_FR_TM8_AC_10_it_sets_a_teams_level_with_a_preview_and_undoes_it_in_chrome(self):
        b = self.browser
        self.step("alone: no team settings")
        self.sign_in("it")
        self.go("#/settings", "!!document.querySelector('#set-teams-h') && !!document.querySelector('#set-reach-h')",
                "Teams and Open from another device")
        self.assertFalse(b.eval(f"!!document.querySelector('{CARD}')"))          # one person, one team (FR-TM7)
        platform = teams.create(self.factory, "Platform", person=PERSON, persona="it")["team"]["id"]
        teams.move_project(self.factory, self.loans, platform, person=PERSON, persona="it")
        self.step("two teams: the card")
        self.go("#/settings", READY, "the Team settings card")
        b.eval(f"const s = document.querySelector('#tss-team'); s.value = {json.dumps(platform)};"
               " s.dispatchEvent(new Event('change')); true")
        cell = '[data-key="tss-level:prod:governance"]'
        b.wait(f"!!document.querySelector('{cell}')", "the production governance cell")
        self.assertIn("shipped default", b.eval("document.querySelector('.tss-levels').textContent"))
        self.step("preview")
        b.eval(f"const c = document.querySelector('{cell}'); c.value = 'enforce'; "
               "c.dispatchEvent(new Event('change', { bubbles: true })); true")
        b.click('[data-key="tss-save"]', what="Save (preview)")
        said = b.wait("(document.querySelector('[data-key=tss-preview]') || {}).textContent", "the preview's lines")
        self.assertIn("governance in prod becomes enforce", said)
        self.assertFalse(team_settings.path_of(self.factory, platform).exists())  # the preview wrote nothing
        self.step("confirm")
        b.click('[data-key="tss-save"]', what="Save (confirm)")
        b.wait("document.querySelector('.tss-levels').textContent.includes('from the team')", "the cell from the team")
        self.assertEqual(ke.cell(self.factory, self.loans, "prod", "governance")["scope"], "team")
        self.step("undo")
        b.click('[data-key="tss-undo"]', what="Undo")
        b.wait("!document.querySelector('.tss-levels').textContent.includes('from the team')", "the default back")
        self.assertEqual(ke.cell(self.factory, self.loans, "prod", "governance")["scope"], "default")
        self.fits_everywhere(READY, "the Team settings card")
        self.check()

    def test_FR_TM8_AC_7_what_applies_where_links_the_teams_own_settings_in_chrome(self):
        b = self.browser
        platform = teams.create(self.factory, "Platform", person=PERSON, persona="it")["team"]["id"]
        teams.move_project(self.factory, self.loans, platform, person=PERSON, persona="it")
        team_settings.set(self.factory, platform, enforcement={"levels": {"prod": {"governance": "enforce"}}},
                          person=PERSON, persona="it")
        self.sign_in("it")
        self.step("what applies where, for the project")
        self.go("#/settings", "!!document.querySelector('[data-key=sc-project]')", "What applies where")
        b.eval(f"const s = document.querySelector('[data-key=sc-project]'); s.value = {json.dumps(self.loans.pid)};"
               " s.dispatchEvent(new Event('change')); true")
        own = '[data-key="sc-change:enforcement"]'
        b.wait(f"!!document.querySelector('{own}') && "
               f"document.querySelector('{own}').dataset.linkControl === 'team_settings'", "the team's own link")
        self.assertIn("Team", b.eval(f"document.querySelector('{own}').textContent"))
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"sc-project:enforcement\"]')"))   # still offered
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"sc-team:enforcement\"]')"))      # all teams
        self.assertIn("this machine's routing",
                      b.eval("(document.querySelector('[data-key=\"sc-note:models\"]') || {}).textContent || ''"))
        self.check()


if __name__ == "__main__":
    unittest.main()
