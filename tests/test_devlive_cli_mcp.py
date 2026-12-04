"""FR-DEV3-AC-9: the command line and Rihma's MCP server give the same answers as the cockpit, refusals are one line
and exit 2, rihma_dev_report puts an agent's own step into this computer's development buffer (never a ledger), and
every new control is in the cockpit's map with its way through Ask Rihma or a read."""

from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from devlive_fakes import machine  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import devlive, devlive_cli, devlive_store, parity_areas  # noqa: E402
from kernel.cli import main  # noqa: E402
from mcp.server import TOOLS, RihmaMCP  # noqa: E402

CONTROLS = ("devlive_window", "devlive_pull", "devlive_reading", "devlive_import", "devlive_forget", "devlive_folder",
            "devlive_token_new", "devlive_token_revoke", "devlive_token_copy", "devlive_intake_help",
            "devlive_probe_download")
REPO = Path(__file__).resolve().parents[1]


def call(server, name, **arguments):
    return server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": name, "arguments": arguments}})


class CliTest(FactoryTestCase):
    def run_cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--home", str(self.factory.home), *argv])
        return code, out.getvalue(), err.getvalue()

    def test_FR_DEV3_AC_9_the_command_line_answers_and_refuses_in_one_line(self):
        self.new(title="Shop")
        machine(self.factory)
        code, out, _ = self.run_cli("devlive", "machines")
        self.assertEqual(code, 0)
        self.assertIn("build-server", out)
        code, out, _ = self.run_cli("devlive", "now")
        self.assertEqual(code, 0)
        self.assertIn("said", out)
        code, _, err = self.run_cli("devlive", "pull", "build-server")          # reading is off: refused
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertTrue(err.startswith("rihmasto devlive pull: "), err)
        code, _, err = self.run_cli("devlive", "reading", "build-server", "--on", "--person", "Aino",
                                    "--persona", "business_owner")
        self.assertEqual(code, 2)
        self.assertEqual(len(err.strip().splitlines()), 1)
        code, out, _ = self.run_cli("devlive", "reading", "build-server", "--on", "--person", "Aino", "--persona", "it")
        self.assertEqual(code, 0, out)
        code, out, _ = self.run_cli("devlive", "token-new", "build-server", "--days", "7", "--person", "Aino",
                                    "--persona", "it")
        self.assertEqual(code, 0)
        self.assertIn("dr_", out)                                                # shown once, here
        code, out, _ = self.run_cli("devlive", "token-list")
        self.assertEqual(code, 0)
        self.assertNotIn("dr_", out)                                             # never again
        code, out, _ = self.run_cli("devlive", "probe", "--save", str(self.tmp / "devprobe.py"))
        self.assertEqual(code, 0)
        self.assertEqual((self.tmp / "devprobe.py").read_bytes(), (REPO / "kernel" / "devprobe.py").read_bytes())
        self.assertEqual(set(devlive_cli.COMMANDS) & set(parity_areas.CLI_ROUTES), set(parity_areas.CLI_ROUTES)
                         & {k for k in parity_areas.CLI_ROUTES if k.startswith("devlive")})


class McpTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        devlive.clear_cache()
        self.p = self.new(title="Shop")
        self.server = RihmaMCP(self.factory, person="Aino", persona="developer", lanes_root=self.tmp / "no-lanes")

    def result(self, name, **arguments):
        answer = call(self.server, name, **arguments)
        self.assertIn("result", answer, answer)
        return answer["result"]

    def test_FR_DEV3_AC_9_the_mcp_tools_read_and_report_into_the_buffer_never_a_ledger(self):
        for name in ("rihma_dev_now", "rihma_dev_machines", "rihma_dev_report"):
            self.assertIn(name, TOOLS)
        got = self.result("rihma_dev_now")
        self.assertFalse(got["isError"], got)
        self.assertIn("said", got["structuredContent"])
        got = self.result("rihma_dev_now", pid=self.p.pid)
        self.assertFalse(got["isError"], got)
        self.assertIn("rows", got["structuredContent"])
        got = self.result("rihma_dev_machines")
        self.assertFalse(got["isError"], got)
        before = sum(len(p.ledger().records()) for p in self.factory.projects())
        got = self.result("rihma_dev_report", pid=self.p.pid, event="test.ran",
                          summary="ran " + "sk-" + "abcdefghijklmnop1234",
                          test_command="pytest -q", test_outcome="passed", session="oc-1", harness="opencode")
        self.assertFalse(got["isError"], got)
        self.assertEqual(got["structuredContent"]["stored"], 1)
        here = devlive.this_name(self.factory)
        kept = devlive_store.read(self.factory, here)
        self.assertEqual([(r["harness"], r["source"], r["person"], r["scope"]) for r in kept],
                         [("opencode", "mcp", "Aino", [self.p.pid])])
        self.assertNotIn("sk-abcdef", json.dumps(kept))                         # redacted
        self.assertEqual(sum(len(p.ledger().records()) for p in self.factory.projects()), before)   # no record
        got = self.result("rihma_dev_report", pid=self.p.pid, event="tool.completed", harness="claude-code",
                          session="cc-1")
        self.assertFalse(got["isError"], got)                                    # read from its transcripts here:
        self.assertTrue(got["structuredContent"]["steps_only"])                  # its steps only, never a lane (OBS2)
        got = self.result("rihma_dev_report", pid=self.p.pid, event="file.deleted")
        self.assertTrue(got["isError"])

    def test_FR_DEV3_AC_9_rihma_dev_report_needs_the_operators_persona_granted_on_the_project(self):
        from test_access import access_doc   # an enforced access file: Mallory a stakeholder elsewhere only

        from kernel import access as kaccess
        from kernel.store import write_json

        path = kaccess.access_path(self.factory)
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, access_doc())
        kaccess.load(self.factory, record=True)
        with mock.patch("kernel.access.os_user", return_value="mallory"):
            outsider = RihmaMCP(self.factory, person="Mallory Example", persona="stakeholder",
                                lanes_root=self.tmp / "no-lanes")
        got = call(outsider, "rihma_dev_report", pid=self.p.pid, event="prompt.submitted", summary="add the cart",
                   session="oc-9", harness="opencode")["result"]
        self.assertTrue(got["isError"], got)
        self.assertIn("is not granted the stakeholder persona", got["content"][0]["text"])
        self.assertEqual(devlive_store.read(self.factory, devlive.this_name(self.factory)), [])   # nothing kept
        with mock.patch("kernel.access.os_user", return_value="aino"):
            owner = RihmaMCP(self.factory, person="Aino Example", persona="developer", lanes_root=self.tmp / "no-lanes")
        got = call(owner, "rihma_dev_report", pid=self.p.pid, event="prompt.submitted", summary="add the cart",
                   session="oc-9", harness="opencode")["result"]
        self.assertFalse(got["isError"], got)                                    # granted: kept
        self.assertEqual(got["structuredContent"]["stored"], 1)

    def test_FR_DEV3_AC_9_every_new_control_is_in_the_map_with_its_chat_or_read(self):
        ui = json.loads((REPO / "cockpit" / "ui_map.json").read_text(encoding="utf-8"))
        ids = {c["id"] for c in ui["controls"]}
        views = {v["id"] for v in ui["views"]}
        self.assertTrue({"devlive", "devlive_all"} <= views)
        for c in CONTROLS:
            self.assertIn(c, ids, c)
            self.assertTrue(c in parity_areas.READS or c in parity_areas.CHAT, c)
        js = (REPO / "cockpit" / "static" / "devlive.js").read_text(encoding="utf-8")
        js += (REPO / "cockpit" / "static" / "devlive_setup.js").read_text(encoding="utf-8")
        for c in CONTROLS:
            self.assertIn(f'"data-control": "{c}"', js, c)                    # on the page itself
