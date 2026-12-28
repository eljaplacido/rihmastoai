import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from adapters.gnomodian_bridge import (  # noqa: E402
    build_gnomodian_decision_receipt,
    ingest_gnomodian_escalation,
    sign_gnomodian_payload,
    verify_gnomodian_webhook,
)
from adapters.gnomon_ingest import engine_telemetry, inspect_gnomon_surface_posture  # noqa: E402


class GnomodianBridgeTest(unittest.TestCase):
    def test_webhook_hmac_verification(self):
        secret = "whsec_test_123"
        raw = json.dumps({"event": "decision.escalated_hitl", "org": "elja"}).encode("utf-8")
        sig = sign_gnomodian_payload(raw, secret)
        self.assertTrue(verify_gnomodian_webhook(raw, sig, secret))
        self.assertFalse(verify_gnomodian_webhook(raw, "sha256=deadbeef", secret))
        self.assertFalse(verify_gnomodian_webhook(raw, sig, "wrong"))
        self.assertFalse(verify_gnomodian_webhook(raw, None, secret))

    def test_ingest_normalizes_metadata_and_refuses_source_code(self):
        sig = ingest_gnomodian_escalation({
            "event": "decision.escalated_hitl",
            "data": {
                "org": "Elja",
                "decision_id": "dec-1",
                "repo": "gnomonharness",
                "rationale": "Promote gate from observe to prevent",
                "surface_hash": "abc123",
            },
        })
        self.assertEqual(sig["org"], "elja")
        self.assertEqual(sig["target_id"], "gnomonharness")
        self.assertTrue(sig["metadata_only"])

        with self.assertRaises(ValueError):
            ingest_gnomodian_escalation({
                "event": "decision.escalated_hitl",
                "data": {"org": "elja", "repo": "x", "diff": "+secret line"},
            })

        with self.assertRaises(ValueError):
            ingest_gnomodian_escalation({
                "event": "unknown.event",
                "data": {"org": "elja"},
            })

    def test_decision_receipt_is_hashed_and_signed(self):
        receipt = build_gnomodian_decision_receipt(
            org="elja",
            decision_id="dec-7",
            verdict="approved",
            actor="elja",
            rationale="Verified CI green",
            surface_hash="deadbeef",
            secret="whsec_test_123",
        )
        self.assertEqual(receipt["schema"], "rihmasto.gnomodian_receipt/1")
        self.assertEqual(receipt["verdict"], "approved")
        self.assertTrue(receipt["receipt_sha256"])
        self.assertTrue(receipt["signature"].startswith("sha256="))

    def test_inspect_gnomon_surface_posture_detects_audit_lessons(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertFalse(inspect_gnomon_surface_posture(root)["has_surface"])

            gdir = root / ".gnomon"
            gdir.mkdir()
            (gdir / "config.toml").write_text("[audit]\nenabled = false\n", encoding="utf-8")
            (gdir / "policy.toml").write_text('[approval]\ngate = "on_write"\n', encoding="utf-8")
            p1 = inspect_gnomon_surface_posture(root)
            self.assertTrue(p1["paper_only_surface"])
            self.assertTrue(p1["friction_risk"])
            self.assertEqual(p1["adoption_stage"], 0)

            (gdir / "config.toml").write_text(
                '[audit]\nenabled = true\n[verify]\ncommand = "npm test"\n[context.side_ops]\nenabled = true\n',
                encoding="utf-8",
            )
            (gdir / "policy.toml").write_text(
                '[approval]\ngate = "on_write"\nreadonly_bash = "allow"\n',
                encoding="utf-8",
            )
            p2 = inspect_gnomon_surface_posture(root)
            self.assertFalse(p2["paper_only_surface"])
            self.assertFalse(p2["friction_risk"])
            self.assertTrue(p2["side_ops_enabled"])
            self.assertEqual(p2["adoption_stage"], 4)

    def test_engine_telemetry_extracts_etp_v1_synergy_fields(self):
        rec = {
            "volatile": {
                "model_calls": {
                    "calls": [
                        {
                            "engine_telemetry": {
                                "kv_peak_pct": 61.5,
                                "decode_tps": 64.5,
                                "cache_hit_ratio": 0.9343,
                                "spec_accept_rate": 0.8,
                                "mean_entropy": 0.55,
                                "uncached_prefill_tokens": 273,
                                "cache_priority": "ephemeral",
                                "agent_phase": "verify",
                                "sessions_released": 1,
                            }
                        }
                    ]
                }
            }
        }
        tel = engine_telemetry(rec)
        self.assertIsNotNone(tel)
        self.assertEqual(tel["spec_accept_rate"], 0.8)
        self.assertEqual(tel["mean_entropy"], 0.55)
        self.assertEqual(tel["uncached_prefill_tokens"], 273)
        self.assertEqual(tel["ephemeral_side_ops"], 1)
        self.assertEqual(tel["sessions_released"], 1)
        self.assertEqual(tel["agent_phase_counts"], {"verify": 1})
        self.assertIsNone(engine_telemetry({}))


if __name__ == "__main__":
    unittest.main()
