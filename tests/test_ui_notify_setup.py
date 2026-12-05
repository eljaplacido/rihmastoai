"""FR-NOT1 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

On the fixture home of tests/automation_fixture.py (Rooms has no code of its own, so "Tell me when the first build
passes the gate" is offered and would only log a square signal): a developer sees the banner with Ask IT in Ask Rihma
and no Add; IT sees "Set up a notification channel", picks Slack, keeps the variable's name SLACK_URL (no address
field for Slack), chooses this project only, Adds (signed), presses Test now (not configured: the variable is not set
on the test machine), and the banner is gone once the channel exists. Dark and light, 1440 and 390 wide; after every
step no console error, failed request or CSP violation and nothing wider than the screen. Skipped without Chrome or
git. Never run by the builder: the integrator runs it.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_ui_automation_map as mapped  # noqa: E402  (a module: its own test class is not run from here)

from kernel import relay  # noqa: E402


class NotifySetupUiTest(unittest.TestCase):
    UI = mapped.AutomationMapUiTest
    setUpClass = classmethod(UI.setUpClass.__func__)
    setUp, open = UI.setUp, UI.open
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check

    def test_FR_NOT1_AC_1_AC_2_AC_3_the_banner_the_wizard_and_the_test_in_chrome(self):
        b = self.browser
        rooms = self.w["rooms"].pid
        self.step("a developer: the banner, and IT adds it")
        self.sign_in("developer")
        self.open(f"#/p/{rooms}/automations", "!!document.querySelector('.ntf-banner')", "the banner")
        self.assertIn("nobody is told", b.eval("document.querySelector('.ntf-banner').textContent"))
        self.assertTrue(b.eval(f"!!document.querySelector('[data-key=\"ntf-ask:{rooms}\"]')"))
        self.assertFalse(b.eval(f"!!document.querySelector('[data-key=\"ntf-open:{rooms}\"]')"))
        self.check()
        self.step("IT: suggestion chip and the wizard")
        self.sign_in("it")
        self.open(f"#/p/{rooms}/automations", f"!!document.querySelector('[data-key=\"ntf-open:{rooms}\"]')",
                  "Set up a notification channel")
        b.wait("!!document.querySelector('[data-key=\"sug-ntf:first_build\"]')", "suggestion setup button")
        self.assertIn("needs a channel", b.eval("document.querySelector('[data-key=\"sug:first_build\"]').textContent"))
        b.click(f'[data-key="ntf-open:{rooms}"]', what="Set up a notification channel")
        b.wait("!!document.querySelector('#modal[open] .ntf-wizard')", "the wizard")
        b.click('[data-key="ntf-sink:slack"]', what="Slack")
        self.assertEqual(b.eval("document.querySelector('#ntf-env').value"), "SLACK_URL")
        self.assertFalse(b.eval("!!document.querySelector('#ntf-url')"), "no address field for Slack")
        b.eval("document.querySelector('#ntf-scope').value = 'project'; true")
        b.click('[data-key="ntf-add"]', what="Add the channel")
        b.wait("!!document.querySelector('.ntf-done')", "the channel added")
        sub = relay.subscriptions(self.factory)[0]
        self.assertEqual((sub["sink"], sub["url_env"], sub["projects"], sub["persona"]),
                         ("slack", "SLACK_URL", [rooms], "it"))
        b.click(f'[data-key="ntf-test:{sub["id"]}"]', what="Test now")
        b.wait("document.querySelector('.ntf-done [role=status]').textContent.includes('not configured')",
               "the test said not configured")
        b.click('[data-key="ntf-close"]', what="Done")
        b.wait("!document.querySelector('.ntf-banner')", "the banner gone once a channel exists")
        self.check()
        self.step("Settings: Notification channels card lists channel, env status, Test now and Add")
        self.open("#/settings", f"!!document.querySelector('[data-key=\"ntf-chan:{sub['id']}\"]')",
                  "Notification channels card in Settings")
        card_text = b.eval("document.querySelector('section[aria-labelledby=\"set-notify-h\"]').textContent")
        self.assertIn("SLACK_URL not set on this machine", card_text)
        self.assertTrue(b.eval(f"!!document.querySelector('[data-key=\"ntf-card-test:{sub['id']}\"]')"))
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"ntf-card-add\"]')"))
        self.check()
        for scheme, label in (("dark", "Dark"), ("light", "Light")):
            self.theme(scheme, label)
            self.check()
        self.step("a phone")
        self.narrow()
        self.assertLessEqual(b.eval("document.documentElement.scrollWidth - innerWidth"), 0)
        self.check()


if __name__ == "__main__":
    unittest.main()
