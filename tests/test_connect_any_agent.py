"""Nudge any agent (M-263, FB-0012, FR-SWM2-AC-14): Codex, OpenCode and the Antigravity CLI get Rihmasto's MCP server
in their own user-level file (platform-wide, never the repository), so a session that could only be copied to hears a
nudge when it reads the agent channel. Set it up is offered on the lane, as a swarm fix and by Ask Rihma, signed; a
tool not on this computer is not applicable, never failed. A stand-in home and invented sessions only.
"""

from __future__ import annotations

import datetime as dt
import json
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import WHO, ConnectCase, codex_rollout  # noqa: E402

from kernel import (  # noqa: E402
    ide_connect,
    ide_connect_tools,
    scorecard_swarm_more,
    swarm_ops_chat,
    swarm_reach,
)

SERVER = {"command": "python", "args": ["mcp/server.py", "--home", "/rihmasto/home"]}
CXID = "0c0c0c0c-0000-4000-8000-000000000001"


class ToolFiles(ConnectCase):
    def test_FR_SWM2_AC_14_codex_gets_its_toml_table_appended_keeping_the_rest(self):
        f = ide_connect_tools.config_file("codex", self.agent_home)
        f.parent.mkdir(parents=True)
        f.write_text('model = "some-model"\n\n[mcp_servers.other]\ncommand = "other"\n', encoding="utf-8")
        self.assertFalse(ide_connect_tools.has_rihma("codex", self.agent_home))
        self.assertEqual(ide_connect_tools.add_rihma("codex", SERVER, self.agent_home), "connected")
        doc = tomllib.loads(f.read_text(encoding="utf-8"))
        self.assertEqual(doc["model"], "some-model")
        self.assertEqual(set(doc["mcp_servers"]), {"other", "rihma"})
        self.assertEqual(doc["mcp_servers"]["rihma"]["args"], SERVER["args"])
        self.assertEqual(ide_connect_tools.add_rihma("codex", SERVER, self.agent_home), "already connected")

    def test_FR_SWM2_AC_14_opencode_and_antigravity_get_their_json_keys(self):
        self.assertEqual(ide_connect_tools.add_rihma("opencode", SERVER, self.agent_home), "connected")
        oc = json.loads(ide_connect_tools.config_file("opencode", self.agent_home).read_text(encoding="utf-8"))
        self.assertEqual(oc["mcp"]["rihma"], {"type": "local", "command": ["python", *SERVER["args"]], "enabled": True})
        agy = ide_connect_tools.config_file("agy", self.agent_home)
        agy.parent.mkdir(parents=True)
        agy.write_text('{"mcpServers": {"mine": {"command": "x"}}}', encoding="utf-8")
        self.assertEqual(ide_connect_tools.add_rihma("agy", SERVER, self.agent_home), "connected")
        self.assertEqual(set(json.loads(agy.read_text(encoding="utf-8"))["mcpServers"]), {"mine", "rihma"})

    def test_FR_SWM2_AC_14_a_file_it_cannot_read_is_left_as_it_is(self):
        f = ide_connect_tools.config_file("opencode", self.agent_home)
        f.parent.mkdir(parents=True)
        f.write_text("{not json", encoding="utf-8")
        self.assertIn("could not be read", ide_connect_tools.add_rihma("opencode", SERVER, self.agent_home))
        self.assertEqual(f.read_text(encoding="utf-8"), "{not json")
        self.assertIn("not connected", ide_connect_tools.add_rihma("vim", SERVER, self.agent_home))

    def test_FR_SWM2_AC_14_antigravity_connects_both_app_and_cli_configs_including_empty_file(self):
        app_cfg = ide_connect_tools.config_file("agy", self.agent_home)
        app_cfg.parent.mkdir(parents=True)
        app_cfg.write_text('{"mcpServers": {"rihma": {"command": "old"}}}', encoding="utf-8")
        cli_dir = self.agent_home / ".gemini" / "antigravity-cli"
        cli_dir.mkdir(parents=True)
        cli_cfg = self.agent_home / ".gemini" / "config" / "mcp_config.json"
        cli_cfg.parent.mkdir(parents=True)
        cli_cfg.write_text("", encoding="utf-8")                      # 0-byte CLI config file
        self.assertFalse(ide_connect_tools.has_rihma("agy", self.agent_home))
        self.assertEqual(ide_connect_tools.add_rihma("agy", SERVER, self.agent_home), "connected")
        self.assertIn("rihma", json.loads(app_cfg.read_text(encoding="utf-8"))["mcpServers"])
        self.assertIn("rihma", json.loads(cli_cfg.read_text(encoding="utf-8"))["mcpServers"])
        self.assertTrue(ide_connect_tools.has_rihma("agy", self.agent_home))
        self.assertEqual(ide_connect_tools.add_rihma("agy", SERVER, self.agent_home), "already connected")


