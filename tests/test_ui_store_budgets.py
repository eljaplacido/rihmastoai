"""FR-DAT2-AC-7 (the store budgets part) in a real browser (headless Chrome over the DevTools protocol, as
tests/test_ui_drive.py): Stores against their budgets on the Data and context page.

A home whose job logs take 3 MB and a project. A developer reads the card (no budget set is said as such, never as
over) and is told who sets one; IT sets a budget for every project, then the job logs' own one, in the dialog that
names its scope; the card shows the new budget with its scope (platform-wide), the job logs over it, and the ledger
holds the signed store_budget_set. Dark at 1440 px and light at 390 px; after every step no console error, failed
request or CSP violation, every control named, nothing wider than the screen. Skipped without Chrome. The builder
does not run it (the integrator does).
"""

import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_ui_shape_models import PERSON  # noqa: E402
from ui_parity_base import ParityUiCase  # noqa: E402

from kernel import modules  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

CARD = "document.querySelector('[data-control=\"store_budgets\"]')"
MB = 1024 * 1024


class StoreBudgetsUiTest(ParityUiCase):
    def home(self, factory):
        modules.set_modules(factory, person=PERSON, persona="it", preset="full")   # chosen: no first-run dialog
        jobs = Path(factory.home) / "jobs"
        jobs.mkdir(parents=True, exist_ok=True)
        (jobs / "J-0001.log").write_bytes(b"x" * (3 * MB))
        self.p = factory.new_project("Equipment loans", mode="mixed", maturity="demo")

    def set_records(self) -> list:
        return [r["event"]["payload"] for r in factory_project(self.factory).ledger().of_kind("store_budget_set")]

    def card_says(self, words: str, what: str) -> str:
        return self.browser.wait(f"(() => {{ const c = {CARD}; const t = c ? c.textContent : '';"
                                 f" return t.includes({json.dumps(words)}) && !c.querySelector('[aria-busy]')"
                                 " && t; })()",
                                 what)

    def set_in_dialog(self, opener: str, size: str, what: str) -> None:
        b = self.browser
        n = len(self.set_records())
        b.click(opener, what=what)
        b.wait("!!document.querySelector('#modal[open] #sb-size')", "the budget dialog")
        self.assertIn("Applies to", b.eval("document.querySelector('#modal[open]').textContent"))
        b.type("#sb-size", size)
        b.click('#modal[open] [data-key="sb-confirm"]', what="Set the budget")
        end = time.monotonic() + 10
        while time.monotonic() < end and len(self.set_records()) <= n:
            time.sleep(0.2)
        self.assertEqual(len(self.set_records()), n + 1, "one signed record per budget set")
        rec = self.set_records()[-1]
        self.assertEqual((rec["person"], rec["persona"], rec["scope"]), (PERSON, "it", "platform"))

    def test_FR_DAT2_AC_7_it_sets_a_store_budget_and_the_card_shows_it_with_its_scope(self):
        b = self.browser
        for mode, label, narrow in (("dark", "Dark", False), ("light", "Light", True)):
            self.step(f"a developer reads the budgets, {mode}")
            self.sign_in("developer")
            self.theme(mode, label)
            if narrow:
                self.narrow()
            self.open("#/data", f"!!{CARD}", "Stores against their budgets")
            said = self.card_says("Budgets are set by", "who sets a budget")
            if not self.set_records():
                self.assertIn("no budget set", said)
                self.assertNotIn(" over ", said.replace("over its budget", ""))
            self.assertFalse(b.eval("!!document.querySelector('[data-key=\"sb-set-all\"]')"), "a developer sets none")

            self.step(f"IT sets a budget for every project, {mode}")
            self.persona("it")
            self.open("#/data", "!!document.querySelector('[data-key=\"sb-set-all\"]')",
                      "Set a budget for every project")
            self.set_in_dialog('[data-key="sb-set-all"]', "2 GB", "Set a budget for every project")
            self.card_says("platform-wide", "the new budget with its scope")

            self.step(f"IT sets the job logs' budget, {mode}")
            self.open("#/data", "!!document.querySelector('[data-key=\"sb-set:jobs\"]')", "the job logs' Set")
            self.set_in_dialog('[data-key="sb-set:jobs"]', "1 MB", "Set on the job logs")
            said = self.card_says("over", "the job logs over their budget")
            self.assertIn("1.0 MB", said)
            self.assertEqual(self.set_records()[-1]["store"], "jobs")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
