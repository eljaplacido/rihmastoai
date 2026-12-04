"""FR-MDL1-AC-13 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

Models setup: the analyst points at a local OpenAI-compatible server (the standard library's, tests/
test_model_diagnose.py) without its /v1 segment. Test fails and the row says why ("the base URL should be .../v1"),
the steps, and Apply the fix; Apply the fix opens Change with the corrected base URL, Save signs it, and the role is
tested again at once and answers. Reloaded, the row no longer shows a fix. Dark at 1440 px, then light at 390 px;
after every step no console error, failed request or CSP violation, every control named, nothing wider than the
screen. Skipped when Chrome is not installed.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
import test_model_diagnose as md  # noqa: E402  (its local provider; a module, so its tests are not run from here)

from kernel import model_status, models_setup  # noqa: E402


class ModelsFixUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    def setUp(self):
        super().setUp()
        self.base = md.ProviderCase().start_provider(self, self.tmp / f"routing-{self.id().rsplit('.', 1)[-1]}")
        models_setup.set_role(self.factory, "analyst", base_url=self.base, model=md.MODELS[0], person="Ilkka",
                              persona="it", key_env=md.KEY_ENV)

    def as_it(self) -> None:
        b = self.browser
        b.click("#person-chip", what="the person chip")
        b.click('label[for="pp-it"]', what="the IT persona")
        b.click("#pp-done", what="Done in the person menu")

    def test_FR_MDL1_AC_13_a_failed_test_says_why_and_apply_the_fix_makes_it_answer_in_chrome(self):
        b = self.browser
        self.step("sign in as IT")
        self.sign_in()
        self.as_it()
        self.theme("dark", "Dark")
        self.step("Test fails and says why, dark and wide")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/models"})
        b.wait("!!document.querySelector('[data-key=\"mdl-test:analyst\"]')", "the analyst's row")
        b.click('[data-key="mdl-test:analyst"]', what="Test")
        b.wait("(document.querySelector('[data-key=\"mdl-fix-box:analyst\"]') || {}).dataset?.cause === 'wrong_path'",
               "the diagnosis")
        said = b.eval("document.querySelector('[data-key=\"mdl-fix-box:analyst\"]').textContent")
        self.assertIn(f"the base URL should be {self.base}/v1", said)
        self.assertIn("every project on this machine", said)
        self.assertNotIn(md.FAKE_KEY, b.eval("document.body.textContent"))
        self.fits()
        self.step("Apply the fix, saved and tested again")
        b.click('[data-key="mdl-fix:analyst"]', what="Apply the fix")
        b.wait(f"(document.querySelector('#mdl-base') || {{}}).value === {json.dumps(self.base + '/v1')}",
               "Change, filled with the corrected base URL")
        b.click('[data-key="mdl-save"]', what="Save")
        b.wait("(document.querySelector('#mdl-res-analyst') || {}).textContent?.includes('Answered in')",
               "the Test again: it answers")
        self.assertTrue(model_status.kept(self.factory)["analyst"]["ok"])
        role = next(r for r in models_setup.models_view(probe=False)["roles"] if r["role"] == "analyst")
        self.assertEqual(role["base_url"].rstrip("/"), self.base + "/v1")
        self.step("light and narrow, reloaded: no fix left")
        self.theme("light", "Light")
        self.size(390, 844)
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/models"})
        b.wait("!!document.querySelector('[data-key=\"mdl-last:analyst\"][data-state=\"answered\"]')",
               "the last Test passed")
        self.assertFalse(b.eval("!!document.querySelector('[data-key=\"mdl-fix-box:analyst\"]')"))
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
