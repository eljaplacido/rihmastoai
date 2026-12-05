"""Test results imported from another machine reach Health (FR-HLT2-AC-4): the tests check takes the imported verdict
with the machine and when it was produced, a project with no tests check gets one enabled, signed; a scheduled run
never writes a local "not measured" over it; results older than 14 days are not measured with their cause, never
failed; the command line's import does the same; Ask Rihma says where the results come from.

Generic fixtures: a project made in a temporary home and a JUnit file written by hand.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import native_tests  # noqa: E402
from kernel.checks import imported_tests  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

WHO = {"person": "Dana Example", "persona": "developer"}


def junit(failed: int = 0) -> str:
    cases = "".join(f'<testcase classname="engine" name="test_ok_{i}"/>' for i in range(3))
    cases += "".join(f'<testcase classname="engine" name="test_bad_{i}"><failure message="no"/></testcase>'
                     for i in range(failed))
    return (f'<?xml version="1.0"?><testsuite name="gate" tests="{3 + failed}" failures="{failed}">{cases}'
            "</testsuite>")


class ImportedCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Engine")

    def imported(self, failed: int = 0, produced_at: str = "2026-11-21T03:00:00Z") -> dict:
        return native_tests.import_results(self.p, junit(failed), fmt="junit", produced_at=produced_at,
                                           machine="build-host-1", name="nightly gate", **WHO)


class ImportedTest(ImportedCase):
    def test_FR_HLT2_AC_4_an_import_enables_the_tests_check_signed_and_moves_health(self):
        out = self.imported()
        self.assertEqual((out["health"]["check"], out["health"]["verdict"], out["health"]["enabled_now"]),
                         ("tests", "passed", True))
        entry = cstore.enabled(self.p)["tests"]
        self.assertEqual(entry["config"], {"source": "imported"})
        enabled = self.p.ledger().of_kind("check_enabled")[-1]["event"]["payload"]
        self.assertEqual((enabled["check"], enabled["person"]), ("tests", "Dana Example"))
        row = cstore.results(self.p, "tests", 1)[-1]
        self.assertEqual((row["verdict"], row["machine"], row["via"]), ("passed", "build-host-1", "import"))
        self.assertEqual(row["imported"]["produced_at"], "2026-11-21T03:00:00Z")
        self.assertIn("imported from build-host-1, produced 2026-11-21T03:00:00Z: 3 passed", row["summary"])
        self.assertIn("turned on to read imported results", out["health"]["said"])

    def test_FR_HLT2_AC_4_a_failing_import_fails_the_check_and_an_existing_tests_check_takes_it(self):
        cstore.enable(self.p, "tests", config={"source": "imported"}, **WHO)
        out = self.imported(failed=2)
        self.assertEqual((out["health"]["verdict"], out["health"]["enabled_now"]), ("failed", False))
        row = cstore.results(self.p, "tests", 1)[-1]
        self.assertEqual(row.get("cause"), "tests_failing")
        self.assertIn("failed: test_bad_0", row["evidence"])

    def test_FR_HLT2_AC_4_a_scheduled_run_never_overwrites_it_with_a_local_not_measured(self):
        self.imported()
        row = cstore.run(self.p, "tests", via="schedule", **WHO)
        self.assertEqual(row["verdict"], "passed")
        self.assertEqual(row["imported"]["machine"], "build-host-1")

    def test_FR_HLT2_AC_4_existing_tests_check_without_source_keeps_imported_verdict_on_scheduled_run(self):
        cstore.enable(self.p, "tests", every="6h", on_fail=["signal"], **WHO)
        out = self.imported()
        self.assertEqual((out["health"]["verdict"], out["health"]["enabled_now"]), ("passed", False))
        entry = cstore.enabled(self.p)["tests"]
        self.assertEqual((entry["config"].get("source"), entry["every"], entry["on_fail"]),
                         ("imported", "6h", ["signal"]))
        row = cstore.run(self.p, "tests", via="schedule", **WHO)
        self.assertEqual(row["verdict"], "passed")
        self.assertEqual(row["imported"]["machine"], "build-host-1")
        # even if config has no source (e.g. imported before this fix), a scheduled run without a local command reads it
        cstore.enable(self.p, "tests", config={}, every="6h", **WHO)
        row2 = cstore.run(self.p, "tests", via="schedule", **WHO)
        self.assertEqual(row2["verdict"], "passed")
        self.assertEqual(row2["imported"]["machine"], "build-host-1")

    def test_FR_HLT2_AC_4_results_older_than_14_days_are_not_measured_with_their_cause_never_failed(self):
        self.imported(failed=1, produced_at="2026-11-01T03:00:00Z")
        row = cstore.results(self.p, "tests", 1)[-1]
        self.assertEqual((row["verdict"], row["cause"]), ("not measured", "tests_imported_stale"))
        self.assertIn("older than 14 days (21 days)", row["summary"])
        from kernel import health_causes

        self.assertIn("Import a newer results file", health_causes.of("tests_imported_stale").fix)

    def test_FR_HLT2_AC_4_none_imported_is_not_measured_with_why(self):
        got = imported_tests.as_result(self.p, None)
        self.assertEqual(got["verdict"], "not measured")
        self.assertIn("no test results were imported", got["summary"])

    def test_FR_HLT2_AC_4_explain_carries_the_provenance(self):
        from kernel import health_fixes

        self.imported()
        d = health_fixes.explain(self.p, "tests")
        self.assertEqual((d["imported"]["machine"], d["imported"]["by"]), ("build-host-1", "Dana Example"))

    def test_FR_HLT2_AC_4_the_command_line_import_reaches_health_too(self):
        from types import SimpleNamespace

        from kernel import native_cli

        path = self.tmp / "gate.xml"
        path.write_text(junit(failed=1), encoding="utf-8")
        args = SimpleNamespace(pid=self.p.pid, file=str(path), format="junit", produced_at=None, machine="ci-box",
                               name=None, **WHO)
        out = native_cli.COMMANDS["sources import"](self.factory, args)
        self.assertEqual((out["health"]["check"], out["health"]["verdict"]), ("tests", "failed"))
        self.assertEqual(cstore.results(self.p, "tests", 1)[-1]["machine"], "ci-box")


class ImportedChatTest(ImportedCase):
    def test_FR_HLT2_AC_4_ask_is_health_using_my_imported_results(self):
        from kernel import health_acts_chat

        before = health_acts_chat.answer(self.factory, "Is Health using my imported results?", self.p, "developer")
        self.assertIn("No test results were imported", before["answer"])
        self.assertEqual(before["navigate"]["control"], "sources_import")
        self.imported()
        after = health_acts_chat.answer(self.factory, "Is Health using my imported results?", self.p, "developer")
        self.assertIn("Yes: Engine's tests check reads the results imported from build-host-1", after["answer"])


if __name__ == "__main__":
    unittest.main()
