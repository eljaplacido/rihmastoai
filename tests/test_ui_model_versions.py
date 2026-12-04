"""FR-MLO1-AC-7 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

An ML pipeline project with one version in production: as a developer, dark at 1440 px, the Model versions view lists
each version with its datasets, run and gate; a run record pasted into Register a version becomes version 2, and
Promote to staging (with a reason) moves it; as a product owner Promote to production; as operations Record a
measurement below its threshold, Check for drift files a retrain proposal, and light at 390 px Roll back puts version 1
back. Ask Rihma "which model version runs" agrees. After every step no console error, failed request or CSP
violation, every control named, nothing wider than the screen. Skipped without Chrome. Written to run on a machine
with Chrome; not run by the builder.
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from smc_fakes import in_production, record, sha  # noqa: E402
from ui_parity_base import ParityUiCase  # noqa: E402

from kernel import model_versions as mv  # noqa: E402

VIEW = "document.querySelector('.mv-view')"


class ModelVersionsUiTest(ParityUiCase):
    def home(self, factory):
        self.p = factory.new_project("Churn model", mode="assume", maturity="pilot")
        self.p.update_meta(profile="ml_pipeline")
        with mock.patch("kernel.access.require", lambda *a, **k: None):
            in_production(self.p, 1)

    def test_FR_MLO1_AC_7_register_promote_measure_drift_and_roll_back_in_chrome(self):
        b, pid = self.browser, self.p.pid
        self.step("sign in as a developer, dark, 1440: the register")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.open(f"#/p/{pid}/model_versions", "!!document.querySelector('[data-control=\"model_versions_list\"]')",
                  "the Model versions view")
        said = b.eval(f"{VIEW}.textContent")
        self.assertIn("Version 1 runs in production.", said)
        self.assertIn("gate holds", said)
        self.assertIn("CC0-1.0", said)
        self.check()
        self.step("register a pasted run record")
        b.type("#mv-record", json.dumps(record(0.93, weights_sha256=sha("ui weights"))))
        b.click('[data-key="mv:register"]', what="Register it as a candidate")
        b.wait("!!document.querySelector('[data-key=\"mv:2\"]')", "version 2")
        self.assertEqual(mv.get(self.factory.project(pid), 2)["stage"], "candidate")
        self.step("promote to staging with a reason")
        b.type("#mv-reason-2", "the new data is in")
        b.click('[data-key="mv:promote:2"]', what="Promote to staging")
        b.wait("(document.querySelector('[data-key=\"mv:2\"]') || {}).dataset?.stage === 'staging'", "staging")
        self.step("as a product owner, promote to production")
        self.persona("product_owner")
        self.open(f"#/p/{pid}/model_versions", "!!document.querySelector('[data-key=\"mv:promote:2\"]')", "Promote")
        b.type("#mv-reason-2", "it beats version 1")
        b.click('[data-key="mv:promote:2"]', what="Promote to production")
        b.wait(f"{VIEW}.textContent.includes('Version 2 runs in production.')", "version 2 in production")
        self.step("as operations, a measurement below the threshold and a drift check")
        self.persona("operations")
        self.open(f"#/p/{pid}/model_versions", "!!document.querySelector('#mv-value-2')", "Record a measurement")
        b.type("#mv-value-2", "0.61")
        b.click('[data-key="mv:measure:2"]', what="Record a measurement")
        b.wait(f"{VIEW}.textContent.includes('0.61')", "0.61 measured")
        b.click('[data-key="mv:drift-check"]', what="Check for drift")
        b.wait("document.body.textContent.includes('retrain proposal')", "retrain proposal filed")
        cards = [c for c in __import__("kernel.canon", fromlist=["Canon"]).Canon(self.factory.project(pid)).cards(
            kind="update") if (c.get("payload") or {}).get("kind") == "retrain"]
        self.assertEqual(len(cards), 1)
        self.check()
        self.step("light, 390: roll back to version 1")
        self.theme("light", "Light")
        self.narrow()
        self.open(f"#/p/{pid}/model_versions", "!!document.querySelector('[data-key=\"mv:rollback\"]')", "Roll back")
        b.click('[data-key="mv:rollback"]', what="Roll back to version 1")
        b.wait(f"{VIEW}.textContent.includes('Version 1 runs in production.')", "version 1 back")
        self.assertEqual(mv.in_production(self.factory.project(pid))["version"], 1)
        self.step("Ask Rihma agrees")
        said = self.ask("which model version runs?")
        self.assertIn("Version 1 runs in production", said)
        self.check()
        self.step("done")


if __name__ == "__main__":
    unittest.main()
