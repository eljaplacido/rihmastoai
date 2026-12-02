"""The agent swarm (FR-SWM1): every session as its own lane, nudges that reach a running session, hand-offs that can
be followed, and a reach that is said honestly.

Each test builds a factory and a coding agent's home (tests/swarm_fixture.py) in a temporary folder: a project
adopted from a folder, a part beside it, Claude Code sessions in the folder, in the part and in the folder above.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from swarm_fixture import claude_session, now_utc  # noqa: E402

from kernel import (  # noqa: E402
    agent_channel as ch,
    agent_hook,
    agent_hook_fast,
    agent_sessions,
    ide_connect,
    nudge,
    project_origin,
    scorecard,
    scorecard_swarm,
    swarm,
    swarm_chat,
    swarm_reach,
)
from kernel.store import Factory, FixedClock  # noqa: E402

SID = "1a2b3c4d-1111-4222-8333-444455556666"
SID2 = "5e6f7a8b-1111-4222-8333-444455556666"


def tree(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(str(p).encode() + p.read_bytes())
    return h.hexdigest()


class SwarmCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.now = now_utc()
        self.clock = FixedClock(self.now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.factory = Factory(self.tmp / "home", clock=self.clock)
        project_origin.clear_cache()
        agent_sessions.clear_cache()
        self.agent_home = self.tmp / "person"
        (self.agent_home / ".claude" / "projects").mkdir(parents=True)
        env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(self.agent_home)})
        env.start()
        self.addCleanup(env.stop)
        self.work = self.tmp / "work"
        self.main = self.work / "shop"
        self.part = self.work / "shop-deploy"
        for f in (self.main, self.part, self.work / "sibling"):
            f.mkdir(parents=True)
        self.p = self.new(title="Shop")
        self.p.update_meta(source_kind="adopted", upstream=str(self.main))
        self.p.write("adopted.json", {"source": str(self.main), "source_kind": "path"})
        self.p.write("parts.json", [{"path": str(self.part), "label": "deploy", "kind": "folder"}])

    def session(self, cwd: Path, sid: str, minutes_ago: int = 1, started_hours_ago: float = 2, **kw) -> Path:
        return claude_session(self.agent_home, cwd, sid, started=self.now - dt.timedelta(hours=started_hours_ago),
                              last=self.now - dt.timedelta(minutes=minutes_ago), **kw)

    def fresh(self) -> dict:
        agent_sessions.clear_cache()
        return agent_sessions.sessions(self.p, fresh=True)


class SessionsTest(SwarmCase):
    def test_FR_SWM1_AC_1_each_session_is_its_own_lane_in_the_main_folder_its_parts_and_the_folder_above(self):
        self.session(self.main, SID, todos=[("Write the form", "completed"), ("Test the form", "in_progress")],
                     touched=[self.main / "app.py"], tokens=285_000)
        self.session(self.main, SID2, minutes_ago=30)
        self.session(self.part, "9c9c9c9c-0000-4000-8000-000000000001", minutes_ago=50)
        self.session(self.work, "7d7d7d7d-0000-4000-8000-000000000002", touched=[self.main / "app.py"])
        self.session(self.work, "6e6e6e6e-0000-4000-8000-000000000003", touched=[self.work / "sibling" / "x.py"])
        found = self.fresh()
        lanes = {s["lane"]: s for s in found["sessions"]}
        self.assertEqual(set(lanes), {"claude-code:1a2b3c4d", "claude-code:5e6f7a8b", "claude-code:9c9c9c9c",
                                      "claude-code:7d7d7d7d"})
        first = lanes["claude-code:1a2b3c4d"]
        self.assertEqual([t["content"] for t in first["todos"]], ["Write the form", "Test the form"])
        self.assertEqual(first["now_doing"]["tool"], "Bash")
        self.assertEqual(first["context"]["tokens"], 285_000)
        self.assertIsNone(first["context"]["window"])                 # an unknown model: its window is not guessed
        self.assertEqual(first["files_touched"], ["app.py"])
        self.assertTrue(first["active"])
        self.assertEqual(lanes["claude-code:9c9c9c9c"]["folder"], "deploy")
        self.assertIn("parent folder, 1 file under main", lanes["claude-code:7d7d7d7d"]["matched_by"])
        self.assertTrue(any("touched no file of this project" in c for c in found["cannot_see"]))

    def test_FR_SWM1_AC_1_a_long_session_is_read_from_its_tail_and_a_known_window_gives_a_percentage(self):
        path = self.session(self.main, SID, model="claude-test[1m]", tokens=500_000)
        with path.open("r+b") as fh:            # a big session: only the tail is read
            head = fh.read()
            fh.seek(0)
            fh.write(head.split(b"\n", 1)[0] + b"\n" + b" " * 3_000_000 + b"\n" + head.split(b"\n", 1)[1])
        row = self.fresh()["sessions"][0]
        self.assertEqual((row["context"]["window"], row["context"]["pct"]), (1_000_000, 50))


class NudgeTest(SwarmCase):
    def test_FR_SWM1_AC_2_a_nudge_is_posted_kept_and_delivered_once_to_the_session_it_names(self):
        n = nudge.create(self.p, to="claude-code", session="1a2b3c4d", text="What is left?", person="Aino",
                         persona="developer")
        self.assertEqual((n["id"], n["state"]), ("N-0001", "sent"))
        self.assertEqual(json.loads(self.p.path(nudge.PENDING).read_text())["targets"], {"claude-code:1a2b3c4d": 1})
        self.assertIn("@claude-code", ch.get(self.p, n["message"])["text"])
        self.assertEqual(nudge.claim(self.p, "claude-code", SID2, "PostToolUse"), [])     # another session
        got: list = []
        threads = [threading.Thread(target=lambda: got.extend(nudge.claim(self.p, "claude-code", SID, "PostToolUse")))
                   for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual([g["id"] for g in got], ["N-0001"])                               # once, never twice
        self.assertEqual(json.loads(self.p.path(nudge.PENDING).read_text())["targets"], {})
        rec = self.p.ledger().of_kind("nudge_delivered")[-1]["event"]["payload"]
        self.assertEqual((rec["id"], rec["session"], rec["event"]), ("N-0001", SID, "PostToolUse"))
        self.assertFalse(any("What is left" in json.dumps(r) for r in self.p.ledger().records()))   # ids, never text
        ch.post(self.p, author=ch.agent("claude-code", "Aino", "developer"), kind="answer", text="Two tests left.",
                refs={"message": n["message"]})
        steps = nudge.listed(self.p)[0]["steps"]
        self.assertEqual([s["done"] for s in steps], [True, True, True])
        self.assertIn("PostToolUse hook, session 1a2b3c4d", steps[1]["said"])

    def test_FR_SWM1_AC_2_only_a_person_nudges_a_withdrawn_nudge_is_never_delivered_and_a_repeat_is_refused(self):
        with self.assertRaises(nudge.NudgeRefused):
            nudge.create(self.p, to="claude-code", text="go", person="", persona="developer")
        with self.assertRaises(nudge.NudgeRefused):
            nudge.create(self.p, to="claude-code", text="go", person="Aino", persona="a-bot")
        with self.assertRaises(nudge.NudgeRefused):
            nudge.create(self.p, to="a-robot", text="go", person="Aino", persona="developer")
        n = nudge.create(self.p, to="cursor", text="Run the suite", person="Aino", persona="developer")
        with self.assertRaises(nudge.NudgeRefused):
            nudge.create(self.p, to="cursor", text="Run the suite", person="Aino", persona="developer")
        nudge.withdraw(self.p, n["id"], person="Aino", persona="developer")
        self.assertEqual(nudge.claim(self.p, "cursor", "any", "Stop"), [])
        with self.assertRaises(nudge.NudgeRefused):
            nudge.withdraw(self.p, n["id"], person="Aino", persona="developer")


class HookTest(SwarmCase):
    def run_fast(self, event: str, payload: dict) -> str:
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            code = agent_hook_fast.main(["--home", str(self.factory.home), "--pid", self.p.pid, "--harness",
                                         "claude-code", "--event", event], stdin=io.StringIO(json.dumps(payload)))
        self.assertEqual(code, 0)
        return out.getvalue()

    def test_FR_SWM1_AC_3_the_hook_keeps_presence_and_puts_a_waiting_nudge_into_the_running_session(self):
        payload = {"session_id": SID, "cwd": str(self.main)}
        self.assertEqual(self.run_fast("PostToolUse", payload), "")                    # nothing waits: no output
        self.assertEqual(agent_hook.read_presence(self.p)[SID]["event"], "PostToolUse")
        n = nudge.create(self.p, to="claude-code", text="Stop and run the tests", kind="instruct", person="Aino",
                         persona="developer")
        out = json.loads(self.run_fast("PostToolUse", payload))
        context = out["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("Aino tells you, through Rihmasto (N-0001", context)
        self.assertIn(f"reply_to {n['message']}", context)
        self.assertEqual(self.run_fast("PostToolUse", payload), "")                    # delivered once
        nudge.create(self.p, to="claude-code", text="One more thing?", person="Aino", persona="developer")
        stop = json.loads(self.run_fast("Stop", payload | {"stop_hook_active": False}))
        self.assertEqual(stop["decision"], "block")
        self.assertEqual(self.run_fast("Stop", payload | {"stop_hook_active": True}), "")   # never a loop
        self.run_fast("Notification", payload | {"message": "Claude needs your permission to use Bash"})
        self.assertTrue(agent_hook.read_presence(self.p)[SID]["waiting"])
        self.session(self.main, SID, pending_tool=True)
        self.fresh()
        v = swarm.view(self.p, "24h")
        lane = next(r for r in v["lanes"] if r["key"] == "claude-code:1a2b3c4d")
        self.assertEqual(lane["state"], "waiting_on_you")           # only because its hook said so
        self.assertEqual([x["rule"] for x in v["stuck"] if x["lane"] == lane["key"]], ["waiting_on_you"])

    def test_FR_SWM1_AC_3_a_broken_home_or_an_unknown_project_never_stands_in_the_agents_way(self):
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.assertEqual(agent_hook_fast.main(["--home", str(self.tmp / "nowhere"), "--pid", "nope", "--event",
                                                   "Stop"], stdin=io.StringIO("{not json")), 0)
        self.assertEqual(out.getvalue(), "")

    def test_FR_SWM1_AC_3_the_fast_path_imports_no_kernel_module(self):
        script = Path(agent_hook_fast.__file__)
        done = subprocess.run([sys.executable, "-I", "-X", "importtime", str(script), "--home",
                               str(self.factory.home), "--pid", self.p.pid, "--event", "PostToolUse"],
                              input=json.dumps({"session_id": SID}), capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.assertNotIn("kernel.", done.stderr)


class ConnectAndReachTest(SwarmCase):
    def setUp(self) -> None:
        super().setUp()
        settings = self.main / ".claude" / "settings.local.json"
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({"hooks": {"SessionStart": [{"hooks": [{"type": "command",
                                                                               "command": "node own-start.mjs"}]}],
                                                  "SessionEnd": [{"hooks": [{"type": "command",
                                                                             "command": "node own-end.mjs"}]}]}}),
                            encoding="utf-8")

    def reach(self) -> dict:
        row = self.fresh()["sessions"][0]
        return swarm_reach.of_session(self.p, row)

    def test_FR_SWM1_AC_4_connect_adds_the_live_hooks_keeps_the_owners_own_and_disconnect_takes_only_ours(self):
        self.session(self.main, SID, started_hours_ago=0.01)
        self.assertEqual(self.reach()["level"], "copy_only")
        out = ide_connect.connect(self.p, tool="claude", person="Aino", persona="developer", which=lambda n: None)
        self.assertEqual(out["live"], list(ide_connect.LIVE_EVENTS))
        kept = json.loads((self.main / ".claude" / "settings.local.json").read_text(encoding="utf-8"))
        self.assertEqual(kept["hooks"]["SessionStart"][0]["hooks"][0]["command"], "node own-start.mjs")
        self.assertEqual(kept["hooks"]["SessionEnd"][0]["hooks"][0]["command"], "node own-end.mjs")
        self.assertIn("agent_hook_fast.py", kept["hooks"]["PostToolUse"][0]["hooks"][0]["command"])
        again = ide_connect.connect(self.p, tool="claude", person="Aino", persona="developer", which=lambda n: None)
        self.assertEqual(again["live"], [])                                              # a second Connect: nothing
        self.assertEqual(self.reach()["level"], "next_session")                          # it started before them
        self.clock.advance(minutes=5)
        self.session(self.main, SID2, started_hours_ago=-0.02, minutes_ago=-1)          # a session after Connect
        rows = {s["id"]: s for s in self.fresh()["sessions"]}
        self.assertEqual(swarm_reach.of_session(self.p, rows[SID2])["level"], "live")
        agent_hook.beat(self.p.path("."), "claude-code", SID, "PostToolUse", {})        # its hook was heard
        self.assertEqual(swarm_reach.of_session(self.p, rows[SID])["level"], "live")
        gone = ide_connect.disconnect(self.p, person="Aino", persona="developer")
        self.assertEqual(gone["removed"], len(ide_connect.LIVE_EVENTS) + 1)
        left = json.loads((self.main / ".claude" / "settings.local.json").read_text(encoding="utf-8"))
        self.assertEqual(left["hooks"], {"SessionStart": [{"hooks": [{"type": "command", "command": "node own-start.mjs"}]}],
                                         "SessionEnd": [{"hooks": [{"type": "command", "command": "node own-end.mjs"}]}]})


class ViewTest(SwarmCase):
    def test_FR_SWM1_AC_5_the_view_reads_lanes_tracker_and_stuck_and_writes_nothing(self):
        self.session(self.main, SID, todos=[("Test the form", "in_progress")])
        n = nudge.create(self.p, to="claude-code", text="What is left?", person="Aino", persona="business_owner")
        self.clock.advance(minutes=20)
        before = tree(self.factory.home)
        v = swarm.view(self.p, "24h")
        self.assertEqual(tree(self.factory.home), before)
        bands = {b: [lane["key"] for lane in v["lanes"] if lane["band"] == b] for b in ("people", "coding")}
        self.assertEqual(bands["coding"][0], "claude-code:1a2b3c4d")
        self.assertEqual(v["lanes"][1]["todos_open"], 1)
        item = next(t for t in v["tracker"] if t["id"] == n["id"])
        self.assertEqual(item["state"], "sent")
        self.assertIn("not delivered after 20 min", item["stalled"]["why"])
        self.assertEqual(item["stalled"]["fix"]["kind"], "connect")
        self.assertEqual([s["rule"] for s in v["stuck"]], ["not_hearing"])
        self.assertEqual(v["summary"]["open_nudges"], 1)
        with self.assertRaises(ValueError):
            swarm.view(self.p, "1y")

    def test_FR_SWM1_AC_5_a_copied_hand_off_given_three_times_is_one_item_stalled_with_send_it_live(self):
        for _ in range(3):
            msg = ch.post(self.p, author=ch.person("Aino", "developer"), kind="handoff",
                          text="Handed off to Claude Code (brief copied), for T-002.", refs={"tasks": ["T-002"]})
            self.p.log("agent_handoff", {"to": "claude-code", "via": "copy", "person": "Aino", "persona": "developer",
                                         "change": "T-002", "sha256": "sha256:abc", "message": msg["id"]})
        self.clock.advance(hours=3)
        items = swarm.handoffs(self.p, self.clock.stamp())
        self.assertEqual(len(items), 1)
        self.assertEqual((items[0]["times"], items[0]["state"]), (3, "copied"))
        self.assertEqual(items[0]["stalled"]["fix"]["kind"], "send_live")
        said = swarm_chat.answer(self.factory, "was the hand-off picked up?", self.p, "product_owner")
        self.assertIn("Hand-off to Claude Code for T-002", said["answer"])
        self.assertEqual(said["propose"][0]["args"]["op"], "nudge_agent")
        self.assertIn("rihma_handoff", said["propose"][0]["args"]["text"])
        ch.post(self.p, author=ch.agent("claude-code", "Aino", "developer"), kind="progress",
                text="Started on T-002", refs={"tasks": ["T-002"]})
        self.assertEqual(swarm.handoffs(self.p, self.clock.stamp())[0]["state"], "answered")

    def test_FR_SWM1_AC_5_a_question_put_to_an_agent_before_nudges_existed_shows_as_never_delivered(self):
        ch.post(self.p, author=ch.person("Aino", "developer"), kind="question", text="@claude-code are you done?")
        self.clock.advance(hours=1)
        v = swarm.view(self.p, "24h")
        q = next(t for t in v["tracker"] if t["kind"] == "question")
        self.assertIn("no hook delivered it", q["stalled"]["why"])


class ScorecardAndChatTest(SwarmCase):
    def test_FR_SWM1_AC_6_the_scorecard_says_now_vs_should_per_project_and_connect_it_is_a_fix(self):
        self.session(self.main, SID)
        other = self.new(title="Library")
        grid = scorecard.grid(self.factory, area="swarm")
        rows = {r["project"]: r["cells"] for r in grid["rows"]}
        self.assertEqual(rows[self.p.pid]["claude"]["state"], "look")
        self.assertEqual(rows[self.p.pid]["claude"]["fix"], "swarm.connect-claude")
        self.assertEqual(rows[self.p.pid]["claude"]["evidence_href"], f"#/p/{self.p.pid}/swarm")
        self.assertIn(rows[other.pid]["claude"]["state"], ("unavailable", "na"))
        fixes = {f.id: f for f in scorecard_swarm.provide(self.factory)}
        fix = fixes["swarm.connect-claude"]
        self.assertEqual((fix.op, fix.priority, fix.projects), ("ide_connect", "P2", [self.p.pid]))
        self.assertEqual(fix.args[self.p.pid], {"tool": "claude", "folder": str(self.main)})
        self.assertIn(".claude/settings.local.json", fix.writes[self.p.pid][0])

    def test_FR_SWM1_AC_7_ask_rihma_reads_the_swarm_and_proposes_a_nudge_a_withdrawal_and_connect_it(self):
        self.session(self.main, SID)
        said = swarm_chat.answer(self.factory, "what are my agents doing?", self.p, "developer")
        self.assertIn("1 agent session active now", said["answer"])
        self.assertEqual(said["propose"], [], "a question about the swarm only reads (SW-swarm-6)")
        self.assertIn("connect the agents", said["answer"])
        for words in ("connect my agents", "connect my agents so they hear me"):
            asked = swarm_chat.answer(self.factory, words, self.p, "developer")
            self.assertEqual((asked["propose"][0]["args"]["op"], asked["propose"][0]["args"]["fixes"]),
                             ("apply_fixes", ["swarm.connect-claude"]), words)
        nudge_q = swarm_chat.answer(self.factory, "nudge claude code: run the full suite", self.p, "developer")
        args = nudge_q["propose"][0]["args"]
        self.assertEqual((args["op"], args["to"], args["text"], args["kind"]),
                         ("nudge_agent", "claude-code", "run the full suite", "instruct"))
        self.assertIn("Copy only", nudge_q["answer"])
        nudge.create(self.p, to="claude-code", text="What is left?", person="Aino", persona="developer")
        self.clock.advance(minutes=30)
        late = swarm_chat.answer(self.factory, "did claude get my question?", self.p, "developer")
        self.assertIn("It is stuck", late["answer"])
        self.assertEqual(late["propose"][0]["args"]["op"], "apply_fixes")
        back = swarm_chat.answer(self.factory, "withdraw my nudge", self.p, "developer")
        args = back["propose"][0]["args"]
        self.assertEqual((args["op"], args["nudge"], args["call"]["path"]),
                         ("withdraw_nudge", "N-0001", f"/api/projects/{self.p.pid}/swarm/withdraw"))


class ReadOnlyTest(SwarmCase):
    """SW-swarm-6: Connect it writes Rihma's hooks into the project's folder, so it is proposed only when asked for,
    and never on an archived project, whose folder Rihmasto no longer writes to."""

    def test_FR_SWM1_AC_17_a_question_about_the_agents_proposes_no_write_and_an_archived_project_none_at_all(self):
        from kernel.project_archive import archive

        self.session(self.main, SID)
        for q in ("show me the swarm", "who is working on this?", "what are my agents doing?"):
            for persona in ("developer", "product_owner"):
                said = swarm_chat.answer(self.factory, q, self.p, persona)
                self.assertEqual(said["propose"], [], (q, persona))
        archive(self.factory, self.p.pid, person="Aino", persona="business_owner", reason="done")
        p = self.factory.project(self.p.pid)
        for q in ("show me the swarm", "connect my agents", "connect claude code"):
            said = swarm_chat.answer(self.factory, q, p, "developer")
            self.assertEqual(said["propose"], [], q)
        self.assertIn("restore it first", swarm_chat.answer(self.factory, "connect my agents", p, "developer")["answer"])


class RoutesTest(SwarmCase):
    """The swarm's routes on a running cockpit: reads, a signed nudge and its withdrawal, and a hand-off given twice."""

    def setUp(self) -> None:
        super().setUp()
        from test_cockpit import CockpitTestCase

        self.server_case = CockpitTestCase("call")
        self.server_case.factory, self.server_case.tmp = self.factory, self.tmp
        from cockpit.server import make_server
        from test_cockpit import FakeRunner

        self.server, boot = make_server(self.factory, 0, runner=FakeRunner())
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.server_case.server, self.server_case.origin = self.server, self.server.origin
        status, body, _ = self.server_case.call("POST", "/auth", {"bootstrap": boot}, token=None)
        self.server_case.token = body["token"]
        self.call = self.server_case.call

    def test_FR_SWM1_AC_8_routes_read_the_swarm_sign_a_nudge_and_refuse_a_repeated_hand_off(self):
        self.session(self.main, SID)
        pid = self.p.pid
        status, v, _ = self.call("GET", f"/api/projects/{pid}/swarm?window=7d")
        self.assertEqual((status, v["window"]), (200, "7d"))
        status, lane, _ = self.call("GET", f"/api/projects/{pid}/swarm/lane?lane=claude-code:1a2b3c4d")
        self.assertEqual(lane["session"]["todos"], [])
        self.assertEqual(self.call("GET", f"/api/projects/{pid}/swarm/lane?lane=claude-code:ffffffff")[0], 404)
        body = {"to": "claude-code", "session": "1a2b3c4d", "text": "What is left?"}
        self.assertEqual(self.call("POST", f"/api/projects/{pid}/swarm/nudge", body | {"person": ""})[0], 403)
        status, out, _ = self.call("POST", f"/api/projects/{pid}/swarm/nudge",
                                   body | {"person": "Aino", "persona": "business_owner"})
        self.assertEqual(status, 201, out)
        self.assertIn("N-0001 sent to Claude Code session 1a2b3c4d. Copy only", out["said"])
        status, out, _ = self.call("POST", f"/api/projects/{pid}/swarm/withdraw",
                                   {"nudge": "N-0001", "person": "Aino", "persona": "business_owner"})
        self.assertEqual((status, out["nudge"]["state"]), (200, "withdrawn"))
        hand = {"to": "claude-code", "via": "copy", "person": "Aino", "persona": "developer"}
        self.assertEqual(self.call("POST", f"/api/projects/{pid}/handoff", hand)[0], 201)
        status, out, _ = self.call("POST", f"/api/projects/{pid}/handoff", hand)
        self.assertEqual(status, 409, out)
        self.assertIn("Already handed", out["error"])
