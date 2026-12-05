"""Connect and Disconnect Cursor live (M-141, FR-SWM2-AC-3): Rihmasto's hooks in the folder's ``.cursor/hooks.json``
keep the person's own entries, stay out of git, put a nudge into a Cursor conversation at its stop, and come out again
from the Swarm's Disconnect, signed. Every folder, conversation and id is invented in a temporary folder.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import WHO, ConnectCase, ServedCase, cursor_transcript  # noqa: E402

from kernel import (  # noqa: E402  # noqa: E402
    agent_hook,
    agent_hook_fast,
    connect_actions,
    connect_items,
    cursor_hooks,
    ide_connect,
    nudge,
    scorecard_swarm,
    swarm_reach,
)

CSID = "c0ffee00"   # short: the transcript path stays under Windows' path limit


def git_init(folder) -> None:
    subprocess.run(["git", "init", "-q", str(folder)], check=True, capture_output=True, timeout=60)


class CursorHooksFile(ConnectCase):
    def test_FR_SWM2_AC_3_add_keeps_the_owners_hook_and_keeps_the_file_out_of_git(self):
        git_init(self.main)
        own = {"version": 1, "hooks": {"stop": [{"command": "echo mine"}]}}
        cursor_hooks.path(self.main).parent.mkdir(parents=True)
        cursor_hooks.path(self.main).write_text(json.dumps(own), encoding="utf-8")
        added = cursor_hooks.add(self.main, self.p)
        self.assertEqual(added, list(cursor_hooks.EVENTS))
        doc = json.loads(cursor_hooks.path(self.main).read_text(encoding="utf-8"))
        self.assertEqual(doc["hooks"]["stop"][0], {"command": "echo mine"})
        self.assertIn("--harness cursor", doc["hooks"]["stop"][1]["command"])
        self.assertIn(".cursor/hooks.json", (self.main / ".git" / "info" / "exclude").read_text(encoding="utf-8"))
        self.assertEqual(cursor_hooks.add(self.main, self.p), [])          # a second Connect adds nothing
        self.assertTrue(cursor_hooks.live(self.main, self.p.pid))

    def test_FR_SWM2_AC_3_a_tracked_hooks_file_is_never_written(self):
        git_init(self.main)
        cursor_hooks.path(self.main).parent.mkdir(parents=True)
        cursor_hooks.path(self.main).write_text('{"version": 1, "hooks": {}}', encoding="utf-8")
        subprocess.run(["git", "add", ".cursor/hooks.json"], cwd=self.main, check=True, capture_output=True,
                       timeout=60)
        with self.assertRaises(cursor_hooks.Tracked) as e:
            cursor_hooks.add(self.main, self.p)
        self.assertIn("tracked by git", str(e.exception))
        self.assertEqual(cursor_hooks.events(self.main, self.p.pid), [])

    def test_FR_SWM2_AC_3_remove_takes_only_rihmastos_own(self):
        cursor_hooks.path(self.main).parent.mkdir(parents=True)
        cursor_hooks.path(self.main).write_text(json.dumps({"version": 1, "hooks": {"stop": [{"command": "echo mine"}]}}),
                                                encoding="utf-8")
        cursor_hooks.add(self.main, self.p)
        self.assertEqual(cursor_hooks.remove(self.main, self.p.pid), len(cursor_hooks.EVENTS))
        doc = json.loads(cursor_hooks.path(self.main).read_text(encoding="utf-8"))
        self.assertEqual(doc["hooks"], {"stop": [{"command": "echo mine"}]})
        self.assertEqual(cursor_hooks.remove(self.main, self.p.pid), 0)


class CursorHears(ConnectCase):
    def fast(self, event: str, payload: dict) -> dict | None:
        out, old = io.StringIO(), sys.stdout
        sys.stdout = out
        try:
            agent_hook_fast.main(["--home", str(self.factory.home), "--pid", self.p.pid, "--harness", "cursor",
                                  "--event", event], stdin=io.StringIO(json.dumps(payload)))
        finally:
            sys.stdout = old
        return json.loads(out.getvalue()) if out.getvalue().strip() else None

    def test_FR_SWM2_AC_3_a_nudge_reaches_the_conversation_at_its_stop_as_a_followup_message(self):
        nudge.create(self.p, to="cursor", session=CSID[:8], text="Run the cart tests", **WHO)
        out = agent_hook.handle(self.factory.home, self.p.pid, "cursor", "stop",
                                {"conversation_id": CSID, "workspace_roots": [str(self.main)]})
        self.assertIn("Run the cart tests", out["followup_message"])
        n = nudge.read(self.p)["nudges"][-1]
        self.assertEqual((n["state"], n["delivered"]["session"], n["delivered"]["harness"]),
                         ("delivered", CSID, "cursor"))
        self.assertEqual(cursor_hooks.output("beforeSubmitPrompt", "hi"), {"continue": True, "additional_context": "hi"})

    def test_FR_SWM2_AC_3_the_fast_path_reads_the_conversation_id(self):
        self.assertIsNone(self.fast("stop", {"conversation_id": CSID}))   # nothing waits: silent
        nudge.create(self.p, to="cursor", session=CSID[:8], text="Check the build", **WHO)
        out = self.fast("stop", {"conversation_id": CSID, "workspace_roots": [str(self.main)]})
        self.assertIn("Check the build", out["followup_message"])
        beat = agent_hook.read_presence(self.p)
        self.assertTrue(any(b.get("harness") == "cursor" for b in beat.values()), beat)

    def test_FR_SWM2_AC_3_a_cursor_session_is_live_with_the_hooks_and_on_read_or_copy_without(self):
        cursor_transcript(self.agent_home, self.main, CSID, [("1", "Wire the cart", "pending")])
        row = next(s for s in self.fresh()["sessions"] if s["harness"] == "cursor")
        self.assertEqual(swarm_reach.of_session(self.p, row, home=self.agent_home)["level"], "copy_only")
        cursor_hooks.add(self.main, self.p)
        reach = swarm_reach.of_session(self.p, row, home=self.agent_home)
        self.assertEqual(reach["level"], "live")
        self.assertEqual(reach["disconnect"]["item"], "agent:cursor:" + connect_items.folder_key(str(self.main)))


class CursorConnectDisconnect(ConnectCase):
    def test_FR_SWM2_AC_3_connect_cursor_live_writes_the_server_and_the_hooks_and_disconnect_takes_both(self):
        out = ide_connect.connect(self.p, tool="cursor", user_home=self.agent_home, **WHO)
        self.assertEqual(out["live"], list(cursor_hooks.EVENTS))
        self.assertIn("rihma", json.loads((self.agent_home / ".cursor" / "mcp.json").read_text("utf-8"))["mcpServers"])
        ids = [x["id"] for x in connect_items.agents_of(self.p)]
        key = "agent:cursor:" + connect_items.folder_key(str(self.main))
        self.assertIn(key, ids)
        done = connect_actions.disconnect(self.factory, key, project=self.p, reason="trying it", **WHO)
        self.assertIn("Disconnected Cursor", done["said"])
        self.assertEqual(cursor_hooks.events(self.main, self.p.pid), [])
        self.assertEqual(self.p.ledger().of_kind("connection_disconnected")[-1]["event"]["payload"]["id"], key)

    def test_FR_SWM2_AC_3_disconnecting_cursor_everywhere_takes_its_hooks_from_every_folder(self):
        ide_connect.connect(self.p, tool="cursor", user_home=self.agent_home, **WHO)
        done = connect_actions.disconnect(self.factory, connect_items.CURSOR_ID, user_home=self.agent_home,
                                          reason="", **WHO)
        self.assertIn("hooks went from 1 folder", done["said"])
        self.assertEqual(cursor_hooks.events(self.main, self.p.pid), [])

    def test_FR_SWM2_AC_3_connect_and_disconnect_cursor_honor_agents_home_env(self):
        other_home = self.tmp / "other_home"
        other_home.mkdir()
        with mock.patch("pathlib.Path.home", return_value=other_home):
            out = ide_connect.connect(self.p, tool="cursor", **WHO)
            self.assertEqual(out["mcp"], "connected")
            self.assertFalse((other_home / ".cursor" / "mcp.json").exists())
            self.assertEqual(connect_items.cursor_file(), self.agent_home / ".cursor" / "mcp.json")
            self.assertIn("rihma", json.loads(connect_items.cursor_file().read_text("utf-8"))["mcpServers"])
            done = connect_actions.disconnect(self.factory, connect_items.CURSOR_ID, reason="", **WHO)
            self.assertIn("removed from your Cursor settings", done["said"])
            self.assertNotIn("rihma", json.loads(connect_items.cursor_file().read_text("utf-8"))["mcpServers"])

    def test_FR_SWM2_AC_3_on_read_cursor_still_offers_connect_fix_for_live_hooks(self):
        cursor_transcript(self.agent_home, self.main, CSID, [("1", "Wire the cart", "pending")])
        mcp = self.agent_home / ".cursor" / "mcp.json"
        mcp.parent.mkdir(parents=True, exist_ok=True)
        mcp.write_text(json.dumps({"mcpServers": {"rihma": {"command": "rihmasto"}}}), encoding="utf-8")
        self.fresh()
        st = scorecard_swarm.tool_state(self.p, "cursor")
        self.assertEqual(st["reach"]["level"], "on_read")
        self.assertTrue(st["needs_connect"], st)
        fx = {f.id: f for f in scorecard_swarm.provide(self.factory, self.p)}
        self.assertIn("swarm.connect-cursor", fx)
        self.assertTrue(any(".cursor/hooks.json" in w for w in fx["swarm.connect-cursor"].writes[self.p.pid]))
        # Once hooks are tracked by git, hooks cannot be added, so on_read is treated as good.
        git_init(self.main)
        cursor_hooks.path(self.main).parent.mkdir(parents=True, exist_ok=True)
        cursor_hooks.path(self.main).write_text('{"version": 1, "hooks": {}}', encoding="utf-8")
        subprocess.run(["git", "add", ".cursor/hooks.json"], cwd=self.main, check=True, capture_output=True,
                       timeout=60)
        self.assertFalse(scorecard_swarm.tool_state(self.p, "cursor")["needs_connect"])


class SwarmDisconnectRoute(ServedCase):
    def test_FR_SWM2_AC_3_the_swarms_disconnect_is_the_signed_connect_disconnect_with_the_lanes_item(self):
        cursor_transcript(self.agent_home, self.main, CSID, [("1", "Wire the cart", "pending")])
        cursor_hooks.add(self.main, self.p)
        row = next(s for s in self.fresh()["sessions"] if s["harness"] == "cursor")
        item = swarm_reach.of_session(self.p, row, home=self.agent_home)["disconnect"]["item"]
        status, out = self.call("POST", "/api/connect/disconnect", {"item": item, "project": self.p.pid,
                                                                    "reason": "from the swarm", **WHO})
        self.assertEqual(status, 200, out)
        self.assertEqual(cursor_hooks.events(self.main, self.p.pid), [])
        reach = swarm_reach.of_session(self.p, row, home=self.agent_home)
        self.assertEqual(reach["level"], "copy_only")
        self.assertNotIn("disconnect", reach)


if __name__ == "__main__":
    import unittest

    unittest.main()