class ConnectAnyAgent(ConnectCase):
    def codex_row(self) -> dict:
        codex_rollout(self.agent_home, self.main, CXID, self.now - dt.timedelta(minutes=3))
        return next(s for s in self.fresh()["sessions"] if s["harness"] == "codex")

    def test_FR_SWM2_AC_14_connect_codex_is_signed_ledgered_and_platform_wide(self):
        out = ide_connect.connect(self.p, tool="codex", user_home=self.agent_home, **WHO)
        self.assertEqual((out["mcp"], out["scope"], out["file"]), ("connected", "platform", "~/.codex/config.toml"))
        self.assertIn("Restart Codex", out["next"])
        rec = self.p.ledger().of_kind("ide_connected")[-1]["event"]["payload"]
        self.assertEqual((rec["tool"], rec["person"], rec["persona"]), ("codex", "Dana Example", "developer"))

    def test_FR_SWM2_AC_14_a_codex_lane_says_set_it_up_then_hears_when_it_reads(self):
        row = self.codex_row()
        reach = swarm_reach.of_session(self.p, row, home=self.agent_home)
        self.assertEqual(reach["level"], "copy_only")
        self.assertEqual((reach["fix"]["label"], reach["fix"]["scope"]), ("Set up Codex", "platform"))
        ide_connect.connect(self.p, tool="codex", user_home=self.agent_home, **WHO)
        self.assertEqual(swarm_reach.of_session(self.p, row, home=self.agent_home)["level"], "on_read")

    def test_FR_SWM2_AC_14_the_swarm_offers_set_it_up_as_a_fix_and_a_tool_not_here_is_not_applicable(self):
        self.codex_row()
        cols = [c.key for c in scorecard_swarm_more.columns(self.p)]
        self.assertIn("codex", cols)
        self.assertNotIn("opencode", cols)                      # not installed here, never seen: no column
        cells = scorecard_swarm_more.cells(self.p)
        self.assertEqual((cells["codex"].state, cells["codex"].fix), ("look", "swarm.connect-codex"))
        fx = scorecard_swarm_more.provide(self.factory, self.p)
        self.assertEqual([(f.id, f.op, f.args[self.p.pid]["tool"]) for f in fx],
                         [("swarm.connect-codex", "ide_connect", "codex")])
        ide_connect.connect(self.p, tool="codex", user_home=self.agent_home, **WHO)
        self.fresh()
        self.assertEqual(scorecard_swarm_more.cells(self.p)["codex"].state, "ok")
        self.assertEqual(scorecard_swarm_more.provide(self.factory, self.p), [])

    def test_FR_SWM2_AC_14_ask_rihma_proposes_setting_up_the_tool_named(self):
        for words, tool in (("connect codex", "codex"), ("connect opencode", "opencode"),
                            ("connect antigravity", "agy")):
            a = swarm_ops_chat.answer(self.factory, words, self.p, "developer")
            self.assertEqual(a["propose"][0]["args"]["op"], "ide_connect", words)
            self.assertEqual(a["propose"][0]["args"]["tool"], tool, words)
            self.assertIn("platform-wide", a["answer"])


if __name__ == "__main__":
    import unittest

    unittest.main()
