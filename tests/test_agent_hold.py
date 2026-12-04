"""Pause and resume a coding agent session from Rihmasto (M-143, FR-SWM2-AC-10): signed, ledgered, enforced by the live
hook at the session's next step, never a loop at its stop, and refused for a tool with no hook that can stop it."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import SID, WHO, ConnectCase, ServedCase  # noqa: E402

from kernel import (  # noqa: E402
    agent_hold,
    agent_hook,
    agent_hook_fast,
    ide_connect,
    swarm,
    swarm_ops_chat,
)
from kernel.canon import DecisionRefused  # noqa: E402

LANE = "claude-code:" + SID[:8]


def fake_run(*a, **k):
    return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()


class Hold(ConnectCase):
    def connected(self) -> None:
        self.session(self.main)
        ide_connect.connect(self.p, tool="claude", run=fake_run, which=lambda n: "claude", **WHO)

    def hook(self, event: str, payload: dict) -> dict | None:
        out = io.StringIO()
        old = sys.stdout
        sys.stdout = out
        try:
            agent_hook_fast.main(["--home", str(self.factory.home), "--pid", self.p.pid, "--harness", "claude-code",
                                  "--event", event], stdin=io.StringIO(json.dumps(payload)))
        finally:
            sys.stdout = old
        return json.loads(out.getvalue()) if out.getvalue().strip() else None

    def test_FR_SWM2_AC_10_a_pause_is_signed_ledgered_and_shown_on_the_lane(self):
        self.connected()
        got = agent_hold.hold(self.p, LANE, reason="wait for the review", **WHO)
        self.assertIn("paused", got["said"])
        held = agent_hold.held(self.p.path("."), SID)
        self.assertEqual((held["by"], held["persona"], held["reason"]), ("Dana Example", "developer", "wait for the review"))
        rec = self.p.ledger().of_kind("agent_held")[-1]["event"]
        self.assertEqual(rec["payload"], {"lane": LANE, "person": "Dana Example", "persona": "developer"})   # no reason
        lane = swarm.lane(self.p, LANE)
        self.assertIn("paused by Dana Example", lane["reach"]["held"]["said"])

    def test_FR_SWM2_AC_10_the_live_hook_stops_it_at_its_next_step_and_never_at_its_stop(self):
        self.connected()
        self.assertIsNone(self.hook("PreToolUse", {"session_id": SID, "tool_name": "Bash", "tool_input": {}}))
        agent_hold.hold(self.p, LANE, reason="wait", **WHO)
        pre = self.hook("PreToolUse", {"session_id": SID, "tool_name": "Bash", "tool_input": {}})
        self.assertIs(pre["continue"], False)
        self.assertEqual(pre["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("Paused from Rihmasto by Dana Example: wait", pre["stopReason"])
        for event in ("PostToolUse", "UserPromptSubmit"):
            self.assertIs(self.hook(event, {"session_id": SID})["continue"], False, event)
        self.assertIsNone(self.hook("Stop", {"session_id": SID}))      # no block at its stop: never a loop
        self.assertIsNone(self.hook("PreToolUse", {"session_id": "ffffffff-0000", "tool_name": "Bash"}))   # another
        slow = agent_hook.handle(self.factory.home, self.p.pid, "claude-code", "UserPromptSubmit",
                                 {"session_id": SID})
        self.assertIs(slow["continue"], False)
        self.assertTrue(agent_hook.read_presence(self.p)[SID].get("paused"))

    def test_FR_SWM2_AC_10_the_hook_runs_isolated_and_a_broken_home_never_stands_in_the_way(self):
        script = ide_connect.live_command(self.p, "PreToolUse")
        self.assertIn(" -I ", script)
        done = subprocess.run([sys.executable, "-I", agent_hook_fast.__file__, "--home", str(self.tmp / "nowhere"),
                               "--pid", "nope", "--harness", "claude-code", "--event", "PreToolUse"],
                              input="{not json", capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.assertIn("PreToolUse", ide_connect.LIVE_EVENTS)

    def test_FR_SWM2_AC_10_resume_takes_the_hold_away_and_says_how_it_goes_on(self):
        self.connected()
        agent_hold.hold(self.p, LANE, **WHO)
        out = agent_hold.release(self.p, LANE, active=True, **WHO)
        self.assertEqual(out["how"], "continue")
        self.assertIsNone(agent_hold.held(self.p.path("."), SID))
        self.assertIsNone(self.hook("PreToolUse", {"session_id": SID, "tool_name": "Bash"}))
        agent_hold.hold(self.p, LANE, **WHO)
        self.assertEqual(agent_hold.release(self.p, LANE, active=False, **WHO)["how"], "resume_headless")
        self.assertEqual(len(self.p.ledger().of_kind("agent_released")), 2)
        with self.assertRaises(DecisionRefused):
            agent_hold.release(self.p, LANE, **WHO)            # not paused

    def test_FR_SWM2_AC_10_refused_for_another_tool_a_non_person_and_a_persona_that_may_not(self):
        with self.assertRaises(DecisionRefused) as e:
            agent_hold.hold(self.p, "cursor:c0ffee00", **WHO)
        self.assertIn("no hook Rihmasto can stop it with", str(e.exception))
        with self.assertRaises(DecisionRefused):
            agent_hold.hold(self.p, LANE, person="bot", persona="developer")
        with self.assertRaises(DecisionRefused):
            agent_hold.hold(self.p, LANE, person="Dana Example", persona="business_owner")
        with self.assertRaises(ValueError):
            agent_hold.hold(self.p, "claude-code:", **WHO)

    def test_FR_SWM2_AC_10_ask_rihma_proposes_the_pause_and_the_resume_from_the_real_state(self):
        self.connected()
        a = swarm_ops_chat.answer(self.factory, "pause the claude code session", self.p, "developer")
        self.assertEqual(a["propose"][0]["args"]["op"], "hold_session")
        self.assertEqual(a["propose"][0]["args"]["lane"], LANE)
        self.assertIsNone(swarm_ops_chat.answer(self.factory, "pause the agent", self.p, "developer"))  # the project's
        self.assertIsNone(swarm_ops_chat.answer(self.factory, "please pause the agent", self.p, "developer"))
        self.assertIsNone(swarm_ops_chat.answer(self.factory, "can you pause the agent", self.p, "developer"))
        agent_hold.hold(self.p, LANE, **WHO)
        a = swarm_ops_chat.answer(self.factory, "resume the claude code session", self.p, "developer")
        self.assertEqual(a["propose"][0]["args"]["op"], "resume_session")

    def test_FR_SWM2_AC_10_a_session_that_cannot_be_paused_is_offered_the_interim_nudge(self):
        self.session(self.main)              # not connected: no hook in its folder
        a = swarm_ops_chat.answer(self.factory, "pause the claude code session", self.p, "developer")
        self.assertIn("cannot be paused", a["answer"])
        self.assertEqual(a["propose"][0]["args"]["op"], "nudge_agent")


class HoldRoutes(ServedCase):
    def test_FR_SWM2_AC_10_the_routes_pause_and_resume_signed(self):
        self.session(self.main)
        ide_connect.connect(self.p, tool="claude", run=fake_run, which=lambda n: "claude", **WHO)
        status, out = self.call("POST", f"/api/projects/{self.p.pid}/swarm/pause", {"lane": LANE, **WHO})
        self.assertEqual(status, 200, out)
        self.assertTrue(agent_hold.held(self.p.path("."), SID))
        status, out = self.call("POST", f"/api/projects/{self.p.pid}/swarm/unpause", {"lane": LANE, **WHO})
        self.assertEqual((status, out["released"]), (200, True), out)
        status, out = self.call("POST", f"/api/projects/{self.p.pid}/swarm/pause",
                                {"lane": "cursor:c0ffee00", **WHO})
        self.assertEqual(status, 403, out)
        status, out = self.call("POST", f"/api/projects/{self.p.pid}/swarm/pause", {"lane": "bad lane", **WHO})
        self.assertEqual(status, 400, out)
        status, out = self.call("POST", f"/api/projects/{self.p.pid}/swarm/resume",
                                {"lane": "claude-code:deadbeef", "text": "go on", **WHO})
        self.assertEqual(status, 404, out)
        status, out = self.call("GET", f"/api/projects/{self.p.pid}/cards/C-99999/held")
        self.assertEqual(status, 404, out)
