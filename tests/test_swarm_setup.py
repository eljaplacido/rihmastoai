"""Set it up (M-139, FR-SWM2-AC-2): an agent that cannot hear a nudge gets the steps from where it stands, each with
the action that does it: Connect it (the swarm's own fix), set up a tool's server or copy its configuration, register
the machine its folder is on and the command to run there; an agent that hears you live needs nothing. Ask Rihma
answers the same steps and proposes the writes, never doing them itself. Invented folders, sessions and machines.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import SID, WHO, ConnectCase, ServedCase, codex_rollout  # noqa: E402

from kernel import agent_hook, ide_connect, swarm_ops_chat, swarm_setup  # noqa: E402

CXID = "0c0c0c0c-0000-4000-8000-000000000002"


def fake_run(*a, **k):
    return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()


class SetItUp(ConnectCase):
    def test_FR_SWM2_AC_2_a_claude_session_that_cannot_hear_gets_connect_with_the_swarms_fix(self):
        self.session(self.main)
        got = swarm_setup.offer(self.p, "claude-code", SID[:8])
        self.assertEqual(got["level"], "copy_only")
        self.assertTrue(got["needed"])
        connect = next(a for a in got["actions"] if a["kind"] == "connect")
        self.assertEqual((connect["tool"], connect["control"]), ("claude", "fixes_apply"))
        self.assertTrue(connect["fix"].startswith("swarm."), connect)
        self.assertIn("To make it hear you: Connect Claude Code", got["said"])

    def test_FR_SWM2_AC_2_claude_with_only_rihmastos_server_hears_on_read_and_is_offered_connect(self):
        self.session(self.main)
        (self.agent_home / ".claude.json").write_text(json.dumps({"projects": {str(self.main): {
            "mcpServers": {"rihma": {"command": "python"}}}}}), encoding="utf-8")
        got = swarm_setup.offer(self.p, "claude-code", SID[:8])
        self.assertEqual(got["level"], "on_read")
        self.assertEqual([a["kind"] for a in got["actions"]], ["connect"])

    def test_FR_SWM2_AC_2_a_live_session_needs_nothing(self):
        self.session(self.main)
        ide_connect.connect(self.p, tool="claude", run=fake_run, which=lambda n: "claude", **WHO)
        agent_hook.beat(self.p.path("."), "claude-code", SID, "UserPromptSubmit", {"cwd": str(self.main)})  # heard
        got = swarm_setup.offer(self.p, "claude-code", SID[:8])
        self.assertEqual((got["level"], got["needed"], got["steps"]), ("live", False, []))
        self.assertIn("Nothing to set up", got["said"])

    def test_FR_SWM2_AC_2_a_codex_session_gets_set_it_up_and_the_toml_to_copy(self):
        codex_rollout(self.agent_home, self.main, CXID, self.now - dt.timedelta(minutes=2))
        got = swarm_setup.offer(self.p, "codex", CXID[:8])
        kinds = [a["kind"] for a in got["actions"]]
        self.assertEqual(kinds, ["connect", "copy_config", "copy_message"])
        copy = got["actions"][1]
        self.assertEqual(copy["file"], "~/.codex/config.toml")
        self.assertIn("[mcp_servers.rihma]", copy["text"])
        self.assertIn("platform-wide", got["steps"][0]["said"])

    def test_FR_SWM2_AC_2_a_folder_on_another_machine_gets_register_it_and_the_command_to_run_there(self):
        away = self.new(title="Away")
        away.update_meta(source_kind="adopted", upstream="ssh://buildbox/srv/away")
        away.write("adopted.json", {"source": "ssh://buildbox/srv/away", "source_kind": "url"})
        got = swarm_setup.offer(away, "claude-code")
        self.assertEqual(got["level"], "unreachable")
        kinds = [a["kind"] for a in got["actions"]]
        self.assertIn("copy_command", kinds)
        cmd = next(a for a in got["actions"] if a["kind"] == "copy_command")["text"]
        self.assertIn(f"rihmasto ide {away.pid} --connect claude", cmd)
        self.assertEqual(kinds, ["register_machine", "copy_command"])
        self.assertIn("Register buildbox", got["steps"][0]["said"])

    def test_FR_SWM2_AC_2_ask_rihma_gives_the_steps_and_proposes_connect_never_writing(self):
        self.session(self.main)
        before = len(self.p.ledger().records())
        a = swarm_ops_chat.answer(self.factory, "how do I make claude code hear me", self.p, "developer")
        self.assertIn("1. Connect Claude Code", a["answer"])
        self.assertEqual(a["propose"][0]["args"]["op"], "apply_fixes")
        self.assertEqual(a["navigate"]["control"], "swarm_setup")
        self.assertEqual(len(self.p.ledger().records()), before)          # a proposal, nothing written


class SetupRoute(ServedCase):
    def test_FR_SWM2_AC_2_the_setup_read_answers_the_steps(self):
        self.session(self.main)
        status, out = self.call("GET", f"/api/projects/{self.p.pid}/swarm/setup?to=claude-code&session={SID[:8]}")
        self.assertEqual(status, 200, out)
        self.assertTrue(out["needed"])
        self.assertEqual(out["actions"][0]["kind"], "connect")


if __name__ == "__main__":
    import unittest

    unittest.main()
