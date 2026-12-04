"""A team's settings and the cockpit's address on the command line (CO-10, FR-TCL1), the same as their routes: show,
preview (nothing recorded), set (signed, a reason when a level is loosened) and undo exactly; the address shown with
why, saved signed, removed with an empty value, refused for http or an inner IP, and tested once without a record.
Invented fixtures."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from test_team_settings import TeamsFixture  # noqa: E402

from kernel import cockpit_address, team_settings  # noqa: E402
from kernel import enforcement as ke  # noqa: E402
from kernel.cli import main  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

IT = ["--person", "Aino Example", "--persona", "it"]


class CliCase(TeamsFixture):
    def cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--home", str(self.factory.home), *argv])
        return code, out.getvalue(), err.getvalue()

    def body(self, doc: dict) -> str:
        path = self.tmp / "settings.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        return str(path)

    def kinds(self) -> list[str]:
        return [r["event"]["kind"] for r in factory_project(self.factory).ledger().records()]


class TeamSettingsCliTest(CliCase):
    def setUp(self):
        super().setUp()
        self.two_teams()

    def test_FR_TCL1_AC_1_settings_shows_each_value_with_its_scope_and_the_overriding_projects(self):
        team_settings.set(self.factory, self.platform, enforcement={"levels": {"prod": {"governance": "enforce"}}},
                          person="Aino Example", persona="it")
        ke.set_levels(self.factory, self.loans, levels={"prod": {"governance": "advise"}}, person="Aino Example",
                      persona="developer", reason="a demo product")
        code, out, err = self.cli("teams", "settings", self.platform)
        self.assertEqual(code, 0, err)
        self.assertIn("prod/governance: enforce (from the team)", out)
        self.assertIn("prod/quality: advise (shipped default)", out)
        self.assertIn(f"{self.loans.pid} overrides the team: prod/governance", out)
        code, out, _ = self.cli("teams", "settings", self.platform, "--json")
        self.assertEqual(json.loads(out)["team"]["id"], self.platform)

    def test_FR_TCL1_AC_2_preview_says_the_lines_and_records_nothing(self):
        before = len(self.kinds())
        path = self.body({"enforcement": {"levels": {"prod": {"security": "enforce"}}}})
        code, out, err = self.cli("teams", "settings-preview", self.platform, "--file", path, "--persona", "it")
        self.assertEqual(code, 0, err)
        self.assertIn("security", out)
        self.assertEqual(len(self.kinds()), before)
        self.assertFalse(team_settings.is_set(team_settings.read(self.factory, self.platform)))

    def test_FR_TCL1_AC_3_set_is_signed_needs_a_reason_to_loosen_and_undo_puts_back_exactly(self):
        path = self.body({"enforcement": {"levels": {"prod": {"security": "enforce"}}}})
        code, out, err = self.cli("teams", "settings-set", self.platform, "--file", path, *IT)
        self.assertEqual(code, 0, err)
        self.assertEqual(ke.cell(self.factory, self.loans, "prod", "security")["level"], "enforce")
        self.assertIn(team_settings.SET_KIND, self.kinds())
        loose = self.body({"enforcement": {"levels": {"prod": {"security": "off"}}}})
        code, _, err = self.cli("teams", "settings-set", self.platform, "--file", loose, *IT)
        self.assertEqual(code, 2)
        self.assertIn("reason", err)
        code, _, err = self.cli("teams", "settings-set", self.platform, "--file", path, "--person", "Aino Example",
                                "--persona", "developer")
        self.assertEqual(code, 2, err)                         # in a team, only IT
        code, out, err = self.cli("teams", "settings-undo", self.platform, *IT)
        self.assertEqual(code, 0, err)
        self.assertFalse(team_settings.is_set(team_settings.read(self.factory, self.platform)))
        self.assertIn(team_settings.UNDONE_KIND, self.kinds())

    def test_FR_TCL1_AC_3_a_file_that_is_not_an_object_is_refused_in_one_line(self):
        path = self.tmp / "bad.json"
        path.write_text("[1, 2]", encoding="utf-8")
        code, _, err = self.cli("teams", "settings-set", self.platform, "--file", str(path), *IT)
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)


class AddressCliTest(CliCase):
    def test_FR_TCL1_AC_4_address_show_says_where_links_point_and_why(self):
        code, out, err = self.cli("address", "show")
        self.assertEqual(code, 0, err)
        self.assertIn("Links point at", out)
        self.assertIn("only on this machine", out)

    def test_FR_TCL1_AC_5_address_set_saves_removes_and_refuses_http_or_an_inner_ip(self):
        dev = ["--person", "Aino Example", "--persona", "developer"]        # one person working alone
        code, out, err = self.cli("address", "set", "https://cockpit.example.org", *dev, "--reason", "the front")
        self.assertEqual(code, 0, err)
        self.assertEqual(cockpit_address.stored(self.factory), "https://cockpit.example.org")
        for bad in ("http://cockpit.example.org", "https://10.0.0.5"):
            code, _, err = self.cli("address", "set", bad, *dev)
            self.assertEqual(code, 2, bad)
            self.assertNotIn("Traceback", err)
        self.assertEqual(cockpit_address.stored(self.factory), "https://cockpit.example.org")
        code, out, err = self.cli("address", "set", "", *dev)
        self.assertEqual(code, 0, err)
        self.assertIsNone(cockpit_address.stored(self.factory))
        self.assertIn(cockpit_address.SET_KIND, self.kinds())

    def test_FR_TCL1_AC_6_address_test_fetches_once_and_records_nothing(self):
        before = len(self.kinds())
        calls = []

        def refuse(req, timeout):
            calls.append(req.full_url)
            raise OSError("no route")

        with mock.patch("kernel.cockpit_address_steps._send", refuse):
            code, out, err = self.cli("address", "test", "--url", "https://cockpit.example.org")
        self.assertEqual(code, 0, err)
        self.assertEqual(calls, ["https://cockpit.example.org/"])
        self.assertIn("does not answer", out)
        self.assertEqual(len(self.kinds()), before)


if __name__ == "__main__":
    unittest.main()
