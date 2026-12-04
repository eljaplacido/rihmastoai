"""One order for what next and what waits on you (FR-NXT1).

A sweep of a real home found Start here and Ask leading with setup steps while Health said a check failed for real,
operations told "nothing waits on you" with incidents open, a run a confidential project refused shown as Ready with
Advance, a test setup gap with no step anywhere, a plan step pointing at an empty Plan page, the factory's "what
next?" never naming the decisions that block work, a card said twice, "no decision waits" beside proposals the Inbox
counted, every project's grid inside one project's tab, a question put to a persona missing from its Inbox and Review,
and three different counts of what waits. Every fixture here is invented.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import incidents as inc  # noqa: E402
from kernel import start_here  # noqa: E402
from kernel.canon import Canon  # noqa: E402

STATIC = Path(__file__).resolve().parent.parent / "cockpit" / "static"
PERSON = "Ida Example"
AT = "2026-01-01T00:00:00Z"


def adopted(factory, title="Harbour", **meta):
    p = factory.new_project(title, source_kind="adopted", maturity="demo")
    p.write("adopted.json", {"intent": "improve", "source": "C:/invented/harbour"})
    p.update_meta(intent="improve", **meta)
    return p


def checked(project, rows):
    """Health's records for ``rows``: {key: (verdict, summary, cause)}, as kernel/checks/store.py keeps them."""
    project.write("checks.json", {"enabled": {k: {"kind": k, "by": {"person": PERSON, "persona": "developer"}}
                                              for k in rows}})
    project.write("checks/results.json", {k: [{"check": k, "kind": k, "verdict": v, "summary": s, "at": AT,
                                               **({"cause": c} if c else {})}] for k, (v, s, c) in rows.items()})


def refused(project, roles=("builder", "verifier"), where="build"):
    project.log("confidential_refused", {"where": where, "hosted": [{"role": r, "which": "primary", "endpoint": "go"}
                                                                    for r in roles], "guide": "docs/guides/x.md"})


HOSTED = "refused: this project is confidential and the builder role would go to the hosted endpoint 'go'"


class FailuresFirstTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = adopted(self.factory)
        checked(self.p, {"ci": ("failed", "main is red on GitHub", "ci_failing"),
                         "secrets": ("failed", "2 values need a look", "secrets_look")})
        inc.open_incident(self.factory, kind="check_failed", where="check:ci", message="failed", project=self.p.pid)
        self.other = inc.open_incident(self.factory, kind="automation_failed", where="automation:sync",
                                       message="failed", project=self.p.pid)
        patcher = mock.patch("kernel.health_fixes.provide", lambda f, p=None: [])
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_FR_NXT1_AC_1_start_here_leads_with_real_failures_and_incidents_before_setup(self):
        picked = start_here.steps(self.p)[0]
        self.assertEqual([s["id"] for s in picked], ["check:ci", "check:secrets", f"incident:{self.other['id']}"])
        self.assertIn("incident I-", picked[0]["label"])          # the check's own incident is said with it, once
        self.assertEqual(picked[0]["route"], f"#/p/{self.p.pid}/checks?explain=ci")

    def test_FR_NXT1_AC_1_each_persona_hears_the_failures_and_incidents_they_act_on(self):
        from kernel.persona_guide import guide

        dev, it, ops = (guide(self.p, who)["answer"] for who in ("developer", "it", "operations"))
        self.assertIn("CI/CD status: The automatic checks on GitHub are failing", dev)
        self.assertIn("Secret scan: A value that may be a real key", it)
        self.assertNotIn("Secret scan", ops)
        self.assertIn(f"Incident {self.other['id']}", ops)
        self.assertNotIn("nothing waits on you", ops)

    def test_FR_NXT1_AC_1_start_here_read_for_a_persona_holds_only_the_failures_it_acts_on(self):
        from kernel.journey_chat import start_here_next

        owner = start_here_next(self.p, {"complete": False, "done": 1, "total": 9}, "business_owner")
        self.assertNotIn("Secret scan", (owner or {}).get("answer", ""))
        self.assertNotIn("CI/CD status", (owner or {}).get("answer", ""))
        it = start_here_next(self.p, {"complete": False, "done": 1, "total": 9}, "it")
        self.assertIn("Secret scan", it["answer"])
        ops = [s["id"] for s in start_here.steps(self.p, "operations")[0]]
        self.assertNotIn("check:secrets", ops)
        self.assertIn(f"incident:{self.other['id']}", ops)

    def test_FR_NXT1_AC_1_the_persona_guide_names_a_failing_check_as_something_to_look_into(self):
        from kernel.persona_guide import guide

        self.assertIn("you can look into CI/CD status: The automatic checks", guide(self.p, "developer")["answer"])

    def test_FR_NXT1_AC_1_the_board_leads_with_the_failure_even_when_the_assessment_acts(self):
        from kernel.start_here_lead import lead

        step = lead(self.p, {"title": "Start T-001", "why": "ready", "action": {}}, "developer", idle=False)
        self.assertEqual(step["title"], "CI/CD status: The automatic checks on GitHub are failing (incident I-0001)")
        self.assertIn("(before Start T-001)", step["why"])


class RefusedRunTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = adopted(self.factory, confidential=True)
        patcher = mock.patch("kernel.confidential.refusal", lambda roles, routing=None: HOSTED)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_FR_NXT1_AC_2_a_refused_run_is_read_from_the_records_and_never_ready(self):
        from kernel.next_step import next_step
        from kernel.status import now

        self.p.log("change_applied", {"card": "C-0001"})
        refused(self.p)
        nx = next_step(self.p)
        self.assertEqual(nx["state"], "refused")
        self.assertNotIn("advance", [a["id"] for a in nx["actions"]])
        self.assertEqual(nx["actions"][0]["label"],
                         "Route the builder and verifier roles to a local model, then run it again")
        self.assertEqual(now(self.p)["state"], "refused")
        self.assertEqual(start_here.steps(self.p)[0][0]["id"], "set_up_model")

    def test_FR_NXT1_AC_2_a_run_that_went_on_or_a_local_routing_clears_the_refusal(self):
        from kernel.next_step import next_step

        refused(self.p)
        self.p.log("spec_written", {"version": 2})
        self.assertNotEqual(next_step(self.p)["state"], "refused")
        refused(self.p)
        with mock.patch("kernel.confidential.refusal", lambda roles, routing=None: ""):
            self.assertNotEqual(next_step(self.p)["state"], "refused")
        self.p.log("cell_ran", {"task": "T-001"})
        refused(self.p, where="console")                  # the console refused, not the run
        self.assertNotEqual(next_step(self.p)["state"], "refused")

    def test_FR_NXT1_AC_2_a_later_refusal_outside_the_run_leaves_the_run_s_refusal_standing(self):
        from kernel.next_step import next_step

        refused(self.p)
        refused(self.p, where="console")                  # the person opened the console after the run was refused
        self.assertEqual(next_step(self.p)["state"], "refused")

    def test_FR_NXT1_AC_2_why_is_it_stuck_and_advance_it_lead_with_the_refusal_and_its_models_fix(self):
        from kernel.assistant import ask

        self.p.log("change_applied", {"card": "C-0001"})
        refused(self.p)
        models = {"route": "#/models", "control": "models_set"}
        for who in ("developer", "business_owner", "compliance"):
            stuck = ask(self.factory, "why is it stuck?", persona=who, project_id=self.p.pid)
            self.assertTrue(stuck["answer"].startswith("What holds Harbour: its last run was refused"), stuck["answer"])
            self.assertNotIn("Nothing blocks", stuck["answer"])
            self.assertIn("Next: Route the builder and verifier roles to a local model", stuck["answer"])
            self.assertEqual(stuck["navigate"], models, who)
            on = ask(self.factory, "advance it", persona=who, project_id=self.p.pid)
            self.assertTrue(on["answer"].startswith("Harbour cannot advance now: its last run was refused"),
                            on["answer"])
            self.assertIn("Next: Route the builder and verifier roles to a local model, then run it again",
                          on["answer"])
            self.assertEqual(on["navigate"], models, who)

    def test_FR_NXT1_AC_2_the_header_says_refused_and_advance_stays_off(self):
        core = (STATIC / "core.js").read_text(encoding="utf-8")
        project = (STATIC / "project.js").read_text(encoding="utf-8")
        self.assertIn('refused: { tone: "critical", icon: "shield", word: "Refused" }', core)
        self.assertIn("disabled: running || paused || refused", project)


class TestGapTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = adopted(self.factory)
        checked(self.p, {"tests": ("failed", "ModuleNotFoundError: No module named 'harbour_lib'",
                                   "tests_missing_deps")})
        patcher = mock.patch("kernel.health_fixes.provide", lambda f, p=None: [])
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_FR_NXT1_AC_3_tests_that_cannot_run_here_lead_start_here_and_the_board(self):
        from kernel.start_here_lead import lead

        installs = [{"command": "pip install -e \".[dev]\"", "cwd": "agent", "said": "stated in ci.yml:12"}]
        with mock.patch("kernel.test_gap._installs", lambda p: installs):
            first = start_here.steps(self.p)[0][0]
            board = lead(self.p, {"title": "Start T-001", "why": "ready", "action": {}}, "developer", idle=False)
        self.assertEqual((first["id"], first["label"], first["control"]),
                         ("health_fix", "Install the packages its tests need", "console_run"))
        self.assertIn('`pip install -e ".[dev]"` in agent/ (stated in ci.yml:12)', first["why"])
        self.assertEqual(board["title"], "Install the packages its tests need")
        owner = lead(self.p, {"title": "Decide C-0001", "why": "a change", "action": {}}, "business_owner", idle=False)
        self.assertEqual(owner["title"], "Decide C-0001")      # the setup step is the developer's, not ahead of theirs

    def test_FR_NXT1_AC_3_asked_to_run_the_tests_rihma_says_a_run_ends_the_same_way(self):
        from kernel.ask_do import fix_named, run_named

        out = run_named(self.factory, self.p, "developer", ["tests"])
        self.assertTrue(out["answer"].startswith("Install the packages its tests need first."))
        self.assertIn("a run now ends the same way", out["answer"])
        self.assertEqual(out["navigate"]["route"], f"#/p/{self.p.pid}/console")
        self.assertIn("Install the packages", fix_named(self.factory, self.p, "developer", ["tests"], "fix the tests")
                      ["answer"])

    def test_FR_NXT1_AC_3_a_setup_gap_is_never_said_as_a_failed_run(self):
        from kernel import suite_latest

        self.assertIsNone(suite_latest.latest(self.p))
        checked(self.p, {"tests": ("failed", "3 failed, 10 passed", "tests_failing")})
        self.assertEqual(suite_latest.latest(self.p)["verdict"], "failed")

    def test_FR_NXT1_AC_3_the_ci_install_lines_are_read_with_their_closing_quote(self):
        from kernel import runner_ci

        text = "jobs:\n  t:\n    steps:\n      - run: pip install -e \".[dev]\"\n      - run: pytest -q\n"
        self.assertEqual([s["command"] for s in runner_ci.steps(text, runner_ci.is_install)],
                         ['pip install -e ".[dev]"'])
        self.assertEqual([s["command"] for s in runner_ci.steps(text)], ["pytest -q"])


