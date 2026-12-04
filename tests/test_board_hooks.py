"""FR-OBD1-AC-8: a starting coding-agent session reads the Board's open cards; a session that ends rescans the project.

The hooks run as Claude Code runs them (kernel/agent_hook_fast.py, stdin JSON); the detached rescan is replaced by a
fake that records its command line, and the child's rescan is run in this process against a stand-in project
(tests/status_fakes.py, RIHMA_SESSIONS_HOME). Nothing reads the person's own home.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import status_fakes as sf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import agent_hook_fast, board_hooks, board_hooks_chat, board_more_cards, project_origin, project_scan  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.store import FixedClock  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}
SID = "5e5e5e5e-1111-4222-8333-444455556666"


class HookCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.factory.clock = FixedClock(dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        project_origin.clear_cache()
        board_more_cards.clear_cache()
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        self.p, self.main, self.run, self.home = sf.project(self.factory, root)
        self.enterContext(mock.patch.dict(os.environ, {project_scan.SESSIONS_HOME: str(self.home)}))
        self.spawned: list[list[str]] = []
        self.enterContext(mock.patch.dict(board_hooks.SPAWN, {"run": self.spawned.append}))

    def hook(self, event: str, **payload) -> str:
        out = io.StringIO()
        body = {"session_id": SID, "cwd": str(self.main), **payload}
        with mock.patch("sys.stdout", out):
            code = agent_hook_fast.main(["--home", str(self.factory.home), "--pid", self.p.pid, "--harness",
                                         "claude-code", "--event", event], stdin=io.StringIO(json.dumps(body)))
        self.assertEqual(code, 0)
        return out.getvalue()

    def connect(self, person="Dana Example", persona="developer"):
        self.p.log("ide_connected", {"tool": "claude", "folder": str(self.main), "live": True, "person": person,
                                     "persona": persona})

    def age_scan(self, seconds: int):
        doc = project_scan.latest(self.p)
        doc["at"] = (dt.datetime.now(dt.UTC) - dt.timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")
        from kernel.store import write_json

        write_json(self.p.path("scans", f"{doc['id']}.json"), doc)


class StartTest(HookCase):
    def test_FR_OBD1_AC_8_a_starting_session_reads_the_open_cards_and_the_scan_behind_them(self):
        project_scan.scan(self.p, home=self.home, **DANA)
        out = json.loads(self.hook("SessionStart", source="startup"))
        text = out["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "SessionStart")
        scan = project_scan.latest(self.p)["id"]
        self.assertIn(f"Rihmasto board for Bookings (you work in its folder main). From {scan}", text)
        self.assertIn("In progress:", text)
        self.assertIn("Remember the device", text)
        self.assertIn("TodoWrite", text)
        self.assertLessEqual(len(text), board_hooks.MAX_TEXT)

    def test_FR_OBD1_AC_8_never_scanned_the_start_says_not_measured_with_the_next_step(self):
        text = json.loads(self.hook("SessionStart"))["hookSpecificOutput"]["additionalContext"]
        self.assertIn("was never scanned", text)
        self.assertIn("not measured", text)

    def test_FR_OBD1_AC_8_with_the_start_block_off_the_session_gets_nothing(self):
        project_scan.scan(self.p, home=self.home, **DANA)
        board_hooks.set_setting(self.p, {"inject_on_start": False}, **DANA)
        self.assertEqual(self.hook("SessionStart"), "")
        rec = self.p.ledger().records()[-1]["event"]
        self.assertEqual((rec["kind"], rec["payload"]["inject_on_start"]), ("board_hooks_set", False))
        self.assertEqual(board_hooks.setting(self.p)["inject_on_start_from"], "this project's own setting")

    def test_FR_OBD1_AC_8_a_board_that_cannot_be_read_never_stands_in_the_way(self):
        with mock.patch("kernel.board_hooks.start_text", side_effect=RuntimeError("broken")), \
                mock.patch("sys.stderr", io.StringIO()) as err:
            self.assertEqual(self.hook("SessionStart"), "")
        self.assertIn("broken", err.getvalue())


class EndTest(HookCase):
    def test_FR_OBD1_AC_8_a_session_that_ends_starts_a_signed_rescan_in_the_background(self):
        project_scan.scan(self.p, home=self.home, **DANA)
        self.age_scan(600)
        self.connect()
        self.assertEqual(self.hook("SessionEnd", reason="logout"), "")
        self.assertEqual(len(self.spawned), 1)
        argv = self.spawned[0]
        self.assertEqual(argv[argv.index("--pid") + 1], self.p.pid)
        self.assertIn("--rescan", argv)
        self.assertEqual(argv[argv.index("--session") + 1], SID)
        self.assertEqual(board_hooks.setting(self.p)["last"]["did"], "rescan started")
        before = project_scan.latest(self.p)["id"]
        self.assertEqual(board_hooks.main(argv[3:]), 0)                   # the child, as the detached process runs it
        after = project_scan.latest(self.p)
        self.assertNotEqual(after["id"], before)
        self.assertEqual(after["by"]["person"], "Dana Example")
        rec = self.p.ledger().records()[-1]["event"]
        self.assertEqual((rec["kind"], rec["payload"]["session"], rec["payload"]["scan"]),
                         ("board_rescanned_by_hook", SID, after["id"]))
        self.assertFalse(self.p.path(board_hooks.LOCK).exists())

    def test_FR_OBD1_AC_8_no_rescan_when_recent_running_off_or_unsigned_and_each_says_why(self):
        project_scan.scan(self.p, home=self.home, **DANA)
        self.connect()
        self.assertIn("under 120 s old", board_hooks.end(self.p, {"session_id": SID})["why"])     # debounced
        self.age_scan(600)
        self.p.path(board_hooks.LOCK).write_text("x", encoding="utf-8")
        self.assertEqual(board_hooks.end(self.p, {})["why"], "a scan is running")
        self.p.path(board_hooks.LOCK).unlink()
        board_hooks.set_setting(self.p, {"rescan_on_end": False}, **DANA)
        self.assertIn("is off", board_hooks.end(self.p, {})["why"])
        self.assertEqual(self.spawned, [])
        other = self.new(title="Unsigned")
        self.assertIn("no one connected", board_hooks.end(other, {})["why"])
        self.assertEqual(board_hooks.setting(other)["last"]["did"], "skipped")

    def test_FR_OBD1_AC_8_the_setting_is_refused_unsigned_or_unknown(self):
        with self.assertRaises(DecisionRefused):
            board_hooks.set_setting(self.p, {"rescan_on_end": False}, person="", persona="developer")
        with self.assertRaises(ValueError):
            board_hooks.set_setting(self.p, {"rescan_on_end": "no"}, **DANA)
        self.assertFalse(self.p.path(board_hooks.FILE).exists())


class ChatAndRouteTest(HookCase):
    def test_FR_OBD1_AC_8_ask_rihma_says_the_hooks_state_and_proposes_connect_or_the_change(self):
        out = board_hooks_chat.answer(self.factory, "does the agent see my open tasks?", self.p, "developer")
        self.assertIn("(platform default)", out["answer"])
        self.assertIn("no live hooks are installed", out["answer"])
        self.assertEqual(out["propose"][0]["args"]["op"], "ide_connect")
        self.connect()
        off = board_hooks_chat.answer(self.factory, "turn off the board's session hooks rescan at session end",
                                      self.p, "developer")
        args = off["propose"][0]["args"]
        self.assertEqual((args["op"], args["call"]["method"], args["call"]["body"]),
                         ("set_board_hooks", "PUT", {"rescan_on_end": False}))


class ChatRoutingTest(HookCase):
    """The session hooks' answer takes only questions about the Board in a session: connecting a hook stays FR-IDE2's,
    a question about why a hook does not run never proposes a change, and only an explicit on or off changes it."""

    def ask(self, question: str) -> dict:
        from kernel import assistant

        return assistant.ask(self.factory, question, persona="developer", project_id=self.p.pid, person="Dana")

    @staticmethod
    def ops(out: dict) -> list:
        return [(p["args"].get("op"), p["args"].get("tool")) for p in out.get("propose") or []
                if p.get("action") == "act"]

    def test_FR_OBD1_AC_8_installing_or_connecting_the_session_start_hook_stays_the_ide_connection(self):
        for question in ("install the session start hook for cursor", "connect the session start hook for Cursor"):
            out = self.ask(question)
            self.assertEqual(self.ops(out), [("ide_connect", "cursor")], question)
            self.assertIsNone(board_hooks_chat.answer(self.factory, question, self.p, "developer"), question)

    def test_FR_OBD1_AC_8_a_question_or_another_tool_is_never_a_change_of_the_setting(self):
        why = self.ask("why does the session start hook not run?")
        self.assertNotIn("set_board_hooks", [op for op, _ in self.ops(why)])
        for question in ("can the agent read my tasks in Jira?", "start the session start hook"):
            out = board_hooks_chat.answer(self.factory, question, self.p, "developer")
            self.assertFalse(out and "set_board_hooks" in [p["args"]["op"] for p in out["propose"]], question)
        self.assertIsNone(board_hooks_chat.answer(self.factory, "can the agent read my tasks in Jira?", self.p,
                                                  "developer"))

    def test_FR_OBD1_AC_8_connect_names_the_tool_asked_about_and_explicit_on_or_off_changes_it(self):
        out = board_hooks_chat.answer(self.factory, "does cursor see my open tasks?", self.p, "developer")
        self.assertEqual(self.ops(out), [("ide_connect", "cursor")])
        self.assertIn("Connect Cursor", out["answer"])
        self.connect()
        for question, body in (("stop injecting the open cards at start", {"inject_on_start": False}),
                               ("stop the rescan at session end", {"rescan_on_end": False}),
                               ("start reading the board at session start", {"inject_on_start": True}),
                               ("disable the board's rescan at session end", {"rescan_on_end": False})):
            out = board_hooks_chat.answer(self.factory, question, self.p, "developer")
            self.assertEqual(out["propose"][0]["args"]["call"]["body"], body, question)


class RouteTest(CockpitTestCase):
    def test_FR_OBD1_AC_8_the_route_reads_and_sets_the_hooks_signed(self):
        p = self.new(title="Bookings")
        path = f"/api/projects/{p.pid}/board/hooks"
        status, got, _ = self.call("GET", path)
        self.assertEqual((status, got["inject_on_start"], got["live_hooks"], got["signer"]), (200, True, False, None))
        status, out, _ = self.call("PUT", path, {"rescan_on_end": False, "person": "", "persona": "developer"})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("PUT", path, {"rescan_on_end": False, **DANA})
        self.assertEqual((status, out["rescan_on_end"], out["rescan_on_end_from"]),
                         (200, False, "this project's own setting"))


if __name__ == "__main__":
    import unittest

    unittest.main()
