"""Tests for Iterations A-D:
- A: kernel/judgement.py (missing lenses detection & anti-rubber-stamp quality metrics)
- B: kernel/agent_drift.py (IDE vs Rihmasto report, context drift, tool usage, Dev-to-Deploy sync alerts)
- D: kernel/research.py (governed external sanity-checks, confidential guard, proposal promotion)
- D: kernel/telegram_bot.py (IT env-var-only config, direct group send, secret-verified webhook ingest)
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import agent_drift, change, hitl, judgement, research, telegram_bot  # noqa: E402
from kernel.canon import Canon  # noqa: E402


class EvolutionTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.p = self.new(title="Sales Platform")

    def test_A_lenses_detection_and_anti_rubber_stamp_metrics(self) -> None:
        res = judgement.analyze_item(
            "Migrate customer billing database schema and add OAuth token retention policy under GDPR",
            covered_personas=["developer"],
        )
        touched_ids = {x["id"] for x in res["touched"]}
        missing_ids = {x["id"] for x in res["missing"]}
        self.assertTrue({"customer", "business", "data", "security", "legal"}.issubset(touched_ids))
        self.assertIn("legal", missing_ids)
        self.assertIn("security", missing_ids)

        # Under MIN_SAMPLE: honest not_measured
        q0 = judgement.quality_metrics(self.factory, self.p)
        self.assertFalse(q0["measured"])
        self.assertEqual(q0["risk"], "not_measured")

        # 3 fast unchallenged approvals -> high rubber-stamp risk
        canon = Canon(self.p)
        for i in range(3):
            card = change.submit(self.p, persona="product_owner", person="Elja", text=f"Quick update {i}")
            canon.decide(card["id"], verdict="accept", person="Elja", persona="product_owner", reason="")
        q1 = judgement.quality_metrics(self.factory, self.p)
        self.assertTrue(q1["measured"])
        self.assertEqual(q1["decided_total"], 3)
        self.assertEqual(q1["fast_approvals"], 3)
        self.assertEqual(q1["risk"], "high")

    def test_B_agent_drift_and_proactive_sync_investigation(self) -> None:
        self.p.update_meta(areas=[{"name": "core", "path": "src/core"}])
        fake_sessions = [{
            "harness": "claude-code", "active": True,
            "tools": {"Edit": 4, "Bash": 2},
            "files_touched": ["src/core/a.py", "docs/x.md", "scripts/y.py", "tmp/z.py"],
        }]
        with mock.patch("kernel.agent_drift._safe_local", return_value={"measured": True, "sessions": fake_sessions,
                                                                        "cannot_see": []}), \
             mock.patch("kernel.agent_drift._safe_wip", return_value={"measured": True, "branch": "feat/x",
                                                                      "work": {"total": 6}, "areas": []}):
            rep = agent_drift.report(self.p)
            self.assertEqual(rep["ide_vs_rihmasto"]["ide_active"], 1)
            self.assertEqual(rep["tool_usage"]["total_tool_calls"], 6)
            self.assertEqual(rep["context_drift"]["state"], "drifting")
            self.assertEqual(len(rep["context_drift"]["off_scope_files"]), 3)

            # Open HITL ask + open card touching legal lens -> alerts surface cleanly
            hitl.ask(self.p, text="Approve GDPR retention?", kind="decision", family="legal",
                     options=["Approve", "Reject"], to_persona="compliance", person="Elja", persona="product_owner")
            change.submit(self.p, persona="product_owner", person="Elja", text="GDPR personal data export")
            sync = agent_drift.investigate_sync(self.factory, self.p)
            cats = {a["category"] for a in sync["alerts"]}
            self.assertIn("ide_sync", cats)
            self.assertIn("hitl", cats)
            self.assertIn("judgement", cats)

    def test_D_research_sanity_check_confidential_guard_and_promote(self) -> None:
        rep = research.run(self.factory, self.p, topic="evals_check",
                           query="Validate our agent drift evals", person="Elja", persona="developer")
        self.assertEqual(rep["id"], "RES-0001")
        self.assertTrue(rep["recommendations"])
        self.assertTrue(rep["references"])
        promoted = research.promote(self.p, rep["id"], 0, person="Elja", persona="developer")
        self.assertTrue(str(promoted["card"]).startswith("C-"))

        # Confidential projects must block external research
        self.p.update_meta(confidential=True)
        with self.assertRaises(ValueError):
            research.run(self.factory, self.p, topic="models_fit", person="Elja", persona="developer")

    def test_D_telegram_bot_zero_secret_config_send_and_webhook_ingest(self) -> None:
        # Reject raw token instead of env var name
        with self.assertRaises(ValueError):
            telegram_bot.set_config(self.factory, token_env="123456:ABC-raw-secret", chat_id="-1001234567890",
                                    webhook_secret_env="TG_SEC", person="Elja", persona="it")
        cfg = telegram_bot.set_config(self.factory, token_env="TG_BOT_TOKEN", chat_id="-1001234567890",
                                      webhook_secret_env="TG_WEBHOOK_SEC", person="Elja", persona="it")
        self.assertTrue(cfg["configured"])

        env = {"TG_BOT_TOKEN": "bot-tok-test", "TG_WEBHOOK_SEC": "hook-secret-xyz"}
        sent_calls: list[tuple[str, bytes]] = []

        def fake_post(url: str, body: bytes, _headers: dict[str, str]) -> tuple[int, str]:
            sent_calls.append((url, body))
            return 200, '{"ok":true}'

        out = telegram_bot.send_message(self.factory, "Check /o/ preview and /r/ link", environ=env, post=fake_post)
        self.assertTrue(out["ok"])
        self.assertEqual(len(sent_calls), 1)
        self.assertIn("api.telegram.org/bot", sent_calls[0][0])

        # Webhook rejects bad secret, accepts valid secret and logs to project channel
        with self.assertRaises(PermissionError):
            telegram_bot.ingest_webhook(self.factory, self.p, {"message": {"text": "hi"}},
                                        secret_header="wrong", environ=env)
        ing = telegram_bot.ingest_webhook(
            self.factory, self.p,
            {"message": {"text": "A-001 Looks great from legal lens!", "from": {"username": "mari_legal"}}},
            secret_header="hook-secret-xyz", environ=env,
        )
        self.assertTrue(ing["recorded"])
        self.assertEqual(ing["from"], "@mari_legal")
        self.assertEqual(ing["ask_ref"], "A-001")


if __name__ == "__main__":
    unittest.main()
