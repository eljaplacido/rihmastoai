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
        feed = (b'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Evals</title><entry>'
                b'<title>Prompt injection evals</title><updated>2026-12-01</updated>'
                b'<link href="https://example.org/evals/1"/></entry></feed>')
        with mock.patch("kernel.research_sources.fetch", return_value=("application/atom+xml", feed)):   # FR-RSH1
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
            {"message": {"text": "HQ-001 Looks great from legal lens!", "from": {"username": "mari_legal"}}},
            secret_header="hook-secret-xyz", environ=env,
        )
        self.assertTrue(ing["recorded"])
        self.assertEqual(ing["from"], "@mari_legal")
        self.assertEqual(ing["ask_ref"], "HQ-001")   # an ask id (FR-ITR1)

    def test_E_quorum_path_guard_deo_signing_action_gate_and_blocked_context(self) -> None:
        import tempfile

        from kernel import action_gate, assistant_live, deo, pack_sign, path_guard, quorum
        from kernel.canon import DecisionRefused

        # 1. N-of-M Multi-Lens Quorum & no-self-approval separation of duties
        quorum.set_policy(self.p, required_approvals=2, no_self_approval=True, require_touched_lenses=True,
                          person="Elja", persona="business_owner")
        card = change.submit(self.p, persona="developer", person="Alice",
                             text="Update customer GDPR retention table and OAuth token")
        with self.assertRaises(DecisionRefused):
            quorum.endorse(self.p, card["id"], person="Alice", persona="developer", lens="security", verdict="approve")
        st1 = quorum.endorse(self.p, card["id"], person="Mari", persona="compliance", lens="legal", verdict="approve")
        self.assertFalse(st1["satisfied"])
        self.assertEqual(st1["approvals_count"], 1)
        st2 = quorum.endorse(self.p, card["id"], person="Elja", persona="it", lens="security", verdict="approve")
        self.assertEqual(st2["approvals_count"], 2)

        # 2. Declared allowed_paths / forbidden_paths scope guard
        path_guard.set_policy(self.p, allowed_paths=["src/**", "tests/**"], forbidden_paths=["src/auth/**"],
                              person="Elja", persona="developer")
        ok_chk = path_guard.check(self.p, ["src/app.py", "tests/test_app.py"])
        self.assertEqual(ok_chk["verdict"], "pass")
        bad_chk = path_guard.check(self.p, ["src/auth/login.py", "infra/prod.tf"])
        self.assertEqual(bad_chk["verdict"], "violation")
        self.assertIn("src/auth/login.py", bad_chk["forbidden_hits"])
        self.assertIn("infra/prod.tf", bad_chk["out_of_scope"])

        # 3. Portable DEO + GitHub PR workflow + offline Ed25519 sign/verify (when OpenSSL installed)
        Canon(self.p).decide(card["id"], verdict="accept", person="Elja", persona="product_owner", reason="Reviewed")
        exported = deo.export_deo(self.factory, self.p)
        self.assertEqual(exported["deo"]["schema"], "rihmasto.deo.v1")
        self.assertTrue(exported["digest"].startswith("sha256:"))
        self.assertIn("rihmasto-deo-gate", deo.github_workflow_yaml(self.p))
        if pack_sign.openssl_path():
            with tempfile.TemporaryDirectory() as kdir:
                priv, pub = Path(kdir) / "k.pem", Path(kdir) / "k.pub"
                pack_sign.generate_keypair(priv, pub)
                sig = pack_sign.sign(exported["deo"], priv)
                ver = pack_sign.verify(exported["deo"], sig, pub)
                self.assertTrue(ver["valid"])
                tampered = dict(exported["deo"], project="evil")
                self.assertFalse(pack_sign.verify(tampered, sig, pub)["valid"])

        # 4. Inline Ask-Before-Execute agent action queue (approve / edit / reject)
        req = action_gate.request_approval(self.p, agent="agy", action="kubectl apply -f prod.yaml",
                                           risk="high", rollback="kubectl rollout undo", operator="Elja")
        self.assertEqual(req["state"], "pending")
        dec = action_gate.decide(self.p, req["id"], verdict="edit", person="Elja", persona="it",
                                 edited_action="kubectl apply --dry-run=client -f prod.yaml")
        self.assertEqual(dec["state"], "approved")
        self.assertIn("--dry-run=client", dec["edited_action"])

        # 5. Ask Rihma live context includes blocked/escalated tasks so T-002 failures are always explained
        # The real shapes: the contract's tasks carry no status (kernel/compile.py); tasks.json holds the state
        # keyed by task id with each round's GateResult.to_dict() (kernel/dispatch.py) (M-022).
        self.p.write("contract.json", {"tasks": [{"id": "T-001", "title": "Add the store", "criteria": [],
                                                  "scope": {}, "depends_on": []},
                                                 {"id": "T-002", "title": "Fix store SQL", "criteria": [],
                                                  "scope": {}, "depends_on": []}]})
        self.p.write("tasks.json", {
            "T-001": {"status": "merged", "rounds": []},
            "T-002": {"status": "escalated", "card": "C-esc-1",
                      "rounds": [{"round": 1, "cell": "c1",
                                  "gate": {"task": "T-002", "base": "a", "head": "b", "verdict": "failed",
                                           "objections": ["pytest collection error"], "signals": []}}]}})
        live = assistant_live.gather(self.p)
        self.assertEqual(len(live["blocked_tasks"]), 1)
        self.assertEqual(live["blocked_tasks"][0]["task"], "T-002")
        self.assertEqual(live["blocked_tasks"][0]["title"], "Fix store SQL")
        self.assertEqual(live["blocked_tasks"][0]["status"], "escalated")
        self.assertEqual(live["blocked_tasks"][0]["last_gate"], "failed")
        self.assertEqual(live["blocked_tasks"][0]["card"], "C-esc-1")
        self.assertIn("collection error", live["blocked_tasks"][0]["reason"])
        # With no objections, the failing signals say why
        self.p.write("tasks.json", {"T-002": {"status": "escalated", "rounds": [{"gate": {
            "verdict": "failed", "objections": [],
            "signals": [{"name": "tests", "verdict": "passed", "detail": ""},
                        {"name": "trace", "verdict": "failed", "detail": "AC-2 named by no test"}]}}]}})
        reason = assistant_live.gather(self.p)["blocked_tasks"][0]["reason"]
        self.assertIn("trace", reason)
        self.assertIn("AC-2 named by no test", reason)
        self.assertNotIn("tests", reason)


if __name__ == "__main__":
    unittest.main()
