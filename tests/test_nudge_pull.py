"""FR-RMN1: a coding agent on another machine hears nudges: a pull token for one machine of the list (shown once, kept as
a hash, by the machines list's editors), the remote hook's pull through a real cockpit server delivering the session's
nudges and its machine's asks as hook output, the reply threaded in the channel, the Swarm's reach for a session
there, refusals with why, the cockpit's routes, the command line and Ask Rihma. Machines and people are made up."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_cockpit import _DIRECT, CockpitTestCase  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import (  # noqa: E402
    agent_hook,
    asks,
    intake_door,
    machines,
    nudge,
    nudge_pull,
    nudge_pull_chat,
    scoped_tokens,
    swarm_reach,
)
from kernel.cli import main  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

IT = {"person": "Ilkka Example", "persona": "it"}
DANA = {"person": "Dana Example", "persona": "developer"}
SESSION = "9f9f9f9f-0000-4000-8000-00000000abcd"


class PullCase(CockpitTestCase):
    def setUp(self):
        super().setUp()
        intake_door.TRIES.by.clear()
        scoped_tokens.RATE.seen.clear()
        self.p = self.factory.new_project("Trainer", mode="mixed", maturity="demo")
        self.q = self.factory.new_project("Other", mode="mixed", maturity="demo")
        machines.add(self.factory, {"name": "gpu-box", "reach": "https", "address": "https://gpu-box.example.com",
                                    "os": "linux", "agents": ["claude-code"]}, **IT)

    def pull_token(self, **kw) -> dict:
        args = {"machine": "gpu-box", "projects": [self.p.pid], "tools": ["claude-code"]} | kw
        return nudge_pull.issue(self.factory, **args, **IT)

    def door(self, path, body, token):
        req = urllib.request.Request(self.origin + path, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "X-Rihmasto-Token": token})
        try:
            with _DIRECT.open(req, timeout=10) as res:
                return res.status, json.loads(res.read() or b"{}")
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read() or b"{}")

    def pull(self, token, event="UserPromptSubmit", project=None):
        return self.door("/i/v1/nudges/pull", {"project": project or self.p.pid, "harness": "claude-code",
                                               "session": SESSION, "event": event, "cwd": "/srv/trainer"}, token)


class PullTokenTest(PullCase):
    def test_FR_RMN1_AC_1_a_pull_token_is_shown_once_kept_as_a_hash_for_one_machine_by_whom_may(self):
        got = self.pull_token(front="https://rihmasto.example.com")
        self.assertTrue(got["token"].startswith("np_"))
        self.assertEqual((got["machine"], got["projects"], got["tools"]), ("gpu-box", [self.p.pid], ["claude-code"]))
        self.assertIn("RIHMA_PULL_TOKEN=" + got["token"], got["setup"]["env"])
        self.assertIn("RIHMA_COCKPIT=https://rihmasto.example.com", got["setup"]["env"])
        self.assertIn("nudge_remote_hook.py --pid " + self.p.pid, got["setup"]["settings"])
        self.assertNotIn(got["token"], got["setup"]["settings"])            # never in a settings file
        self.assertNotIn(got["token"], json.dumps(factory_project(self.factory).ledger().records()))
        kept = json.dumps([p.read_text(encoding="utf-8") for p in self.factory.home.rglob("*.json")])
        self.assertNotIn(got["token"], kept)
        row = nudge_pull.listed(self.factory)[0]
        self.assertEqual((row["id"], row["state"], row["last_pull"]), (got["id"], "live", None))
        self.assertIn("platform-wide, scoped to " + self.p.pid, row["scope_said"])
        for bad in ({"machine": "far-box"}, {"tools": ["notatool"]}, {"projects": ["no-such"]}):
            with self.assertRaises(scoped_tokens.TokenRefused):
                self.pull_token(**bad)
        with self.assertRaises(scoped_tokens.TokenRefused):
            nudge_pull.issue(self.factory, machine="gpu-box", projects=["*"], tools=None, person="Ann",
                             persona="operations")


class PullDoorTest(PullCase):
    def test_FR_RMN1_AC_2_the_remote_hook_pulls_the_sessions_nudges_as_hook_output_and_keeps_its_beat(self):
        tok = self.pull_token()["token"]
        n = nudge.create(self.p, to="claude-code", text="Stop the run and save the checkpoint", **DANA)
        status, out = self.pull(tok)
        self.assertEqual(status, 200, out)
        self.assertEqual((out["nudges"], out["machine"]), ([n["id"]], "gpu-box"))
        self.assertIn("Stop the run and save the checkpoint",
                      out["output"]["hookSpecificOutput"]["additionalContext"])
        got = next(x for x in nudge.listed(self.p) if x["id"] == n["id"])
        self.assertEqual((got["delivered"]["how"], got["delivered"]["machine"]), ("remote hook", "gpu-box"))
        self.assertIn("remote hook on gpu-box", [s for s in got["steps"] if s["key"] == "delivered"][0]["said"])
        beat = agent_hook.read_presence(self.p)[SESSION]
        self.assertEqual((beat["machine"], beat["how"]), ("gpu-box", "remote hook"))
        status, again = self.pull(tok)
        self.assertEqual((status, again["nudges"], again["output"]), (200, [], None))   # delivered once
        rec = self.p.ledger().of_kind("nudge_delivered")[-1]["event"]["payload"]
        self.assertEqual((rec["how"], rec["machine"]), ("remote hook", "gpu-box"))
        status, stop = self.door("/i/v1/nudges/pull", {"project": self.p.pid, "harness": "claude-code",
                                                       "session": SESSION, "event": "Stop"}, tok)
        self.assertEqual(status, 200)

    def test_FR_RMN1_AC_3_asks_to_that_agent_on_that_machine_ride_the_same_pull(self):
        tok = self.pull_token()["token"]
        a = asks.create(self.p, to="claude-code", machine="gpu-box", text="what does nvidia-smi say?", **DANA)["ask"]
        status, out = self.pull(tok)
        self.assertEqual(out["asks"], [a["id"]])
        self.assertIn("what does nvidia-smi say?", out["output"]["hookSpecificOutput"]["additionalContext"])
        self.assertIn("remote hook", [d["how"] for d in asks.get(self.p, a["id"])["delivered"]])
        self.assertEqual(self.pull(tok)[1]["asks"], [])

    def test_FR_RMN1_AC_4_the_agents_reply_threads_under_the_nudge_vouched_by_the_issuer(self):
        tok = self.pull_token()["token"]
        n = nudge.create(self.p, to="claude-code", text="How far is the epoch?", **DANA)
        self.pull(tok)
        status, out = self.door("/i/v1/nudges/answer", {"project": self.p.pid, "nudge": n["id"],
                                                        "answer": "epoch 7 of 10"}, tok)
        self.assertEqual(status, 200, out)
        msg = ch.get(self.p, out["message"])
        self.assertEqual((msg["refs"]["message"], msg["author"]["name"]), (n["message"], "claude-code"))
        self.assertEqual(next(x for x in nudge.listed(self.p) if x["id"] == n["id"])["state"], "answered")
        other = nudge.create(self.p, to="claude-code", text="not delivered there", **DANA)
        status, refused = self.door("/i/v1/nudges/answer", {"project": self.p.pid, "nudge": other["id"],
                                                            "answer": "x"}, tok)
        self.assertEqual(status, 404, refused)

    def test_FR_RMN1_AC_5_out_of_scope_revoked_and_expired_pulls_are_refused_with_why(self):
        got = self.pull_token()
        status, out = self.pull(got["token"], project=self.q.pid)
        self.assertEqual(status, 403)
        self.assertIn("outside this pull token's projects", out["error"])
        status, out = self.door("/i/v1/nudges/pull", {"project": self.p.pid, "harness": "codex", "session": SESSION,
                                                      "event": "Stop"}, got["token"])
        self.assertEqual(status, 403)
        status, out = self.door("/i/v1/nudges/pull", {"project": self.p.pid, "harness": "claude-code",
                                                      "session": SESSION, "event": "Whatever"}, got["token"])
        self.assertEqual(status, 400)
        nudge_pull.revoke(self.factory, got["id"], **IT)
        self.assertIn(self.pull(got["token"])[0], (401, 403))
        late = self.pull_token(days=1)["token"]
        self.clock.advance(days=2)
        self.assertIn(self.pull(late)[0], (401, 403))

    def test_FR_RMN1_AC_6_a_session_there_hears_you_once_its_remote_hook_pulled_lately(self):
        row = {"harness": "claude-code", "machine": "gpu-box", "here": False, "id": SESSION}
        self.assertEqual(swarm_reach.of_session(self.p, row)["level"], "by_ask")
        tok = self.pull_token()["token"]
        never = swarm_reach.of_session(self.p, row)
        self.assertEqual((never["level"], never["fix"]["kind"]), ("by_ask", "remote_hook"))
        self.assertIn("never been used", never["said"])
        self.pull(tok)
        heard = swarm_reach.of_session(self.p, row)
        self.assertEqual((heard["level"], heard["word"]), ("remote_live", "Hears you on its machine"))
        # a token scoped only to self.p must not mark self.q as remote_live
        other_reach = swarm_reach.of_session(self.q, row)
        self.assertEqual(other_reach["level"], "by_ask")
        self.assertIsNone(nudge_pull.reach_of(self.factory, "gpu-box", "claude-code", pid=self.q.pid))
        other_why = nudge_pull_chat.answer(self.factory, "why can't my agent on gpu-box hear me?", self.q, "it")
        self.assertFalse(other_why["answer"].startswith("It can:"), other_why["answer"])
        self.assertEqual(other_why["propose"][0]["args"]["projects"], [self.q.pid])
        self.clock.advance(minutes=nudge_pull.LIVE_MIN + 5)
        self.assertEqual(swarm_reach.of_session(self.p, row)["level"], "by_ask")


class PullSurfacesTest(PullCase):
    def test_FR_RMN1_AC_7_the_cockpit_routes_the_command_line_and_ask_rihma_do_the_same(self):
        status, out, _ = self.call("POST", f"/api/projects/{self.p.pid}/swarm/pull-tokens",
                                   {"machine": "gpu-box", **IT})
        self.assertEqual(status, 200, out)
        self.assertEqual(out["projects"], [self.p.pid])
        status, listed, _ = self.call("GET", f"/api/projects/{self.p.pid}/swarm/pull-tokens")
        self.assertEqual((status, listed["here"][0]["id"]), (200, out["id"]))
        self.assertIn("platform-wide", listed["scope"])
        self.assertNotIn(out["token"], json.dumps(listed))
        status, gone, _ = self.call("POST", f"/api/projects/{self.p.pid}/swarm/pull-tokens/revoke",
                                    {"id": out["id"], **IT})
        self.assertEqual((status, gone["state"]), (200, "revoked"))
        status, _, _ = self.call("POST", f"/api/projects/{self.p.pid}/swarm/pull-tokens",
                                 {"machine": "gpu-box", "person": "factory", "persona": "it"})
        self.assertEqual(status, 403)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["--home", str(self.factory.home), "agent-delivery", "pull-tokens"])
        self.assertEqual(code, 0)
        self.assertIn(out["id"], buf.getvalue())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["--home", str(self.factory.home), "agent-delivery", "remote-hook"])
        self.assertEqual(code, 0)
        self.assertIn("RIHMA_PULL_TOKEN", buf.getvalue())
        got = nudge_pull_chat.answer(self.factory, "make Claude Code on gpu-box hear nudges", self.p, "it")
        args = got["propose"][0]["args"]
        self.assertEqual((args["op"], args["machine"], args["projects"]), ("issue_pull_token", "gpu-box", [self.p.pid]))
        self.assertEqual(args["call"]["path"], f"/api/projects/{self.p.pid}/swarm/pull-tokens")
        self.assertEqual(got["navigate"], {"route": f"#/p/{self.p.pid}/swarm", "control": "swarm_pull_token_new"})
        let_it = nudge_pull_chat.answer(self.factory, "let my agent on gpu-box hear nudges", self.p, "it")
        self.assertEqual(let_it["propose"][0]["args"]["op"], "issue_pull_token")
        nowhere = nudge_pull_chat.answer(self.factory, "pull token for far-box", self.p, "it")
        self.assertIn("not on the machines list", nowhere["answer"])
        whose = nudge_pull_chat.answer(self.factory, "pull token for gpu-box", self.p, "operations")
        self.assertEqual(whose["propose"], [])
        listed = nudge_pull_chat.answer(self.factory, "which machines hear nudges?", self.p, "it")
        self.assertIn("No machine pulls nudges yet", listed["answer"])             # the one there was is revoked
        why = nudge_pull_chat.answer(self.factory, "why can't my agent on gpu-box hear me?", self.p, "it")
        self.assertIn("has no pull token", why["answer"])                           # and the token is proposed
        self.assertEqual(why["propose"][0]["args"]["op"], "issue_pull_token")
        tok = self.pull_token()["token"]
        self.assertIn("gpu-box", nudge_pull_chat.answer(self.factory, "pull tokens", self.p, "it")["answer"])
        why = nudge_pull_chat.answer(self.factory, "why does claude on gpu-box not hear me?", self.p, "it")
        self.assertIn("never been used", why["answer"])                              # the next step: the hook
        self.assertIn("RIHMA_PULL_TOKEN", why["answer"])
        self.pull(tok)
        why = nudge_pull_chat.answer(self.factory, "why can't my agent on gpu-box hear me?", self.p, "it")
        self.assertTrue(why["answer"].startswith("It can: "), why["answer"])

    def test_FR_RMN1_AC_7_ask_rihma_works_with_no_project_open(self):
        from kernel import assistant

        tok = self.pull_token()["token"]
        self.pull(tok)
        home_list = assistant.ask(self.factory, "which machines hear nudges?", project_id=None, persona="developer")
        self.assertEqual(home_list["matches"], ["nudge_pull"])
        self.assertEqual(home_list["navigate"]["route"], "#/settings")
        self.assertIn("gpu-box", home_list["answer"])
        home_why = nudge_pull_chat.answer(self.factory, "why can't my agent on gpu-box hear me?", None, "it")
        self.assertTrue(home_why["answer"].startswith("It can: "), home_why["answer"])
        self.assertEqual(home_why["navigate"]["route"], "#/settings")
        home_issue = nudge_pull_chat.answer(self.factory, "make Claude Code on gpu-box hear nudges", None, "it")
        self.assertEqual(home_issue["navigate"]["route"], "#/settings")
        icall = home_issue["propose"][0]["args"]["call"]
        self.assertEqual(icall["path"], "/api/projects/_factory/swarm/pull-tokens")
        self.assertEqual(icall["body"]["projects"], ["*"])
        st_i, res_i, _ = self.call(icall["method"], icall["path"], icall["body"] | IT)
        self.assertEqual((st_i, res_i["projects"]), (200, ["*"]))
        home_rev = nudge_pull_chat.answer(self.factory, f"revoke pull token {res_i['id']}", None, "it")
        rcall = home_rev["propose"][0]["args"]["call"]
        self.assertEqual(rcall["path"], "/api/projects/_factory/swarm/pull-tokens/revoke")
        st_r, res_r, _ = self.call(rcall["method"], rcall["path"], rcall["body"] | IT)
        self.assertEqual((st_r, res_r["state"]), (200, "revoked"))


if __name__ == "__main__":
    unittest.main()
