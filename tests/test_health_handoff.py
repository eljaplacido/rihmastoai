"""Hand a Health failure to a coding agent (FR-HLT2-AC-9): given a failing check with secret-scan hits, the brief's
own section names the check, its cause, the files as file:lines without a value, the fix and how to verify; the
route, the command line and Ask Rihma give it; the ledger's agent_handoff names the check; a passing check and an
unknown one are refused.

Generic fixtures: a planned project made in a temporary home with one hit kept by hand (tests/health_fakes.py).
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase, model  # noqa: E402
from health_fakes import HIT, keep_hit  # noqa: E402

from kernel import agent_bridge as bridge  # noqa: E402
from kernel import health_handoff  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.compile import compile_project  # noqa: E402
from kernel.intake import intake  # noqa: E402
from kernel.spec import make_spec  # noqa: E402

IDEA = "Our team keeps losing track of who borrowed the drills and laptops."
WHO = {"person": "Dana Example", "persona": "developer"}


class HandoffCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.factory.new_project("Equipment loans", mode="assume", maturity="demo")
        intake(self.p, IDEA, model=model(), requested_by="Aino")
        make_spec(self.p, model=model())
        compile_project(self.p)
        keep_hit(self.p)
        cstore.enable(self.p, "secrets", **WHO)
        cstore.enable(self.p, "ci", **WHO)
        self.record("secrets", {"verdict": "failed", "summary": "1 needs a look", "cause": "secrets_look",
                                "evidence": ["app/settings.py:3 RT-SECRET-ENTROPY TOKEN = \"ab***\""]})
        self.record("ci", {"verdict": "passed", "summary": "the last run passed", "evidence": []})

    def record(self, key, out):
        cstore.record(self.p, key, cstore.enabled(self.p)[key], out, via="person", **WHO)


class SectionTest(HandoffCase):
    def test_FR_HLT2_AC_9_the_section_names_the_check_cause_files_fix_and_how_to_verify(self):
        s = health_handoff.section(self.p, "secrets")
        self.assertEqual((s["check"], s["state"], s["cause"]["id"]), ("secrets", "look", "secrets_look"))
        self.assertEqual([(w["file"], w["lines"]) for w in s["where"]], [(HIT["file"], ["3"])])
        text = health_handoff.render(s)
        for head in ("## The failing check", "## Why it fails", "## Where", "## The fix", "## How to verify"):
            self.assertIn(head, text)
        self.assertIn("- app/settings.py:3: no sign it is a fixture", text)
        self.assertIn("Run again", text)
        self.assertNotIn("TOKEN = \"ab", text.split("## Where", 1)[1].split("```", 1)[0])   # no value in Where
        self.assertEqual(health_handoff.goal_line(s), "Make " + s["label"] + " pass on Equipment loans: "
                         + s["cause"]["title"])

    def test_FR_HLT2_AC_9_a_passing_or_unknown_check_is_refused(self):
        with self.assertRaises(ValueError) as err:
            health_handoff.section(self.p, "ci")
        self.assertIn("it passes: nothing to hand off", str(err.exception))
        with self.assertRaises((KeyError, ValueError)):
            health_handoff.section(self.p, "licences")
        with self.assertRaises(ValueError):
            health_handoff.valid("Secrets; rm -rf")

    def test_FR_HLT2_AC_9_the_brief_carries_the_section_and_the_goal(self):
        b, text = health_handoff.with_check(self.p, bridge.brief(self.p), "secrets")
        self.assertTrue(b["goal"].startswith("Make "))
        self.assertTrue(text.startswith(bridge.render(b).split("\n", 1)[0]))
        self.assertIn("## The failing check", text)


class RouteTest(HandoffCase):
    def api(self):
        from cockpit.bridge_routes import BridgeRoutes

        p, factory = self.p, self.factory

        class Api(BridgeRoutes):
            server = None

            def _project(self, pid):
                return p

            def _who(self, body, pid):
                return body.get("person"), body.get("persona")

        api = Api()
        api.factory = factory
        return api

    def test_FR_HLT2_AC_9_the_route_gives_the_section_and_the_ledger_names_the_check(self):
        from cockpit import server

        code, out = self.api().get_handoff(self.p.pid, {"to": "claude-code", "check": "secrets"})
        self.assertEqual(code, 200)
        self.assertIn("## How to verify", out["markdown"])
        self.assertEqual(out["brief"]["check"]["check"], "secrets")
        code, out = self.api().post_handoff(self.p.pid, {"to": "claude-code", "via": "copy", "check": "secrets",
                                                         **WHO})
        self.assertEqual(code, 201)
        led = self.p.ledger().of_kind("agent_handoff")[-1]["event"]["payload"]
        self.assertEqual((led["check"], led["cause"], led["to"]), ("secrets", "secrets_look", "claude-code"))
        self.assertIn("For the failing check secrets", out["message"]["text"])
        with self.assertRaises(server.ApiError) as err:
            self.api().get_handoff(self.p.pid, {"check": "ci"})
        self.assertEqual(err.exception.status, 400)

    def test_FR_HLT2_AC_9_the_command_line_prints_the_section(self):
        from kernel.cli import main

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["--home", str(self.factory.home), "handoff", self.p.pid, "--check", "secrets",
                                   "--json"]), 0)
        got = json.loads(out.getvalue())
        self.assertIn("## The fix", got["markdown"])
        self.assertEqual(got["brief"]["check"]["check"], "secrets")


class HandoffChatTest(HandoffCase):
    def test_FR_HLT2_AC_9_ask_hand_the_secrets_failure_to_claude_code(self):
        from kernel.assistant import ask

        got = ask(self.factory, "hand the secrets failure to Claude Code", persona="developer", project_id=self.p.pid)
        self.assertEqual(got["navigate"]["route"], f"#/p/{self.p.pid}/checks?explain=secrets")
        self.assertEqual(got["navigate"]["control"], "health_handoff")
        step = got["plan"]["steps"][0]
        self.assertEqual(step["action"], {"kind": "handoff", "to": "claude-code", "check": "secrets"})
        self.assertIn(f"rihmasto handoff {self.p.pid} --check secrets", got["propose"][0]["args"]["text"])
        self.assertIn(health_handoff.section(self.p, "secrets")["cause"]["title"], got["answer"])

    def test_FR_HLT2_AC_9_ask_to_hand_a_passing_check_says_so(self):
        from kernel.assistant import ask

        got = ask(self.factory, "hand the CI failure to Claude Code", persona="developer", project_id=self.p.pid)
        self.assertIn("Nothing named there is failing", got["answer"])
        self.assertEqual(got.get("propose") or [], [])

    def test_FR_HLT2_AC_9_ask_hand_this_failing_check_when_all_pass_never_hands_gap_or_falls_through(self):
        from kernel.assistant import ask

        self.record("secrets", {"verdict": "passed", "summary": "clean", "evidence": []})
        got = ask(self.factory, "hand this failing check to Claude Code", persona="developer", project_id=self.p.pid)
        self.assertIn("failing", got["answer"].lower())
        self.assertNotIn("Models setup", got["answer"])
        self.assertEqual(got.get("propose") or [], [])
        self.assertEqual(got["navigate"], {"route": f"#/p/{self.p.pid}/checks", "control": "health_run"})


if __name__ == "__main__":
    unittest.main()
