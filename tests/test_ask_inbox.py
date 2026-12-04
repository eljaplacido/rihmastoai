"""FR-XAG2: asks reach an agent on another machine, or in a deployment, without a person copying them: an inbox token
(shown once, kept as a hash, scoped to an agent, a place and projects, issued by the machines list's editors), the
intake door's two calls through a real cockpit server, the answer filed in the channel vouched by the issuer, every
refusal with its reason, the cockpit's routes, the command line and Ask Rihma. Machines and people are made up."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_cockpit import _DIRECT, CockpitTestCase  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import ask_inbox, ask_inbox_chat, asks, intake_door, machines, scoped_tokens  # noqa: E402
from kernel.cli import main  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

IT = {"person": "Ilkka Example", "persona": "it"}
DANA = {"person": "Dana Example", "persona": "developer"}


class InboxCase(CockpitTestCase):
    def setUp(self):
        super().setUp()
        intake_door.TRIES.by.clear()
        scoped_tokens.RATE.seen.clear()
        self.p = self.factory.new_project("Webshop", mode="mixed", maturity="demo")
        self.q = self.factory.new_project("Orders", mode="mixed", maturity="demo")
        machines.add(self.factory, {"name": "build-box", "reach": "https", "address": "https://build-box.example.com",
                                    "os": "linux", "agents": ["codex"]}, **IT)

    def put(self, project=None, to="codex", machine="build-box", text="run the suite and report the failures"):
        return asks.create(project or self.p, to=to, machine=machine, text=text, why="to see the build", **DANA)["ask"]

    def inbox(self, **kw) -> dict:
        args = {"agent": "codex", "place": "build-box", "projects": [self.p.pid]} | kw
        return ask_inbox.issue(self.factory, **args, **IT)

    def door(self, path, body, token):
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.origin + path, data=data, method="POST",
                                     headers={"Content-Type": "application/json", "X-Rihmasto-Token": token})
        try:
            with _DIRECT.open(req, timeout=10) as res:
                return res.status, json.loads(res.read() or b"{}")
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read() or b"{}")


class InboxTokenTest(InboxCase):
    def test_FR_XAG2_AC_1_an_inbox_token_is_shown_once_kept_as_a_hash_and_issued_by_whom_may(self):
        got = self.inbox(front="https://rihmasto.example.com")
        self.assertTrue(got["token"].startswith("xq_"))
        self.assertEqual((got["agent"], got["place"], got["projects"]), ("codex", "build-box", [self.p.pid]))
        self.assertEqual(got["endpoint"], "https://rihmasto.example.com/i/v1/asks")
        self.assertIn("rihma_ask_poller.py", got["how"]["drop"])
        self.assertIn("--token-env RIHMA_ASK_TOKEN", got["how"]["drop"])
        self.assertNotIn(got["token"], got["how"]["drop"])                   # the command line never holds it
        kept = json.dumps([p.read_text(encoding="utf-8") for p in self.factory.home.rglob("*.json")])
        self.assertNotIn(got["token"], kept)
        led = factory_project(self.factory).ledger()
        self.assertNotIn(got["token"], json.dumps(led.records()))
        rec = led.of_kind("ask_inbox_issued")[-1]["event"]["payload"]
        self.assertEqual((rec["agent"], rec["place"], rec["projects"]), ("codex", "build-box", [self.p.pid]))
        row = ask_inbox.listed(self.factory)[0]
        self.assertEqual((row["id"], row["state"], row["polls"], row["last_polled"]), (got["id"], "live", 0, None))
        with self.assertRaises(scoped_tokens.TokenRefused) as who:
            ask_inbox.issue(self.factory, agent="codex", place="build-box", projects=["*"], person="Ann",
                            persona="operations")
        self.assertIn("developer, it", str(who.exception))
        with mock.patch("kernel.teams.is_solo", return_value=False), self.assertRaises(scoped_tokens.TokenRefused):
            ask_inbox.issue(self.factory, agent="codex", place="build-box", projects=["*"], **DANA)   # IT's, in a team

    def test_FR_XAG2_AC_2_a_place_is_a_machine_of_the_list_or_a_projects_deployment(self):
        self.assertEqual(self.inbox(place="shop:prod".replace("shop", self.p.pid))["place"], f"{self.p.pid}:prod")
        for bad, why in (("laptop-x", "machines list"), ("nope:prod", "no project nope")):
            with self.assertRaises(scoped_tokens.TokenRefused) as refused:
                self.inbox(place=bad)
            self.assertIn(why, str(refused.exception))
        with self.assertRaises(scoped_tokens.TokenRefused):
            self.inbox(agent="Not An Agent!")
        with self.assertRaises(scoped_tokens.TokenRefused):
            self.inbox(projects=["no-such-project"])


class InboxDoorTest(InboxCase):
    def test_FR_XAG2_AC_3_the_agent_fetches_its_open_asks_each_marked_delivered_once(self):
        tok = self.inbox()["token"]
        a1 = self.put()
        a2 = self.put(machine=None, text="what is the branch there?")      # naming no machine: it hears it too
        self.put(to="claude-code")                                           # another agent's: not this one's
        self.put(project=self.q)                                             # outside the token's projects
        status, out = self.door("/i/v1/asks", {}, tok)
        self.assertEqual(status, 200, out)
        self.assertEqual([a["ask"] for a in out["asks"]], [a1["id"], a2["id"]])
        self.assertEqual((out["agent"], out["place"]), ("codex", "build-box"))
        got = asks.get(self.p, a1["id"])
        self.assertEqual([d["how"] for d in got["delivered"]], ["inbox"])
        self.door("/i/v1/asks", {}, tok)                                     # fetched again: not delivered twice
        self.assertEqual(len(asks.get(self.p, a1["id"])["delivered"]), 1)
        row = ask_inbox.listed(self.factory)[0]
        self.assertEqual((row["polls"], row["delivered"]), (2, 4))
        self.assertIsNotNone(row["last_polled"])
        polled = factory_project(self.factory).ledger().of_kind("ask_inbox_polled")
        self.assertEqual(polled[-1]["event"]["payload"]["asks"], [a1["id"], a2["id"]])
        self.assertNotIn("run the suite", json.dumps(polled))               # never a word of an ask

    def test_FR_XAG2_AC_4_the_answer_is_filed_in_the_channel_vouched_by_the_issuer(self):
        tok = self.inbox()["token"]
        a1 = self.put()
        status, out = self.door("/i/v1/asks/answer", {"project": self.p.pid, "ask": a1["id"],
                                                      "answer": "2 failures in test_cart"}, tok)
        self.assertEqual(status, 200, out)
        self.assertEqual(out["state"], "answered")
        self.assertEqual(asks.get(self.p, a1["id"])["state"], "answered")
        rec = self.p.ledger().of_kind("ask_answered")[-1]["event"]["payload"]
        self.assertEqual((rec["ask"], rec["via"], rec["person"]), (a1["id"], "inbox", "Ilkka Example"))   # vouched
        msg = ch.get(self.p, rec["message"])
        self.assertEqual((msg["author"]["name"], msg["text"]), ("codex", "2 failures in test_cart"))
        status, again = self.door("/i/v1/asks/answer", {"project": self.p.pid, "ask": a1["id"], "answer": "x"}, tok)
        self.assertEqual(status, 409, again)                                 # settled: no second answer
        self.assertEqual(ask_inbox.listed(self.factory)[0]["answered"], 1)

    def test_FR_XAG2_AC_5_out_of_scope_revoked_and_expired_tokens_are_refused_with_why(self):
        got = self.inbox()
        tok = got["token"]
        other = self.put(to="claude-code")
        theirs = self.put(project=self.q)
        status, out = self.door("/i/v1/asks/answer", {"project": self.p.pid, "ask": other["id"], "answer": "x"}, tok)
        self.assertEqual(status, 403)
        self.assertIn("asked of claude-code", out["error"])
        status, out = self.door("/i/v1/asks/answer", {"project": self.q.pid, "ask": theirs["id"], "answer": "x"}, tok)
        self.assertEqual(status, 403)
        self.assertIn("outside this inbox token's projects", out["error"])
        status, _ = self.door("/i/v1/asks", {}, "xq_" + "A" * 43)
        self.assertIn(status, (401, 403))
        ask_inbox.revoke(self.factory, got["id"], **IT)
        status, _ = self.door("/i/v1/asks", {}, tok)
        self.assertIn(status, (401, 403))
        late = self.inbox(days=1)["token"]
        self.clock.advance(days=2)
        status, _ = self.door("/i/v1/asks", {}, late)
        self.assertIn(status, (401, 403))


class InboxSurfacesTest(InboxCase):
    def test_FR_XAG2_AC_6_the_cockpit_routes_issue_list_revoke_and_serve_the_poller_signed(self):
        status, out, _ = self.call("POST", "/api/asks/inbox", {"agent": "codex", "place": "build-box",
                                                               "projects": [self.p.pid], **IT})
        self.assertEqual(status, 200, out)
        self.assertTrue(out["token"].startswith("xq_"))
        status, listed, _ = self.call("GET", "/api/asks/inbox")
        self.assertEqual(status, 200)
        self.assertEqual(listed["tokens"][0]["id"], out["id"])
        self.assertIn("platform-wide", listed["scope"])
        self.assertNotIn(out["token"], json.dumps(listed))
        status, refused, _ = self.call("POST", "/api/asks/inbox", {"agent": "codex", "place": "build-box",
                                                                   "person": "factory", "persona": "it"})
        self.assertEqual(status, 403, refused)
        status, gone, _ = self.call("POST", f"/api/asks/inbox/{out['id']}/revoke", IT)
        self.assertEqual((status, gone["state"]), (200, "revoked"))
        status, poller, _ = self.call("GET", "/api/asks/poller")
        self.assertEqual(status, 200)
        self.assertIn("def round_once", poller["text"])

    def test_FR_XAG2_AC_7_the_command_line_and_ask_rihma_do_the_same(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["--home", str(self.factory.home), "agent-delivery", "inbox-issue", "--agent", "codex",
                         "--place", "build-box", "--project", self.p.pid, "--person", "Ilkka Example",
                         "--persona", "it"])
        self.assertEqual(code, 0, buf.getvalue())
        self.assertIn("xq_", buf.getvalue())
        got = ask_inbox_chat.answer(self.factory, "deliver asks to codex on build-box automatically", self.p, "it")
        self.assertEqual(got["by"], "rule")
        args = got["propose"][0]["args"]
        self.assertEqual((args["op"], args["agent"], args["place"], args["projects"]),
                         ("issue_ask_inbox", "codex", "build-box", [self.p.pid]))
        self.assertEqual(args["call"]["path"], "/api/asks/inbox")
        self.assertEqual(got["navigate"]["route"], f"#/p/{self.p.pid}/agents")
        listed = ask_inbox_chat.answer(self.factory, "which agents fetch their asks?", self.p, "it")
        self.assertIn("codex on build-box", listed["answer"])
        self.assertIn("platform-wide", listed["answer"])
        self.assertIn("codex on build-box",
                      ask_inbox_chat.answer(self.factory, "which machines get asks automatically?", self.p, "it")[
                          "answer"])
        a1 = self.put()
        why_has = ask_inbox_chat.answer(self.factory, f"why hasn't codex on build-box answered {a1['id']}?", self.p,
                                        "it")
        self.assertIn("has never fetched yet", why_has["answer"])
        tid = ask_inbox.listed(self.factory)[0]["id"]
        rv = ask_inbox_chat.answer(self.factory, f"revoke inbox token {tid}", self.p, "it")
        self.assertEqual(rv["propose"][0]["args"]["call"]["path"], f"/api/asks/inbox/{tid}/revoke")
        ask_inbox.revoke(self.factory, tid, **IT)
        why_none = ask_inbox_chat.answer(self.factory, f"why hasn't codex on build-box answered {a1['id']}?", self.p,
                                         "it")
        self.assertIn("no inbox token", why_none["answer"])
        self.assertEqual(why_none["propose"][0]["args"]["op"], "issue_ask_inbox")
        whose = ask_inbox_chat.answer(self.factory, "deliver asks to codex on build-box automatically", self.p,
                                      "operations")
        self.assertEqual(whose["propose"], [])
        self.assertIn("machines list's to give", whose["answer"])
        nowhere = ask_inbox_chat.answer(self.factory, "deliver asks to codex on far-box automatically", self.p, "it")
        self.assertIn("machines list", nowhere["answer"])
        # normal ask creation must not be stolen by ask_inbox_chat
        self.assertIsNone(ask_inbox_chat.answer(
            self.factory, "send an ask to codex on build-box: check the failing build", self.p, "it"))
        self.assertIsNone(ask_inbox_chat.answer(
            self.factory, "send an ask to codex on build-box: check why it runs automatically", self.p, "it"))
        from kernel import assistant

        normal = assistant.ask(self.factory, "send an ask to codex on build-box: check the failing build",
                               project_id=self.p.pid, persona="it")
        self.assertNotIn("ask_inbox", normal.get("matches") or [])
        self.assertNotIn("issue_ask_inbox", [p["args"].get("op") for p in normal.get("propose") or []])
        via_asks = assistant.ask(self.factory, "ask codex on build-box to check the failing build",
                                 project_id=self.p.pid, persona="it")
        self.assertEqual([p.get("action") for p in via_asks.get("propose") or []], ["ask_put"])


if __name__ == "__main__":
    unittest.main()
