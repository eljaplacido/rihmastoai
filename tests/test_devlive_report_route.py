"""FR-DEV4-AC-9 (CO-14): rihma_dev_report's write route, ``POST /api/projects/<pid>/devlive/report``.

An agent's own step goes into this computer's development buffer scoped to the project, signed by the person and a
persona held there, never in a ledger; a secret in the summary is redacted; an unknown event is a 400; a harness this
computer reads itself is kept as steps only (never a second lane); a write of a module that is off is refused; the
MCP tool and the route give the same answer. Every project, person and step is made up.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import devlive, devlive_report, devlive_store, modules  # noqa: E402
from mcp.server import RihmaMCP  # noqa: E402

REPORT = {"event": "test.ran", "summary": "ran the suite with " + "sk-" + "abcdefghijklmnop1234", "files": ["app/cart.py"],
          "test_command": "pytest -q", "test_outcome": "failed", "session": "oc-7", "harness": "opencode"}


class ReportRouteTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        devlive.clear_cache()
        self.p = self.new(title="Shop")

    def ledgers(self) -> int:
        return sum(len(p.ledger().records()) for p in self.factory.projects())

    def kept(self) -> list[dict]:
        return devlive_store.read(self.factory, devlive.this_name(self.factory))

    def post(self, body: dict, pid: str | None = None):
        status, out, _ = self.call("POST", f"/api/projects/{pid or self.p.pid}/devlive/report", body)
        return status, out

    def test_FR_DEV4_AC_9_a_reported_step_goes_into_the_buffer_scoped_and_redacted_never_a_ledger(self):
        before = self.ledgers()
        status, out = self.post(REPORT | {"person": "Aino Example", "persona": "developer"})
        self.assertEqual(status, 200, out)
        self.assertEqual((out["stored"], out["event"], out["steps_only"]), (1, "test.ran", False))
        kept = self.kept()
        self.assertEqual([(r["harness"], r["source"], r["person"], r["scope"], r["reporter"]) for r in kept],
                         [("opencode", "mcp", "Aino Example", [self.p.pid], "step")])
        self.assertEqual(kept[0]["test"]["outcome"], "failed")
        self.assertNotIn("sk-abcdef", json.dumps(kept))                        # the secret is redacted
        self.assertEqual(self.ledgers(), before)                                # nothing in any ledger
        # The same step again, stamped in the same second as the first: its id holds the second it was reported
        # at, and a loaded machine can cross a second between two posts.
        with mock.patch.object(devlive_report.devlive_contract, "stamp", return_value=kept[0]["at"]):
            status, out = self.post(REPORT | {"person": "Aino Example", "persona": "developer"})
        self.assertEqual((status, out["stored"], out["duplicate"]), (200, 0, True), out)   # the same step: once

    def test_FR_DEV4_AC_9_an_unknown_event_is_400_and_a_non_person_is_403_and_nothing_is_kept(self):
        status, out = self.post(REPORT | {"event": "file.deleted", "person": "Aino Example", "persona": "developer"})
        self.assertEqual(status, 400, out)
        self.assertIn("is not one of", out["error"])
        status, out = self.post(REPORT | {"person": "factory", "persona": "developer"})
        self.assertEqual(status, 403, out)
        status, out = self.post(REPORT | {"summary": "x" * 401, "person": "Aino Example", "persona": "developer"})
        self.assertEqual(status, 400, out)
        self.assertEqual(self.kept(), [])

    def test_FR_DEV4_AC_9_a_harness_read_here_is_kept_as_steps_only_never_a_second_lane(self):
        status, out = self.post({"event": "tool.failed", "summary": "edit failed", "files": ["app/cart.py"],
                                 "session": "cc-1", "harness": "claude-code", "person": "Aino Example",
                                 "persona": "developer"})
        self.assertEqual(status, 200, out)
        self.assertTrue(out["steps_only"])
        self.assertIn("steps only", out["said"])
        self.assertEqual([r.get("steps_only") for r in self.kept()], [True])
        here = devlive.this_name(self.factory)
        lanes = devlive.attributed(self.factory, here, here=True, now=__import__("time").time())
        self.assertEqual(lanes, [])                                             # the local reader's lane only

    def test_FR_DEV4_AC_9_a_write_of_a_module_that_is_off_is_refused_by_the_route_and_the_tool(self):
        owned = dict(modules.MODULES["agentobs"])
        owned["routes"] = [*owned["routes"], "post_devlive_report"]
        with mock.patch.dict(modules.MODULES, {"agentobs": owned}):
            status, out = self.post(REPORT | {"person": "Aino Example", "persona": "developer"})
            self.assertEqual(status, 403, out)
            self.assertIn("not enabled", out["error"])
            server = RihmaMCP(self.factory, person="Aino", persona="developer", lanes_root=self.tmp / "no-lanes")
            got = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                "name": "rihma_dev_report", "arguments": {"pid": self.p.pid, "event": "test.ran"}}})["result"]
            self.assertTrue(got["isError"], got)
            self.assertIn("not enabled", got["content"][0]["text"])
        self.assertEqual(self.kept(), [])

    def test_FR_DEV4_AC_9_the_mcp_tool_and_the_route_give_the_same_answer(self):
        server = RihmaMCP(self.factory, person="Aino Example", persona="developer", lanes_root=self.tmp / "no-lanes")
        tool = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "rihma_dev_report", "arguments": {"pid": self.p.pid, "event": "prompt.submitted",
                                                      "summary": "add the cart", "session": "oc-9",
                                                      "harness": "opencode"}}})["result"]
        self.assertFalse(tool["isError"], tool)
        status, route = self.post({"event": "prompt.submitted", "summary": "add the cart page", "session": "oc-9",
                                   "harness": "opencode", "person": "Aino Example", "persona": "developer"})
        self.assertEqual(status, 200, route)
        keys = ("stored", "machine", "event", "session", "harness", "steps_only")
        self.assertEqual({k: tool["structuredContent"][k] for k in keys}, {k: route[k] for k in keys})
        from mcp.server import WRITE_ROUTES

        self.assertEqual(WRITE_ROUTES["rihma_dev_report"], "post_devlive_report")
        self.assertEqual(len(self.kept()), 2)

    def test_FR_DEV4_AC_9_the_kernel_function_builds_dev_event_1_with_a_step_reporter(self):
        ev = devlive_report.wire("shop", {"event": "test.ran", "files": "a.py, b.py", "test_outcome": "bogus"},
                                 "2026-12-02T10:00:00Z")
        self.assertEqual((ev["v"], ev["agent"]["reporter"], ev["what"]["files"], ev["what"]["test"]["outcome"]),
                         (1, "step", ["a.py", "b.py"], "unknown"))
