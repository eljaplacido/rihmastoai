"""FR-STA1-AC-20, AC-21 in a real browser (headless Chrome): Owners, Decisions, Contracts and Agent workflow drawers
on Project status, dark at 1440 px and light at 390 px. Skipped when Chrome is not installed."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from board_ui_base import BoardUiCase


class StatusStructuresUiTest(BoardUiCase):
    @classmethod
    def prepare(cls) -> None:
        gh = cls.main / ".github"
        gh.mkdir(parents=True, exist_ok=True)
        (gh / "CODEOWNERS").write_text("# Generated from contracts/registry.toml\n/src/ @mira\n", encoding="utf-8")
        (gh / "pull_request_template.md").write_text("## Checklist\n- [ ] Tests run\n", encoding="utf-8")
        adrs = cls.main / "docs" / "adr"
        adrs.mkdir(parents=True, exist_ok=True)
        (adrs / "0001-use-sqlite.md").write_text("# Use SQLite for local state\n", encoding="utf-8")
        ev = cls.main / "evals"
        ev.mkdir(parents=True, exist_ok=True)
        (ev / "golden.yaml").write_text("- input: hello\n  expect: world\n", encoding="utf-8")
        cdir = cls.main / "contracts"
        cdir.mkdir(parents=True, exist_ok=True)
        (cdir / "verify_contracts.py").write_text("print('ok')\n", encoding="utf-8")
        claude = cls.main / ".claude"
        claude.mkdir(parents=True, exist_ok=True)
        (claude / "settings.json").write_text(json.dumps({"hooks": {"Stop": ["python contracts/verify_contracts.py"]}}),
                                              encoding="utf-8")

    def test_FR_STA1_AC_20_structure_drawers_open_dark_light_wide_narrow(self) -> None:
        b = self.browser
        self.start()
        self.step("Owners, Decisions and Contracts drawers, dark and wide")
        self.overview()
        b.click('[data-control="ps_owners"]', what="Owners drawer")
        owners = self.drawer_text()
        self.assertIn("generated from contracts/registry.toml", owners)
        self.close_drawer()
        b.click('[data-control="ps_decisions"]', what="Decisions drawer")
        decs = self.drawer_text()
        self.assertIn("Use SQLite for local state", decs)
        self.close_drawer()
        b.click('[data-control="ps_contracts"]', what="Contracts drawer")
        cons = self.drawer_text()
        self.assertIn("verify gate (Stop hook)", cons)
        self.close_drawer()
        self.fits()
        self.step("Agent workflow drawer, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.click('[data-control="ps_agent"]', what="Agent workflow drawer")
        agent = self.drawer_text()
        self.assertIn("golden.yaml", agent)
        self.assertIn("Tests run", agent)
        self.close_drawer()
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