class PlanStepTest(FactoryTestCase):
    def test_FR_NXT1_AC_4_with_no_plan_drafted_the_journey_says_advance_not_open_the_plan(self):
        from kernel import journey_state as js

        p = self.factory.new_project("Loans", source_kind="idea", maturity="demo")
        with mock.patch.dict(js.CHECKS, {"made": lambda s: (True, "made"), "answered": lambda s: (True, "answered")}):
            prog = js.progress(self.factory, "new_idea", project=p)
            plan = next(s for s in prog["steps"] if s["id"] == "plan")
            self.assertEqual(prog["next"], "plan")
            self.assertEqual((plan["button"], plan["action"]["control"]), ("Advance the project", "next_step"))
            self.assertIn("Advance drafts it", plan["not_yet"])
            p.write("spec.json", {"requirements": []})
            with mock.patch("kernel.plan.required", lambda project: True):
                plan = next(s for s in js.progress(self.factory, "new_idea", project=p)["steps"] if s["id"] == "plan")
        self.assertEqual(plan["button"], "Open the plan")
        self.assertIn("press Advance on the Overview to draft it", (STATIC / "words.js").read_text(encoding="utf-8"))


class FactoryNextTest(FactoryTestCase):
    def test_FR_NXT1_AC_5_the_factory_s_what_next_leads_with_what_blocks_work(self):
        from kernel.journey_chat import factory_answer

        p = self.factory.new_project("Loans", source_kind="idea", maturity="demo")
        card = Canon(p).card("escalation", "T-002 did not pass its gate after 3 rounds")
        out = factory_answer(self.factory, persona="product_owner")
        self.assertTrue(out["answer"].startswith(f"1 decision blocks work and waits on you: Loans {card['id']}"))
        self.assertEqual(out["navigate"], {"route": f"#/p/{p.pid}/inbox/{card['id']}", "control": "decide"})
        self.assertFalse(factory_answer(self.factory, persona="it")["answer"].startswith("1 decision"))


class OnceTest(FactoryTestCase):
    def test_FR_NXT1_AC_6_a_card_the_board_step_names_is_said_once(self):
        from kernel import persona_guide

        p = adopted(self.factory)
        card = Canon(p).card("escalation", "T-002 did not pass its gate after 3 rounds")
        board = {"title": f"Decide {card['id']} so T-002 can go on", "why": "waits on a person", "card": card["id"],
                 "action": {"route": f"#/p/{p.pid}/inbox/{card['id']}", "control": "decide"}}
        with mock.patch.object(persona_guide, "_dev_step", lambda project, persona: board), \
                mock.patch("kernel.health_fixes.provide", lambda f, p=None: []):
            out = persona_guide.guide(p, "developer")["answer"]
        self.assertIn(f"Decide {card['id']} so T-002 can go on", out)
        self.assertEqual(out.count(card["id"]), 1, out)


class DecisionsAnswerTest(FactoryTestCase):
    def test_FR_NXT1_AC_7_which_decisions_wait_names_the_repository_proposals_and_offers_to_settle(self):
        from kernel.ask_do_more import open_decisions

        p = adopted(self.factory)
        items = [{"project": p.pid, "project_title": "Harbour", "ref": "align:defer_convention", "source": "repo",
                  "kind": "alignment", "cause": "repo", "title": "Defer convention items: 14 items", "count": 14,
                  "blocking": False, "why": "", "wait_h": 1.0, "wait_said": "1 h", "deciders": ["product_owner"],
                  "href": f"#/p/{p.pid}/align", "proposal": {"verdict": "defer_convention", "said": ""},
                  "yours": True, "key": "k"}]
        q = {"items": items, "proposal": {"count": 14, "keys": ["k"], "projects": [p.pid]},
             "projects": [{"title": "Harbour"}]}
        with mock.patch("kernel.decide_queue.queue", lambda *a, **k: q):
            out = open_decisions(self.factory, p, "product_owner")
        self.assertIn("14 proposals from its own repository wait: Defer convention items: 14 items", out["answer"])
        self.assertIn("Rihma can settle 14 of them", out["answer"])
        self.assertNotIn("no decision waits", out["answer"])
        self.assertEqual(out["propose"][0]["args"]["op"], "apply_decisions")


