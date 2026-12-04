"""The enforcement preview resolves the project's team (CO-13, FR-EPV1): a project cell set back to inherit previews the
team's level and scope, not the platform's; a platform change reaches only the projects whose team sets nothing for the
changed cell, and the others are kept with their team named. Invented fixtures."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from test_team_settings import IT, TeamsFixture  # noqa: E402

from kernel import enforcement as ke  # noqa: E402
from kernel import enforcement_preview as kprev  # noqa: E402
from kernel import team_settings  # noqa: E402

DEV = {"person": "Aino Example", "persona": "developer"}


class EnforcementPreviewTeamTest(TeamsFixture):
    def setUp(self):
        super().setUp()
        self.two_teams()
        team_settings.set(self.factory, self.platform, enforcement={"levels": {"prod": {"governance": "enforce"}}},
                          **IT)

    def test_FR_EPV1_AC_1_a_project_cell_set_to_inherit_previews_its_teams_level(self):
        ke.set_levels(self.factory, self.loans, levels={"prod": {"governance": "advise"}}, **DEV,
                      reason="a demo product")
        out = kprev.preview(self.factory, self.loans, levels={"prod": {"governance": ke.INHERIT}})
        row = next(c for c in out["changes"] if (c["env"], c["family"]) == ("prod", "governance"))
        self.assertEqual((row["from"], row["to"], row["to_scope"]), ("advise", "enforce", "team"))

    def test_FR_EPV1_AC_1_a_project_without_a_team_setting_still_inherits_the_platform(self):
        ke.set_levels(self.factory, self.orders, levels={"prod": {"governance": "enforce"}}, **DEV)
        out = kprev.preview(self.factory, self.orders, levels={"prod": {"governance": ke.INHERIT}})
        row = next(c for c in out["changes"] if (c["env"], c["family"]) == ("prod", "governance"))
        self.assertEqual((row["to"], row["to_scope"]), (ke.DEFAULT_LEVEL, "default"))

    def test_FR_EPV1_AC_2_a_platform_preview_keeps_a_project_whose_team_sets_the_cell(self):
        out = kprev.preview(self.factory, None, levels={"prod": {"governance": "require_review"}})
        self.assertIn(self.orders.pid, out["reached"])
        self.assertNotIn(self.loans.pid, out["reached"])
        kept = {k["project"]: k for k in out["kept"]}
        self.assertEqual(kept[self.loans.pid]["by"], "team")
        self.assertEqual(kept[self.loans.pid]["team"], "Platform")
        self.assertTrue(any("keep their team's setting" in line and "Platform" in line for line in out["lines"]),
                        out["lines"])

    def test_FR_EPV1_AC_2_a_project_own_setting_is_kept_as_its_own(self):
        ke.set_levels(self.factory, self.orders, levels={"prod": {"governance": "advise"}}, **DEV,
                      reason="a demo product")
        out = kprev.preview(self.factory, None, levels={"prod": {"governance": "require_review"}})
        kept = {k["project"]: k for k in out["kept"]}
        self.assertNotEqual(kept[self.orders.pid].get("by"), "team")
        self.assertTrue(any("keep their own setting" in line for line in out["lines"]), out["lines"])
        self.assertEqual(out["reached"], [])


if __name__ == "__main__":
    unittest.main()
