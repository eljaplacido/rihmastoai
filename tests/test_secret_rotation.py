"""Confirming a secret real starts its rotation (FR-HLT2-AC-1): one change card per file, from Health and from the
Assessment, never twice while it is open, naming the file, lines and rule but never the value; done once the card is
decided and a scan no longer finds a value on those lines. Ask Rihma says it and lists the rotations.

Generic fixtures: a project made in a temporary home and one hit kept by hand (tests/health_fakes.py).
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from health_fakes import HIT, keep_hit  # noqa: E402

from kernel import secret_rotation  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.checks import secret_hits as sh  # noqa: E402

WHO = {"person": "Dana Example", "persona": "developer"}


class RotationTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Shop")
        keep_hit(self.p)

    def test_FR_HLT2_AC_1_confirm_real_on_health_files_one_rotation_card_without_the_value(self):
        out = sh.mark(self.p, [HIT["file"]], "real", **WHO)
        self.assertEqual(len(out["rotation"]), 1)
        got = out["rotation"][0]
        self.assertTrue(got["new"])
        card = Canon(self.p).get_card(got["card"])
        text = card["payload"]["text"]
        self.assertTrue(text.startswith("[rotation] Rotate the password or key found in app/settings.py (line 3)"))
        self.assertIn("RT-SECRET-ENTROPY", text)
        self.assertNotIn("ab***", text)
        self.assertNotIn("TOKEN", text)
        kinds = [r["event"]["kind"] for r in self.p.ledger().of_kind("secret_rotation_started")]
        self.assertEqual(kinds, ["secret_rotation_started"])
        self.assertEqual(secret_rotation.state(self.p, HIT["file"]), "open")

    def test_FR_HLT2_AC_1_a_second_confirmation_never_files_a_second_card(self):
        first = sh.mark(self.p, [HIT["file"]], "real", **WHO)["rotation"][0]
        again = sh.mark(self.p, [HIT["file"]], "real", **WHO)["rotation"][0]
        self.assertEqual(again["card"], first["card"])
        self.assertFalse(again["new"])
        self.assertEqual(len(self.p.ledger().of_kind("secret_rotation_started")), 1)

    def test_FR_HLT2_AC_1_a_fixture_mark_starts_nothing(self):
        out = sh.mark(self.p, [HIT["file"]], "fixture", reason="a demo value", **WHO)
        self.assertNotIn("rotation", out)
        self.assertEqual(secret_rotation.listed(self.p), [])

    def test_FR_HLT2_AC_1_done_once_the_card_is_decided_and_the_scan_finds_no_value_there(self):
        card = sh.mark(self.p, [HIT["file"]], "real", **WHO)["rotation"][0]["card"]
        Canon(self.p).decide(card, "accept", person="Pat Example", persona="product_owner", reason="rotated")
        self.assertEqual(secret_rotation.state(self.p, HIT["file"]), "open")     # the value is still in the file
        self.p.write("checks/hits/secrets.json", {"at": "2026-12-01T10:00:00Z", "hits": [], "coverage": {}})
        self.assertEqual(secret_rotation.state(self.p, HIT["file"]), "done")
        rows = secret_rotation.listed(self.p)
        self.assertEqual([(r["file"], r["state"], r["by"]) for r in rows], [(HIT["file"], "done", "Dana Example")])

    def test_FR_HLT2_AC_1_confirm_real_on_the_assessment_starts_the_same_rotation(self):
        from kernel import assess_precise as ap

        f = {"id": "F-1", "key": "security.RT-SECRET-ENTROPY:app/settings.py:3",
             "evidence": [{"file": HIT["file"], "line": 3}]}
        record = {"id": "A-1", "checks": [f]}
        out = ap._mark_secret(self.p, record, f, "real", person="Dana Example", persona="developer",
                              at="2026-12-01T10:00:00Z", reason="")
        self.assertEqual([r["file"] for r in out["rotation"]], [HIT["file"]])
        self.assertIn("(line 3)", Canon(self.p).get_card(out["rotation"][0]["card"])["payload"]["text"])
        # and Health's own confirmation afterwards points at the same open card
        self.assertEqual(sh.mark(self.p, [HIT["file"]], "real", **WHO)["rotation"][0]["card"], out["rotation"][0]["card"])

    def test_FR_HLT2_AC_1_explain_lists_the_rotation_and_the_cause_names_it(self):
        from kernel import health_causes, health_fixes
        from kernel.checks import store as cstore

        cstore.enable(self.p, "secrets", **WHO)
        sh.mark(self.p, [HIT["file"]], "real", **WHO)
        d = health_fixes.explain(self.p, "secrets")
        self.assertEqual([r["file"] for r in d["rotations"]], [HIT["file"]])
        self.assertIn("rotation change", health_causes.of("secrets_real").fix)

    def test_FR_HLT2_AC_1_ask_rihma_says_confirming_real_starts_a_rotation_and_lists_them(self):
        from kernel import secret_chat

        sh.mark(self.p, [HIT["file"]], "real", **WHO)
        got = secret_chat.answer(self.factory, "which secrets are being rotated?", self.p, "developer")
        self.assertIn("app/settings.py", got["answer"])
        self.assertIn("(open)", got["answer"])
        self.assertIn("started by Dana Example", got["answer"])
        self.assertIn("Next: follow C-", got["answer"])
        self.assertEqual(got["navigate"]["route"], f"#/p/{self.p.pid}/checks?explain=secrets")


if __name__ == "__main__":
    unittest.main()
