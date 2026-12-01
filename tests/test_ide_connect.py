"""Connect a coding agent to Rihmasto for the person who asks (FR-IDE2): kernel/ide_connect.py and Ask Rihma."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import ide_chat, ide_connect  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402


class FakeClaude:
    """`claude mcp get/add`, recorded: the server is not there until it is added."""

    def __init__(self) -> None:
        self.calls: list[tuple[list[str], str]] = []
        self.added = False

    def __call__(self, argv, cwd=None, **_):
        self.calls.append((list(argv), str(cwd)))
        if argv[1:3] == ["mcp", "get"]:
            return subprocess.CompletedProcess(argv, 0 if self.added else 1, "", "")
        self.added = True
        return subprocess.CompletedProcess(argv, 0, "Added", "")


class ConnectTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.folder = Path(tempfile.mkdtemp(dir=self.tmp))
        settings = self.folder / ".claude" / "settings.local.json"
        settings.parent.mkdir()
        settings.write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command",
                                                                                 "command": "node mine.mjs"}]}]},
                                        "permissions": {"allow": ["Bash(ls)"]}}), encoding="utf-8")
        self.project = self.new(title="A game")

    def test_FR_IDE2_AC_1_claude_code_gets_the_server_at_local_scope_and_the_hook_keeping_what_was_there(self):
        fake = FakeClaude()
        out = ide_connect.connect(self.project, tool="claude", person="Aino", persona="developer",
                                  folder=str(self.folder), run=fake, which=lambda name: "claude")
        self.assertEqual((out["mcp"], out["hook"]), ("connected", "added"))
        add = fake.calls[-1][0]
        self.assertEqual(add[:6], ["claude", "mcp", "add", "rihma", "--scope", "local"])   # never the repo's .mcp.json
        self.assertIn("--person", add)
        self.assertEqual(fake.calls[-1][1], str(self.folder))
        self.assertFalse((self.folder / ".mcp.json").exists())
        kept = json.loads((self.folder / ".claude" / "settings.local.json").read_text(encoding="utf-8"))
        commands = [h["command"] for e in kept["hooks"]["SessionStart"] for h in e["hooks"]]
        self.assertEqual(commands[0], "node mine.mjs")                                    # the person's own hook stays
        self.assertIn(f"ide {self.project.pid} --section", commands[1])
        self.assertEqual(kept["permissions"], {"allow": ["Bash(ls)"]})
        again = ide_connect.connect(self.project, tool="claude", person="Aino", persona="developer",
                                    folder=str(self.folder), run=fake, which=lambda name: "claude")
        self.assertEqual((again["mcp"], again["hook"]), ("already connected", "already there"))
        logged = [r for r in self.project.ledger().records() if r.get("event", {}).get("kind") == "ide_connected"]
        self.assertEqual([r["event"]["payload"]["person"] for r in logged], ["Aino", "Aino"])

    def test_FR_IDE2_AC_2_cursor_a_missing_tool_a_missing_folder_and_a_non_person(self):
        home = Path(tempfile.mkdtemp(dir=self.tmp))
        out = ide_connect.connect(self.project, tool="cursor", person="Aino", persona="developer",
                                  folder=str(self.folder), user_home=home)
        self.assertEqual(out["mcp"], "connected")
        self.assertIn("rihma", json.loads((home / ".cursor" / "mcp.json").read_text(encoding="utf-8"))["mcpServers"])
        none = ide_connect.connect(self.project, tool="claude", person="Aino", persona="developer",
                                   folder=str(self.folder), which=lambda name: None)
        self.assertIn("not installed", none["mcp"])
        with self.assertRaises(ValueError):
            ide_connect.connect(self.project, tool="claude", person="Aino", persona="developer",
                                folder=str(self.tmp / "nowhere"))
        with self.assertRaises(DecisionRefused):
            ide_connect.connect(self.project, tool="claude", person="factory", persona="developer",
                                folder=str(self.folder))

    def test_FR_IDE2_AC_3_ask_rihma_proposes_it_and_a_question_about_mcp_is_not_a_request(self):
        self.project.update_meta(upstream=str(self.folder))
        got = ide_chat.answer(self.factory, "set up the MCP so my Claude Code sees Rihmasto", self.project, "developer")
        self.assertIsNotNone(got)
        self.assertEqual([p["args"]["op"] for p in got["propose"]], ["ide_connect"])
        self.assertEqual(got["propose"][0]["args"]["tool"], "claude")
        cursor = ide_chat.answer(self.factory, "connect cursor to rihmasto mcp", self.project, "developer")
        self.assertEqual(cursor["propose"][0]["args"]["tool"], "cursor")
        self.assertIsNone(ide_chat.answer(self.factory, "what is MCP and why connect claude?", self.project,
                                          "developer"))
        self.assertIsNone(ide_chat.answer(self.factory, "hand off T-002 to Claude Code", self.project, "developer"))


if __name__ == "__main__":
    unittest.main()
