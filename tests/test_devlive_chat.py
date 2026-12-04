"""FR-DEV3-AC-7: Ask Rihma answers about development on every machine by rule, from the same views as the page, with
Take me there; reads run without approval and writes are proposals signed with the persona their route needs.
"What am I in the middle of?" with no machine stays work in progress's; Start here gives the step by rule."""

from __future__ import annotations

import datetime as dt
import sys
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from devlive_fakes import REMOTE_CWD, Down, ProbeHere, event, machine, remote_home  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import (  # noqa: E402
    assistant,
    devlive,
    devlive_chat,
    devlive_contract,
    devlive_reading,
    devlive_remote,
    devlive_store,
    devlive_tokens,
    machine_ssh,
    start_here,
    wip,
)


def stamp(minutes_ago: float) -> str:
    return (dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def op_of(p: dict) -> str | None:
    return (p.get("args") or {}).get("op") if p.get("action") == "act" else None


class ChatTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        devlive.clear_cache()
        self.p = self.new(title="Shop")
        machine(self.factory)
        self.home = remote_home(self.tmp / "remote", pending_tool=True)

    def ask(self, q: str, persona: str = "developer", pid: str | None = None) -> dict:
        return assistant.ask(self.factory, q, persona=persona, project_id=pid or self.p.pid)

    def counts(self) -> dict:
        return {p.pid: len(p.ledger().records()) for p in self.factory.projects()}

    def test_FR_DEV3_AC_7_reads_answer_by_rule_with_take_me_there(self):
        before = self.counts()
        got = self.ask("Who is working right now?")
        self.assertEqual(got["by"], "rule")
        self.assertEqual(got["navigate"]["route"], f"#/p/{self.p.pid}/devlive")
        self.assertIn("build-server", got["answer"])                                # not read, said
        self.assertTrue(any(p["action"] == "open" for p in got["propose"]))
        # why can't you see build-server: the reason, the fix and a proposal for whom may
        got = self.ask("Why can't you see build-server?", persona="it")
        self.assertIn("build-server", got["answer"])
        self.assertIn("turn on reading", got["answer"].lower())
        self.assertTrue(any(op_of(p) == "dev_reading_set" for p in got["propose"]), got["propose"])
        # read build-server now: a read, run now, no proposal, the verdict said
        devlive_reading.set_reading(self.factory, "build-server", on=True, person="Aino", persona="it")
        before = self.counts()
        real, here = machine_ssh.run_remote, ProbeHere(self.home)
        with mock.patch.object(machine_ssh, "run_remote", lambda *a, **kw: real(*a, **dict(kw, runner=here))):
            got = self.ask("Read build-server now")
        self.assertEqual(len(here.calls), 1)                                          # run now, over the fake ssh
        self.assertIn("build-server", got["answer"])
        self.assertEqual(got["navigate"]["control"], "devlive_pull")
        self.assertFalse([p for p in got["propose"] if p.get("action") == "act"])
        self.assertEqual(self.counts(), before)                                       # reads record nothing
        # what is happening on build-server: the sessions read there, with the waiting agent offered an ask
        devlive.clear_cache()
        got = self.ask("What is happening on build-server?")
        self.assertIn("build-server", got["answer"])
        self.assertIn("active", got["answer"])
        # did the tests pass on build-server
        got = self.ask("Did the tests pass on build-server?")
        self.assertEqual(got["navigate"]["route"], f"#/p/{self.p.pid}/devlive")
        # how does any tool report to Rihmasto
        got = self.ask("How can any tool report to Rihmasto from another machine?")
        self.assertIn("/i/v1/events", got["answer"])
        self.assertIn("OpenTelemetry", got["answer"])
        # "what am I in the middle of?" with no machine named stays work in progress's
        mid = devlive_chat.answer(self.factory, "What am I in the middle of?", self.p, "developer")
        self.assertIsNone(mid)

    def test_FR_DEV3_AC_7_writes_are_proposals_signed_with_the_persona_their_route_needs(self):
        before = self.counts()
        for q, op in (("Turn on reading on build-server", "dev_reading_set"),
                      ("Set up the relay on build-server", "dev_token_issue"),
                      ("Revoke relay token DR-a1b2c3", "dev_token_revoke"),
                      ("Forget the development reading of build-server", "dev_reading_forget"),
                      (f"{REMOTE_CWD} on build-server is {self.p.pid}", "dev_folder_map")):
            got = devlive_chat.answer(self.factory, q, self.p, "it")
            ops = [op_of(p) for p in got["propose"]]
            self.assertIn(op, ops, q)
            prop = next(p for p in got["propose"] if op_of(p) == op)
            self.assertEqual(prop["persona"], "it", q)                              # signed by whom may
            refused = devlive_chat.answer(self.factory, q, self.p, "business_owner")
            if op != "dev_folder_map":
                self.assertFalse([p for p in refused["propose"] if op_of(p) == op], q)
                self.assertTrue([p for p in refused["propose"] if p.get("action") == "say"], q)
        self.assertEqual(self.counts(), before)                                       # nothing done until confirmed

    def test_FR_DEV3_AC_7_a_confirmed_revoke_from_ask_rihma_revokes_the_token(self):
        for typed in (str.lower, str.upper):                     # as listed (DR-8846c7), and as someone types it
            got = devlive_tokens.issue(self.factory, machine="build-server", projects=[self.p.pid], person="Aino",
                                       persona="it")
            said = devlive_chat.answer(self.factory, f"Revoke relay token {typed(got['id'])}", self.p, "it")
            prop = next(p for p in said["propose"] if op_of(p) == "dev_token_revoke")
            self.assertEqual(prop["args"]["id"], got["id"])
            # confirmed: the route's own call with the proposal's body, signed with its persona
            done = devlive_tokens.revoke(self.factory, prop["args"]["id"], person="Aino", persona=prop["persona"])
            self.assertEqual(done["state"], "revoked")
            listed = {r["id"]: r["state"] for r in devlive_tokens.listed(self.factory)}
            self.assertEqual(listed[got["id"]], "revoked")

    def test_FR_DEV3_AC_7_a_waiting_agent_and_a_large_work_in_progress_elsewhere_are_offered_an_ask(self):
        devlive_reading.map_folder(self.p, machine="build-server", path=REMOTE_CWD, person="Aino", persona="it")
        wire = [event(stamp(3), session="s-wait", harness="opencode"),
                event(stamp(1), "session.waiting", session="s-wait", harness="opencode"),
                event(stamp(1), "git.state", session=None, harness="git",
                      git={"branch": "feat/cart", "changed": {"modified": wip.LARGE + 5, "total": wip.LARGE + 5}})]
        recs = [devlive_contract.normalise(e, machine="build-server", person="Aino", source="relay", now=time.time())
                for e in wire]
        devlive_store.add(self.factory, "build-server", [{k: v for k, v in r.items() if k != "dropped"} | {
            "scope": [self.p.pid]} for r in recs], now=time.time())
        devlive.clear_cache()
        before = self.counts()
        got = self.ask("What is happening on build-server?")
        asks = [p for p in got["propose"] if p.get("action") == "ask_put"]
        waiting = next(p for p in asks if p["args"]["to"] == "opencode")
        self.assertEqual((waiting["project"], waiting["args"]["machine"]), (self.p.pid, "build-server"))
        self.assertIn("waiting on a person", waiting["args"]["text"])
        commit = next(p for p in asks if p["args"]["to"] == "coding-agent")
        self.assertEqual((commit["project"], commit["args"]["machine"]), (self.p.pid, "build-server"))
        self.assertIn("Commit what is ready on feat/cart", commit["args"]["text"])
        got = self.ask("What is uncommitted on build-server?")
        self.assertTrue([p for p in got["propose"] if p.get("action") == "ask_put" and
                         "Commit what is ready" in p["args"]["text"]], got["propose"])
        got = self.ask("Who is working right now?")
        self.assertTrue([p for p in got["propose"] if p.get("action") == "ask_put" and
                         p["args"]["to"] == "opencode"], got["propose"])
        self.assertEqual(self.counts(), before)                                       # proposals: nothing sent yet

    def test_FR_DEV3_AC_7_start_here_gives_the_development_step_by_rule(self):
        self.p.write("adopted.json", {"source": "x", "source_kind": "url",
                                      "origin": "dev@build-server.example.com:~/src/shop"})
        __import__("kernel.project_origin", fromlist=["clear_cache"]).clear_cache()
        steps, _ = start_here.steps(self.p, "developer")
        ids = [s.get("id") for s in steps]
        self.assertIn("devlive_reading", ids, steps)
        step = next(s for s in steps if s.get("id") == "devlive_reading")
        self.assertEqual(step["control"], "devlive_reading")
        self.assertIn("build-server", step["label"])
        # a machine that does not answer: the verdict and its fix, never zero
        devlive_reading.set_reading(self.factory, "build-server", on=True, person="Aino", persona="it")
        devlive_remote.pull(self.factory, "build-server", runner=Down(b"Connection timed out"), force=True)
        devlive.clear_cache()
        got = devlive_chat.answer(self.factory, "Why can't you see build-server?", self.p, "developer")
        self.assertIn("does not answer", got["answer"])
        self.assertNotIn(" 0 ", got["answer"])