class GridTest(unittest.TestCase):
    def test_FR_NXT1_AC_8_a_project_s_decide_tab_shows_only_its_own_row(self):
        js = (STATIC / "decidequeue.js").read_text(encoding="utf-8")
        self.assertIn('"/api/scorecard?area=decide" + (pid ? "&project=" + enc(pid) : "")', js)
        self.assertIn("projectGrid(after, o.project || null)", js)
        self.assertIn("Every project in Decide what matters", js)


class AskWaitsTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        from kernel import hitl

        self.p = adopted(self.factory)
        self.ask = hitl.ask(self.p, text="Which port does it serve on?", person=PERSON, persona="product_owner",
                            to_persona="developer")

    def test_FR_NXT1_AC_9_a_question_put_to_you_is_never_hidden_behind_nothing_waits(self):
        from kernel.assistant import ask
        from kernel.next_step import _asked

        inbox = self.call("GET", f"/api/projects/{self.p.pid}/inbox?persona=developer")[1]
        self.assertEqual(inbox["cards"], [])
        self.assertEqual([b["ref"] for b in inbox["waiting"]["beside"]], [self.ask["id"]])
        self.assertIn("No card waits on you as", (STATIC / "project.js").read_text(encoding="utf-8"))
        review = self.call("GET", f"/api/projects/{self.p.pid}/review?persona=developer")[1]
        self.assertIn(self.ask["id"], json.dumps(review))
        out = ask(self.factory, "anything for me?", persona="developer", project_id=self.p.pid)
        self.assertIn(f"Next: answer {self.ask['id']}", out["answer"])
        self.assertEqual(_asked(self.p)[0]["label"], f"A question waits on developer: {self.ask['id']} (not required)")

    def test_FR_NXT1_AC_10_the_badge_the_inbox_and_home_count_what_waits_once(self):
        Canon(self.p).card("change", "Add a loans export")
        every = self.call("GET", "/api/inbox?persona=product_owner")[1]
        decide = self.call("GET", "/api/decide?persona=product_owner")[1]
        self.assertEqual(every["waiting"]["count"], decide["stats"]["yours"])
        self.assertIn("2 decisions wait (1 yours)", decide["said"])     # the strip says what the badge counts
        dev = self.call("GET", "/api/inbox?persona=developer")[1]
        self.assertEqual((dev["count"], dev["waiting"]["count"]), (0, 1))     # no card, one question put to them
        app = (STATIC / "app.js").read_text(encoding="utf-8")
        widgets = (STATIC / "widgets.js").read_text(encoding="utf-8")
        self.assertIn("setWaiting(inbox)", app)
        self.assertIn('" yours (any persona you hold)"', widgets)

    def test_FR_NXT1_AC_10_home_never_shows_a_count_not_read_for_its_lens(self):
        core = (STATIC / "core.js").read_text(encoding="utf-8")
        widgets = (STATIC / "widgets.js").read_text(encoding="utf-8")
        screens = (STATIC / "screens.js").read_text(encoding="utf-8")
        # the badge's count starts at 0 and is read after a page is drawn: Home takes it only once it is read for the
        # lens shown, and the figure follows when it is read
        self.assertIn("const mine = S.inboxCountOf === inboxPersona() ? S.inboxCount : items.filter(waitsOnMe).length",
                      widgets)
        self.assertIn('h("b", { "data-yours": "1" }, String(mine))', widgets)
        self.assertIn("S.inboxCountOf = inboxPersona();", core)
        self.assertIn('document.querySelectorAll("[data-yours]")', core)
        self.assertNotIn("S.inboxCount = ", screens)


if __name__ == "__main__":
    unittest.main()
