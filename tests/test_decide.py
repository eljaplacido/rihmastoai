"""What waits on a decision, by cause and by how long, Rihma's proposals settled in one batch, and batches on Jobs
(FR-DEC1; the owner's FB-0014 for Inbox, Decide what matters, Triage and Jobs).

Generic fixtures only (tests/decide_fakes.py): a project with a change, a stuck task, a low-risk and a medium-risk
agent action and an ask put to a developer; a second project with nothing waiting; a third adopted from a repository
never read for alignment.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from decide_fakes import running_batch, waiting  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import action_gate, batch_jobs, decide_apply, decide_chat, decide_item, decide_queue  # noqa: E402
from kernel import decide_score  # noqa: E402
from kernel import progress as kprogress  # noqa: E402
from kernel import scorecard  # noqa: E402
from kernel.canon import Canon, DecisionRefused  # noqa: E402
from kernel.learn import factory_project  # noqa: E402
from kernel.people import PERSONAS  # noqa: E402

PERSON = "Aino Virtanen"


def every(_pid: str) -> tuple[str, ...]:
    return PERSONAS


def sign_any(pid: str, deciders: list[str]) -> str:
    return deciders[0] if deciders else "developer"


class DecideTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Equipment loans")
        self.ids = waiting(self.p)
        self.quiet = self.new(title="Room bookings")
        self.adopted = self.new(title="Adopted desk")
        self.adopted.write("project.json", {**self.adopted.meta, "source_kind": "adopted"})
        self.clock.advance(hours=6)

    def mine(self, q, ref, pid=None):
        return next(i for i in q["items"] if i["ref"] == ref and i["project"] == (pid or self.p.pid))

    def test_FR_DEC1_AC_1_every_source_waits_by_cause_blocking_first_with_its_age_and_rihmas_proposal(self):
        q = decide_queue.queue(self.factory, persona=None, holding_of=every)
        causes = [g["cause"] for g in q["groups"]]
        self.assertLess(causes.index("escalation"), causes.index("change"))       # what holds work up first
        self.assertLess(causes.index("agent_action"), causes.index("ask"))
        esc = self.mine(q, self.ids["escalation"])
        self.assertEqual((esc["blocking"], esc["proposal"], esc["wait_h"], esc["tone"]), (True, None, 6.0, "warning"))
        self.assertIn("never assumes", esc["stays"])
        change = self.mine(q, self.ids["change"])
        self.assertEqual(change["proposal"]["verdict"], "defer")
        low, high = self.mine(q, self.ids["low"]), self.mine(q, self.ids["high"])
        self.assertEqual((low["proposal"]["verdict"], high["proposal"]), ("approve", None))
        self.assertIn("high risk", high["stays"])   # judged from its words: a migration
        ask = self.mine(q, self.ids["ask"])
        self.assertEqual((ask["cause"], ask["proposal"]), ("ask", None))
        # every project has its row, the quiet one too; the adopted one never read is missing, with its fix
        rows = {s["project"]: s for s in q["projects"]}
        self.assertEqual(rows[self.quiet.pid]["oldest_said"], "nothing waits")
        self.assertEqual(rows[self.adopted.pid]["repo_state"], "unread")
        self.assertEqual([m["fix"] for m in q["missing"] if m["project"] == self.adopted.pid], ["decide.align_scan"])
        self.assertGreaterEqual(q["stats"]["over_target"], 5)
        self.assertIn("block", q["said"])
        # through one persona's lens, what it may not decide is not proposed to it
        lens = decide_queue.queue(self.factory, self.p, persona="it", holding_of=lambda pid: ("it",))
        self.assertFalse(self.mine(lens, self.ids["change"])["yours"])
        self.assertNotIn(f"{self.p.pid}|{self.ids['change']}", lens["proposal"]["keys"])

    def test_FR_DEC1_AC_2_a_row_opens_its_record_file_and_trail(self):
        d = decide_item.item(self.factory, self.p, self.ids["low"], holding=PERSONAS)
        self.assertEqual((d["file"], d["record"]["id"], d["cause"]["key"]), ("action_approvals.json", self.ids["low"],
                                                                               "agent_action"))
        self.assertTrue(any(s["kind"] == "action_approval_requested" for s in d["trail"]))
        card = decide_item.item(self.factory, self.p, self.ids["change"], holding=PERSONAS)
        self.assertEqual(card["file"], f"canon/inbox/{self.ids['change']}.json")
        with self.assertRaises(KeyError):
            decide_item.item(self.factory, self.p, "C-9999")

    def test_FR_DEC1_AC_3_rihmas_proposals_are_settled_in_one_signed_batch_each_where_it_lives(self):
        with self.assertRaises(DecisionRefused):
            decide_apply.apply(self.factory, person="factory", persona="developer", sign=sign_any)
        rep = kprogress.Reporter("decide", "Settling")
        keys = [f"{self.p.pid}|{self.ids['change']}", f"{self.p.pid}|{self.ids['low']}",
                f"{self.p.pid}|{self.ids['escalation']}"]
        out = decide_apply.apply(self.factory, person=PERSON, persona="product_owner", sign=sign_any, keys=keys,
                                 progress=rep)
        self.assertEqual(sorted(a["ref"] for a in out["applied"]), sorted([self.ids["change"], self.ids["low"]]))
        self.assertEqual([(x["ref"], x["why"]) for x in out["left"]], [(self.ids["escalation"], decide_apply.NOT_OFFERED)])
        self.assertEqual(Canon(self.p).get_card(self.ids["change"])["state"], "decided")
        self.assertEqual(action_gate.get(self.p, self.ids["low"])["decision"]["person"], PERSON)
        self.assertEqual(Canon(self.p).get_card(self.ids["escalation"])["state"], "open")   # what blocks stays
        mine = self.p.ledger().of_kind("decisions_applied")[-1]["event"]["payload"]
        self.assertEqual((mine["batch"], mine["person"]), (out["batch"], PERSON))
        batch = factory_project(self.factory).ledger().of_kind("decisions_applied")[-1]["event"]["payload"]
        self.assertEqual(batch["applied"], [a["key"] for a in out["applied"]])
        self.assertTrue(self.p.ledger().of_kind("triage_assumed"))
        seen = rep.since(0)
        self.assertEqual((seen["state"], seen["steps_done"], seen["steps_total"]), ("done", 2, 2))
        self.assertEqual(rep.links[f"{self.p.pid}|{self.ids['low']}"], f"#/p/{self.p.pid}/loop")
        # an item the person may not decide is left, said, and the rest goes on
        Canon(self.p).card("change", "Another change")
        refuse = lambda pid, deciders: (_ for _ in ()).throw(DecisionRefused("you may not decide it here"))  # noqa: E731
        again = decide_apply.apply(self.factory, person=PERSON, persona="it", sign=refuse, project=self.p.pid)
        self.assertEqual((again["applied"], again["left"][0]["why"]), ([], "you may not decide it here"))
        with self.assertRaises(ValueError):           # an item no longer proposed is never applied
            decide_apply.apply(self.factory, person=PERSON, persona="it", sign=sign_any, keys=[keys[0]])

    def test_FR_DEC1_AC_3_rihmastos_own_items_make_one_batch_record_and_the_next_batch_its_own_id(self):
        """Review 2026-12-01: a batch with Rihmasto's own card wrote two records under one id on its ledger (the
        project's and the batch's), so Jobs listed the batch twice and the next one skipped a number."""
        own = factory_project(self.factory)
        cid = Canon(own).card("change", "A default check every new project carries")["id"]
        first = decide_apply.apply(self.factory, person=PERSON, persona="product_owner", sign=sign_any,
                                   keys=[f"{own.pid}|{cid}", f"{self.p.pid}|{self.ids['change']}"])
        self.assertEqual(len(first["applied"]), 2)
        records = own.ledger().of_kind("decisions_applied")
        self.assertEqual([r["event"]["payload"]["batch"] for r in records], [first["batch"]])
        self.assertEqual([(p["batch"], p["decisions"]) for p in batch_jobs.past(self.factory)], [(first["batch"], 2)])
        Canon(self.p).card("change", "Another change")
        second = decide_apply.apply(self.factory, person=PERSON, persona="product_owner", sign=sign_any,
                                    project=self.p.pid)
        self.assertEqual(int(second["batch"][-4:]), int(first["batch"][-4:]) + 1)
        self.assertEqual(decide_queue.queue(self.factory, own)["projects"][0]["href"], f"#/p/{own.pid}/inbox")

    def test_FR_DEC1_AC_1_what_stays_with_the_person_is_said_only_when_something_blocks(self):
        quiet = decide_queue.queue(self.factory, self.quiet)
        self.assertNotIn("blocking ones", quiet["said"])
        Canon(self.quiet).card("change", "Rename the booking form")
        one = decide_queue.queue(self.factory, self.quiet)
        self.assertIn("Rihma can settle 1", one["said"])
        self.assertNotIn("blocking ones", one["said"])
        self.assertIn("the blocking ones stay with you", decide_queue.queue(self.factory, self.p)["said"])
        cell = decide_score.cells(self.quiet)["settle"]
        self.assertNotIn("blocking", cell.why)

    def test_FR_DEC1_AC_1_viewing_everything_each_row_names_the_persona_that_signs_it(self):
        """Review 2026-12-01: viewing everything, a row said "you would sign as Developer" while the batch signed it
        as the persona the person acts as; ``?as=`` names it."""
        from cockpit.decide_routes import DecideRoutes
        from kernel import access as kaccess

        class Routes(DecideRoutes):
            def __init__(self, factory):
                self.factory, self.access, self.identity = factory, kaccess.load(factory), None
                self._project = factory.project

        routes = Routes(self.factory)
        _, q = routes.get_decide({"project": self.p.pid, "persona": "*", "as": "business_owner"})
        self.assertEqual(self.mine(q, self.ids["escalation"])["decide_as"], "business_owner")   # a developer's first
        _, d = routes.get_decide_item({"project": self.p.pid, "ref": self.ids["escalation"], "persona": "*",
                                       "as": "business_owner"})
        self.assertEqual(d["item"]["decide_as"], "business_owner")

    def test_FR_DEC1_AC_4_the_scorecard_has_a_row_per_project_and_the_area_offers_its_fixes(self):
        grid = scorecard.grid(self.factory, area="decide")
        rows = {r["project"]: r for r in grid["rows"]}
        self.assertIn(self.quiet.pid, rows)
        here = rows[self.p.pid]["cells"]
        self.assertEqual((here["blocking"]["state"], here["settle"]["state"], here["settle"]["fix"]),
                         ("failing", "suggested", decide_score.FIX_PROPOSALS))
        self.assertEqual(rows[self.quiet.pid]["cells"]["waiting"]["state"], "ok")
        self.assertEqual(rows[self.adopted.pid]["cells"]["repo"]["state"], "not_measured")
        self.assertEqual(rows[self.p.pid]["cells"]["repo"]["state"], "na")
        found = {f.id: f for f in decide_score.provide(self.factory)}
        self.assertEqual(found[decide_score.FIX_ALIGN].projects, [self.adopted.pid])
        prop = found[decide_score.FIX_PROPOSALS]
        self.assertEqual(prop.op, "apply_decisions")
        self.assertIn(f"{self.p.pid}|{self.ids['change']}", prop.args[self.p.pid]["keys"])
        for i in range(5):                             # agent actions pile up: a balanced rule is suggested
            action_gate.request_approval(self.p, agent="claude-code", action=f"edit notes {i}", risk="medium",
                                         operator="Dev Person", persona="developer")
        self.assertIn(decide_score.FIX_RULE, {f.id for f in decide_score.provide(self.factory, self.p)})

    def test_FR_DEC1_AC_5_batches_show_item_by_item_and_a_running_one_stops_between_items(self):
        rep, bid = running_batch(self.factory)
        self.addCleanup(rep.finish, "done")
        live = {b["id"]: b for b in batch_jobs.live(self.factory)}
        b = live[bid]
        self.assertEqual((b["state"], b["may_stop"], [i["state"] for i in b["items"]]), ("running", True,
                                                                                         ["running", "waiting"]))
        out = batch_jobs.cancel(self.factory, bid, person=PERSON, persona="developer")
        self.assertTrue(out["cancel_asked"])
        with self.assertRaises(kprogress.Cancelled):
            rep.start("p|C-0002")
        rep.finish("cancelled")
        with self.assertRaises(ValueError):
            batch_jobs.cancel(self.factory, bid, person=PERSON, persona="developer")
        self.assertEqual(factory_project(self.factory).ledger().of_kind("batch_cancel_asked")[-1]["event"]["payload"]
                         ["person"], PERSON)
        decide_apply.apply(self.factory, person=PERSON, persona="product_owner", sign=sign_any, project=self.p.pid)
        past = batch_jobs.past(self.factory)
        self.assertEqual((past[0]["kind"], past[0]["person"]), ("decide", PERSON))
        self.assertTrue(past[0]["record"].startswith("L-"))

    def test_FR_DEC1_AC_5_a_home_lists_and_stops_only_its_own_batches(self):
        import tempfile
        from kernel.store import Factory

        with tempfile.TemporaryDirectory() as other_home:
            other = Factory(Path(other_home))
            rep, bid = running_batch(other)
            self.addCleanup(rep.finish, "done")
            self.assertIn(bid, {b["id"] for b in batch_jobs.live(other)})
            self.assertNotIn(bid, {b["id"] for b in batch_jobs.live(self.factory)})
            with self.assertRaises(KeyError):
                batch_jobs.cancel(self.factory, bid, person=PERSON, persona="developer")

    def test_FR_DEC1_AC_6_ask_rihma_answers_what_waits_settles_rules_and_batches_by_rule(self):
        out = decide_chat.answer(self.factory, "Which decisions wait on me, and for how long?", self.p, "product_owner",
                                 PERSONAS)
        self.assertEqual((out["by"], out["navigate"]["route"]), ("rule", f"#/p/{self.p.pid}/triage"))
        self.assertIn("Longest waiting", out["answer"])
        self.assertEqual(out["propose"][0]["args"]["op"], "apply_decisions")
        settle = decide_chat.answer(self.factory, "settle what you can", None, "product_owner", PERSONAS)
        self.assertIn("I can settle", settle["answer"])
        rules = decide_chat.answer(self.factory, "which standing rules are in force?", None, "it")
        self.assertIn("only audit and trace", rules["answer"])
        batch = decide_chat.answer(self.factory, "what is the running batch doing?", None, "developer")
        self.assertEqual(batch["navigate"]["route"], "#/jobs")
        self.assertIsNone(decide_chat.answer(self.factory, "I have 50 decisions: what blocks work? assume the rest",
                                             self.p, "developer"))   # the decision triage's own question

    def test_FR_DEC1_AC_6_stop_the_batch_and_which_decisions_rihma_can_take_are_answered_by_rule_in_plain_words(self):
        """Review 2026-12-01: "stop the batch" and "which decisions can you take for me" fell through to the map,
        and the settle answer said "defer convention" and "accept current"."""
        rep, bid = running_batch(self.factory)
        self.addCleanup(rep.finish, "done")
        stop = decide_chat.answer(self.factory, "stop the batch", None, "developer")
        self.assertEqual((stop["by"], stop["propose"][0]["args"]["op"]), ("rule", "cancel_batch"))
        self.assertEqual(stop["propose"][0]["args"]["batch"], bid)
        take = decide_chat.answer(self.factory, "Which decisions can you take for me and which need me?", self.p,
                                  "product_owner", PERSONAS)
        self.assertEqual((take["by"], take["propose"][0]["args"]["op"]), ("rule", "apply_decisions"))
        self.assertIn("deferred until they matter", take["answer"])
        self.assertIn(f"stay with you: Equipment loans {self.ids['escalation']}", take["answer"])


if __name__ == "__main__":
    unittest.main()
