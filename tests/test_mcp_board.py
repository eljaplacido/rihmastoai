"""FR-XBD1-AC-5: a board only a coding agent reaches is kept in step over Rihma's MCP server (mcp/board_tools.py).

The agent reads where the board stands (rihma_board_read), what a person pushed for it to carry (rihma_board_outbox),
and reports the board back with what it applied (rihma_board_report, signed as the agent for the operator). Every
name, address and item is invented here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import board_fakes as bf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import board_link, board_sync  # noqa: E402
from mcp.server import RihmaMCP  # noqa: E402

DEV = {"person": "Dana Example", "persona": "developer"}
ADDRESS = "https://boards.example.com/studio/board-1"


class McpBoardTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Lantern Keeper")
        bf.scan_doc(self.p, [bf.card("own-1", "GAME-1", "Hero walk cycle", "in_progress")])
        board_link.set_link(self.p, {"kind": "agent", "address": ADDRESS}, **DEV)
        self.server = RihmaMCP(self.factory, person="Dana Example", persona="developer",
                               lanes_root=self.tmp / "no-lanes")

    def tool(self, name: str, **arguments):
        got = self.server.tools_call({"name": name, "arguments": arguments})
        return got

    def test_FR_XBD1_AC_5_the_tools_are_listed_reads_and_one_write(self):
        listed = {t["name"]: t for t in self.server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
                  ["result"]["tools"]}
        for name in ("rihma_board_read", "rihma_board_outbox", "rihma_board_report"):
            self.assertIn(name, listed)

    def test_FR_XBD1_AC_5_an_agent_reads_carries_and_reports_the_board(self):
        got = self.tool("rihma_board_read", pid=self.p.pid)
        self.assertFalse(got["isError"], got)
        self.assertEqual((got["structuredContent"]["link"]["kind"], got["structuredContent"]["in_step"]),
                         ("agent", None))
        items = json.dumps([{"id": "101", "code": "GAME-1", "title": "Hero walk cycle", "status": "todo"}])
        got = self.tool("rihma_board_report", pid=self.p.pid, items=items, agent="claude-code")
        self.assertFalse(got["isError"], got)
        self.assertEqual((got["structuredContent"]["items"], got["structuredContent"]["in_step"]), (1, False))
        self.assertEqual(got["structuredContent"]["signed"]["person"], "Dana Example")
        ids = [d["id"] for d in board_sync.plan(self.p)["deltas"] if d["ticked"]]
        board_sync.apply(self.p, ids, **DEV)
        box = self.tool("rihma_board_outbox", pid=self.p.pid)["structuredContent"]
        self.assertEqual([c["to_word"] for c in box["queued"]], ["in progress"])
        self.assertIn("rihma_board_report", box["how"])
        items = json.dumps([{"id": "101", "code": "GAME-1", "title": "Hero walk cycle", "status": "in progress"}])
        got = self.tool("rihma_board_report", pid=self.p.pid, items=items, applied=box["queued"][0]["delta"],
                        agent="claude-code")["structuredContent"]
        self.assertEqual((got["waiting"], got["in_step"]), (0, True))
        rec = self.p.ledger().of_kind("board_sync_reported")[-1]["event"]["payload"]
        self.assertEqual((rec["agent"], rec["person"]), ("claude-code", "Dana Example"))

    def test_FR_XBD1_AC_5_a_report_that_is_not_a_list_is_refused_and_keeps_nothing(self):
        got = self.tool("rihma_board_report", pid=self.p.pid, items="not json", agent="claude-code")
        self.assertTrue(got["isError"], got)
        self.assertEqual(self.p.ledger().of_kind("board_sync_reported"), [])


if __name__ == "__main__":
    import unittest

    unittest.main()
