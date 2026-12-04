"""FR-HLT2-AC-10 in a real browser: the CI check of a project whose folder follows no GitHub repository explains
Read CI from with the repository GitHub has by the project's name (a fake GitHub command line), one press reads CI
from it (signed), beside a field to type owner/name. Dark at 1440 px, light at 390 px; after every step no console error,
failed request or CSP violation, every control named, nothing wider than the screen. Written for the integrator: not
run by the builder."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_health_acts_base import HealthActsUiCase, fake_gh  # noqa: E402

from kernel.checks import ci_repo_match  # noqa: E402


class CiRepoMatchUiTest(HealthActsUiCase):
    def fill(self) -> None:
        super().fill()
        self.patch("kernel.checks.ci_repo_match.RUNNER", new={"gh": fake_gh})
        ci_repo_match._CACHE.clear()
        self.addCleanup(ci_repo_match._CACHE.clear)

    def test_FR_HLT2_AC_10_read_ci_from_the_repository_with_the_projects_name(self):
        b = self.browser
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("Explain finds the repository by name")
        self.patch("kernel.checks.store.run", return_value={"verdict": "passed", "summary": "read", "evidence": []})
        self.explain("ci", '[data-key="hx-ci:example/shop"]', "Read CI from example/shop")
        self.press('[data-key="hx-ci:example/shop"]', "Read CI from example/shop")
        b.wait("!!document.querySelector('.toast, [role=\"status\"]')", "the answer said")
        self.step("light and narrow")
        b.eval("document.querySelector('#td-drawer')?.close(); true")
        self.theme("light", "Light")
        self.narrow()
        self.open(f"#/p/{self.shop.pid}/checks", "!!document.querySelector('#hl-list')", "the Health tab, narrow")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
