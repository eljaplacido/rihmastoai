"""FR-SCV1 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

An attached repository whose secret scan read 92 of 100 files (eight binary files in two folders skipped): the Health
tab's Explain of the secret scan shows What the scan read with its meter, the 95% rule in words, "not measured" and
the skipped files grouped by folder; Ask Rihma names them. Dark at 1440 px, light at 390 px; after every step no
console error, failed request or CSP violation, every control named, nothing wider than the screen.
"""

from __future__ import annotations

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from console_fakes import PERSON, attached, git_repo  # noqa: E402
from ui_w4_base import W4UiCase  # noqa: E402

from kernel.checks import store as cstore  # noqa: E402
from kernel.redteam import static  # noqa: E402
from kernel.redteam.report import Coverage  # noqa: E402

GAPS = ([f"assets/blob{i}.bin is binary, its content not read" for i in range(6)]
        + [f"docs/img/pic{i}.png is binary, its content not read" for i in range(2)])


class HealthCoverageUiTest(W4UiCase):
    PREFIX = "rihma-ui-scv-"

    def fill(self) -> None:
        repo = git_repo(self.tmp / "loans", {"README.md": "# Loans\n", "src/app.py": "print('hi')\n"})
        self.loans = attached(self.factory, repo, "Loans")
        cstore.enable(self.loans, "secrets", person=PERSON, persona="developer")
        real = static.scan

        def scan(*args, **kwargs):
            got = real(*args, **kwargs)
            return types.SimpleNamespace(findings=got.findings, coverage=[
                Coverage("secrets", "partial", "92 of 100 files checked", 100, list(GAPS))])

        with mock.patch.object(static, "scan", side_effect=scan):
            cstore.run(self.loans, "secrets", person=PERSON, persona="developer")

    def test_FR_SCV1_AC_5_what_the_scan_read_in_explain_and_ask_in_chrome(self):
        b, pid = self.browser, self.loans.pid
        self.step("sign in as a developer")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("Explain shows what the scan read")
        self.open(f"#/p/{pid}/checks?explain=secrets",
                  "!!document.querySelector('#td-drawer [data-control=\"health_scan_coverage\"]')",
                  "What the scan read in the Explain drawer")
        said = self.text('#td-drawer [data-control="health_scan_coverage"]')
        self.assertIn("92 of 100", said)
        self.assertIn("95%", said)
        self.assertIn("not measured", said)
        self.assertIn("assets", said)
        b.click('#td-drawer [data-control="health_scan_coverage"] details summary', what="the skipped files")
        self.assertIn("assets/blob0.bin", self.text('#td-drawer [data-control="health_scan_coverage"] details'))
        self.step("light and narrow")
        b.key("Escape", 27)
        self.theme("light", "Light")
        self.narrow()
        self.open(f"#/p/{pid}/checks?explain=secrets",
                  "!!document.querySelector('#td-drawer [data-control=\"health_scan_coverage\"]')", "again, narrow")
        self.step("Ask Rihma names the skipped files")
        b.key("Escape", 27)
        said = self.ask("which files did the scan skip?")
        self.assertIn("too few files read for a verdict (92 of 100", said)
        self.assertIn("assets: 6 file(s)", said)
        self.step("done")


if __name__ == "__main__":
    unittest.main()
