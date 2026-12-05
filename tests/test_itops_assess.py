"""FR-ITO1 with FR-AUT1 (M-091): a run_assessment automation keeps the assessment it names. Editing one only by its
name, or from a builder that sends no target, never turns it into the repository's code assessment; the builder
offers every target run_assessment takes."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import automations as au  # noqa: E402
from kernel import itops_assess, role_evals  # noqa: E402

IT = {"person": "Ilkka Example", "persona": "it"}


def targeted(pid, target="evalsets"):
    return {"name": "Weekly eval sets", "trigger": {"kind": "schedule", "weekly": "mon 05:00"},
            "action": {"kind": "run_assessment", "target": target}, "scope": {"kind": "project", "projects": [pid]}}


def ui_action(**extra):
    """The action as the builder before M-091 sent it: every field it has, and no target."""
    return {"kind": "run_assessment", "text": "", "folder": "", "subscription": "", "project": None, "verifier": True,
            "targets": [], "environment": None, "every": None, "eval": None, "check": None, **extra}


class KeepTargetTest(FactoryTestCase):
    def test_FR_AUT1_AC_1_editing_a_targeted_assessment_keeps_its_target(self):
        p = self.new()
        a = au.add(self.factory, targeted(p.pid), **IT)
        self.assertEqual(a["action"]["target"], "evalsets")
        renamed = au.edit(self.factory, a["id"], {"name": "Eval sets on Mondays"}, **IT)
        self.assertEqual(renamed["action"]["target"], "evalsets")
        sent = au.edit(self.factory, a["id"], {"name": "Eval sets, again", "action": ui_action()}, **IT)
        self.assertEqual(sent["action"], {"kind": "run_assessment", "target": "evalsets"})   # an older client
        chosen = au.edit(self.factory, a["id"], {"action": ui_action(target="evalset:role:ask_answers")}, **IT)
        self.assertEqual(chosen["action"]["target"], "evalset:role:ask_answers")
        cleared = au.edit(self.factory, a["id"], {"action": ui_action(target=None)}, **IT)   # the person's choice
        self.assertNotIn("target", cleared["action"])
        other = au.add(self.factory, dict(targeted(p.pid), action={"kind": "align_scan"}), **IT)
        changed = au.edit(self.factory, other["id"], {"action": ui_action()}, **IT)
        self.assertNotIn("target", changed["action"])                  # nothing to keep: it was no assessment


class OfferedTest(CockpitTestCase):
    def test_FR_AUT1_AC_14_the_builder_offers_every_assessment_target_by_the_name_run_assessment_takes(self):
        self.factory.new_project("Loans", mode="mixed", maturity="demo")
        status, out, _ = self.call("GET", "/api/automations")
        self.assertEqual(status, 200)
        ids = [t["id"] for t in out["assess_targets"]]
        for want in ("evalsets", "infra", "code", "alignment", "optimise", "gnomon:security", "family:tls",
                     *(f"evalset:role:{sid}" for sid in role_evals.SETS)):
            self.assertIn(want, ids)
        for tid in ids:                                     # each one is a target run_assessment takes as it is
            self.assertEqual(itops_assess.fields(None, {"target": tid}), {"target": tid}, tid)

    def test_FR_AUT1_AC_14_one_unreadable_checks_file_never_breaks_the_automations_page(self):
        kept = self.factory.new_project("Loans", mode="mixed", maturity="demo")
        broken = self.factory.new_project("Ledger", mode="mixed", maturity="demo")
        kept.path("checks.json").write_text('{"enabled": {"tls": {}}}', encoding="utf-8")
        broken.path("checks.json").write_text("{broken", encoding="utf-8")
        status, out, _ = self.call("GET", "/api/automations")
        self.assertEqual(status, 200, out)
        ids = [t["id"] for t in out["assess_targets"]]
        self.assertIn("evalsets", ids)
        self.assertIn("check:tls", ids)                          # the readable project's checks are still offered


if __name__ == "__main__":
    unittest.main()
