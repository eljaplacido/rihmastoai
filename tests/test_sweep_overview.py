"""What the project pages say agrees with the records (FR-SWO1).

A sweep of a real home found Start here naming a failed rule by what should hold, and findings nobody needed to act on;
no step for tests that ran from the wrong folder; "Nothing needs you right now" beside an ask waiting on you; an
archived project opened as live; Rihmasto itself showing its Overview for every view; raw ids in the Jobs filter;
module ids and broken sentences; commits counted once per area; three counts of live and of what waits; and an
assessment said to take seconds. Every fixture here is invented.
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

from kernel import fixes as kfixes  # noqa: E402
from kernel import start_here  # noqa: E402
from kernel.canon import Canon  # noqa: E402

STATIC = Path(__file__).resolve().parent.parent / "cockpit" / "static"
PERSON = "Ida Example"


def adopted(factory, title="Harbour", **meta):
    p = factory.new_project(title, source_kind="adopted", maturity=meta.pop("maturity", "demo"))
    p.write("adopted.json", {"intent": meta.get("intent", "improve"), "source": "C:/invented/harbour"})
    p.update_meta(**{"intent": "improve", **meta})
    return p


CHECKS = [
    {"id": "F-1", "key": "cicd.pipeline", "title": "A CI pipeline is defined", "summary": "no pipeline definition found",
     "verdict": "failed", "severity": "high", "perspective": "cicd"},
    {"id": "F-2", "key": "maintenance.pinning", "title": "Dependencies are pinned", "summary": "3 unpinned declarations",
     "verdict": "failed", "severity": "medium", "perspective": "maintenance"},
    {"id": "F-3", "key": "security.RT-JS-EVAL:app.js:1", "title": "Code evaluated from a string", "summary": "eval()",
     "verdict": "failed", "severity": "high", "perspective": "security"},
]


def assessed(project, act_ids, gaps=None):
    """The record on disk (what Start here read before) and the view's headline (what it reads now)."""
    project.write("assessments/AS-1.json", {"id": "AS-1", "checks": CHECKS})
    view = {"latest": {"id": "AS-1", "checks": CHECKS}, "headline": {"act_ids": act_ids, "gaps": gaps}}
    return mock.patch.multiple("kernel.assess_cards", view=lambda p: view), \
        mock.patch("kernel.assess.history", lambda p: [{"id": "AS-1"}])


def runner_fix(pid):
    return kfixes.Fix(id="health.tests.runner", area="health", kind="use_project_runner",
                      title="Run the tests the way the project itself does", op="map_runner", projects=[pid],
                      args={pid: {"command": "python -m pytest -q", "roots": [{"cwd": "agent",
                                                                               "command": "python -m pytest -q"}]}},
                      priority="P2", cause="tests_wrong_folder",
                      evidence={"said": "the tests ran from the project's top folder and no test ran"})


class StartHereFindingsTest(FactoryTestCase):
    def test_FR_SWO1_AC_1_start_here_lists_what_the_assessment_says_to_act_on_in_words_of_what_fails(self):
        p = adopted(self.factory)
        a, b = assessed(p, ["F-1", "F-3"])
        with a, b:
            step = next(s for s in start_here.steps(p)[0] if s["id"] == "findings")
        self.assertIn("no pipeline definition found", step["why"])
        self.assertNotIn("A CI pipeline is defined", json.dumps(step))
        self.assertEqual([f["id"] for f in step["findings"]], ["F-1", "F-3"])
        self.assertEqual(step["findings"][1]["title"], "Code evaluated from a string")   # the red team names it
        self.assertNotIn("F-2", [f["id"] for f in step["findings"]])                      # not worth acting on

    def test_FR_SWO1_AC_1_nothing_to_act_on_is_no_findings_step(self):
        p = adopted(self.factory)
        a, b = assessed(p, [])
        with a, b:
            ids = [s["id"] for s in start_here.steps(p)[0]]
        self.assertNotIn("findings", ids)
        a, b = assessed(p, [], gaps="Gaps to close: the tests are not measured by Rihmasto yet.")
        with a, b:
            step = next(s for s in start_here.steps(p)[0] if s["id"] == "findings")
        self.assertEqual(step["label"], "Close the assessment's gaps")


class HealthLeadTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = adopted(self.factory)
        patcher = mock.patch("kernel.health_fixes.provide", lambda f, p=None: [runner_fix(self.p.pid)])
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_FR_SWO1_AC_2_a_health_fix_that_keeps_the_tests_from_running_leads_start_here_and_what_next(self):
        from kernel.persona_guide import guide

        first = start_here.steps(self.p)[0][0]
        self.assertEqual((first["id"], first["label"], first["control"]),
                         ("health_fix", "Run the tests the way the project itself does", "fixes_apply"))
        self.assertIn("wrong folder", first["why"])
        self.assertEqual(first["fix"]["projects"], [self.p.pid])
        from kernel.start_here_lead import lead

        board = lead(self.p, {"title": "Start T-001", "why": "ready", "idle": False, "action": {}})
        self.assertEqual((board["title"], board["action"]["control"]),
                         ("Run the tests the way the project itself does", "fixes_apply"))
        g = guide(self.p, "developer")
        self.assertIn("you can Run the tests the way the project itself does, first", g["answer"])
        self.assertEqual(g["navigate"], {"route": f"#/p/{self.p.pid}/overview", "control": "fixes_apply"})

    def test_FR_SWO1_AC_2_asked_to_fix_or_run_the_tests_rihma_offers_the_project_own_way(self):
        from kernel.assistant_work import tests_answer
        from kernel.copilot import rule_plan

        titles = [s["title"] for s in rule_plan(self.factory, self.p, "fix the tests")["steps"]]
        self.assertIn("Run the tests the way the project itself does", titles)
        self.assertNotIn("Run its tests as a Health check", titles)
        said = tests_answer(self.p)["answer"]
        self.assertIn("`python -m pytest -q` in agent", said)
        self.assertIn("did not run the way its own automatic checks run them", said)

    def test_FR_SWO1_AC_2_asked_to_run_the_tests_in_ask_rihma_the_fix_is_proposed_not_a_run_that_fails_the_same(self):
        from kernel.assistant import ask
        from kernel.checks.store import enable

        enable(self.p, "tests", person="Tess", persona="developer")
        out = ask(self.factory, "run the tests", persona="developer", project_id=self.p.pid)
        ops = [(x.get("args") or {}).get("op") for x in out.get("propose") or []]
        self.assertEqual(ops, ["apply_fixes"])                       # the ask rule (FR-ASK1) and Health's fix agree
        self.assertEqual(out["propose"][0]["args"]["fixes"], ["health.tests.runner"])
        self.assertIn("`python -m pytest -q` in agent", out["answer"])


class WaitingPanelTest(unittest.TestCase):
    def test_FR_SWO1_AC_3_waiting_on_you_reads_what_decide_reads(self):
        project_js = (STATIC / "project.js").read_text(encoding="utf-8")
        waiting = (STATIC / "waiting.js").read_text(encoding="utf-8")
        self.assertNotIn("function waitingPanel", project_js)
        self.assertIn('import { waitingPanel } from "./waiting.js"', project_js)
        self.assertIn('"/api/decide?project="', waiting)
        self.assertIn("i.yours", waiting)

    def test_FR_SWO1_AC_3_proposals_from_its_own_plans_are_counted_as_decide_counts_them(self):
        waiting = (STATIC / "waiting.js").read_text(encoding="utf-8")
        self.assertIn("const plans = (q.stats || {}).repo || 0;", waiting)     # each proposal, not each row of them
        self.assertNotIn('i.source === "repo").length', waiting)


class ArchivedTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        from kernel.project_archive import archive

        self.holder = adopted(self.factory, title="Harbour")
        self.p = adopted(self.factory, title="Harbour run 2")
        archive(self.factory, self.p.pid, person=PERSON, persona="developer", reason="one Harbour project now")
        self.p = self.factory.project(self.p.pid)

    def test_FR_SWO1_AC_4_an_archived_project_says_so_and_offers_only_its_restoring(self):
        from kernel.next_step import next_step
        from kernel.status import now

        nx = next_step(self.p)
        self.assertEqual((nx["state"], [a["id"] for a in nx["actions"]]), ("archived", ["restore"]))
        with mock.patch("kernel.checks.store.enabled", lambda p: {"tests"}):
            panel = start_here.panel(self.p)
        self.assertEqual([s["id"] for s in panel["steps"]], ["restore"])
        self.assertEqual(panel["meanwhile"]["rows"], [])                 # its checks do not run: it is not listed
        self.assertNotIn("run on their schedule", panel["said"])
        self.assertEqual(panel["archived"]["holders"][0]["id"], self.holder.pid)
        self.assertEqual(now(self.p)["state"], "archived")

    def test_FR_SWO1_AC_4_no_fix_is_offered_and_ask_rihma_says_it_is_archived(self):
        from kernel.assistant_chain import first

        kfixes.register("test_area", lambda f, p=None: [kfixes.Fix(id="test.one", area="test_area", kind="x",
                                                                    title="Do a thing", op="scan_project",
                                                                    projects=[self.p.pid])])
        self.addCleanup(kfixes.unregister, "test_area")
        self.assertEqual(kfixes.collect(self.factory, self.p)[0], [])
        for q in ("what should I do next here?", "is this archived?", "status?"):
            out = first(self.factory, q, self.p, "developer", "overview")
            self.assertIn("is archived", out["answer"], q)
            self.assertIn("Its work is now in Harbour.", out["answer"])

    def test_FR_SWO1_AC_4_a_reading_question_is_answered_as_on_any_project(self):
        from kernel import archived_state

        for q in ("where is its spec?", "why does the parser fail?", "help me read the README"):
            self.assertIsNone(archived_state.answer(self.factory, q, self.p, "developer"), q)
        for q in ("what should I do next?", "mikä on tilanne?", "scan this project"):
            self.assertIsNotNone(archived_state.answer(self.factory, q, self.p, "developer"), q)

    def test_FR_SWO1_AC_4_the_board_briefing_of_an_archived_project_is_restoring_it(self):
        from kernel.devbrief import briefing

        nxt = briefing(self.p, person=PERSON, persona="developer")["next"]
        self.assertEqual((nxt["title"], nxt["action"]["control"]), ("Restore it (Projects, Archived)", "restore_project"))
        self.assertIn("is archived", nxt["why"])

    def test_FR_SWO1_AC_4_what_it_understood_offers_no_correction_or_mapping(self):
        js = (STATIC / "project.js").read_text(encoding="utf-8")
        self.assertIn('p.meta.archived ? null : h("div", { class: "btns" }, button("Correct or add to it"', js)
        self.assertIn("p.meta.archived ? null : fold);", js)
        self.assertIn('d.archived ? null : button("Correct it"', (STATIC / "starthere.js").read_text(encoding="utf-8"))

    def test_FR_SWO1_AC_4_the_header_says_archived_first_and_offers_no_refused_write(self):
        head = (STATIC / "project.js").read_text(encoding="utf-8")
        self.assertIn("archivedBanner(p)", head)
        self.assertIn("meta.archived ? null : [bringInButton(p), channelPanelButton(p), pauseControls(p), advanceButton(p)]",
                      head)
        self.assertIn("if (isArchived(pid)) return null;", (STATIC / "projectstatus.js").read_text(encoding="utf-8"))


class FactoryItselfTest(FactoryTestCase):
    def test_FR_SWO1_AC_5_rihmasto_itself_waits_for_its_proposals_never_for_material(self):
        from kernel.assistant_status import status_answer
        from kernel.learn import factory_project
        from kernel.next_step import next_step

        fp = factory_project(self.factory)
        self.assertEqual(next_step(fp)["state"], "ready")
        self.assertNotIn("material", status_answer(fp)["answer"])
        Canon(fp).card("change", "A default check for every new project")
        nx = next_step(fp)
        self.assertEqual(nx["state"], "decisions")
        self.assertIn("proposals to change Rihmasto itself", nx["waits_for"])

    def test_FR_SWO1_AC_5_rihmasto_itself_counts_its_decisions_as_decide_does(self):
        from kernel.assistant_status import status_answer
        from kernel.learn import factory_project
        from kernel.status import now

        fp = factory_project(self.factory)
        Canon(fp).card("change", "A default check for every new project")
        Canon(fp).card("concept", "A new need", payload={"title": "A new need", "profile": "web_app"})
        self.assertTrue(now(fp)["line"].startswith("2 decision(s) waiting"))
        said = status_answer(fp)["answer"]
        self.assertNotIn("1 decision(s)", said)
        self.assertIn("2 decision(s) on proposals to change Rihmasto itself", said)

    def test_FR_SWO1_AC_5_a_view_rihmasto_itself_lacks_says_so_and_where_its_platform_page_is(self):
        js = (STATIC / "factoryviews.js").read_text(encoding="utf-8")
        self.assertIn("is a project's view: Rihmasto itself has Overview, Inbox and Ledger", js)
        self.assertIn('board: "projects", checks: "health_all"', js)
        self.assertIn("factoryViewNote(r.view, view)", (STATIC / "project.js").read_text(encoding="utf-8"))


class JobsFilterTest(unittest.TestCase):
    def test_FR_SWO1_AC_6_the_jobs_filter_names_archived_and_removed_projects(self):
        js = (STATIC / "project.js").read_text(encoding="utf-8")
        self.assertIn('api("GET", "/api/archived-projects")', js)
        self.assertIn('" (archived)"', js)
        self.assertIn('pid + " (removed)"', js)


class WordingTest(FactoryTestCase):
    def test_FR_SWO1_AC_7_set_up_says_what_a_feature_does_never_a_module_id(self):
        from kernel import project_setup

        p = adopted(self.factory)
        with mock.patch("kernel.copilot_catalog.has", lambda m: True):
            items = project_setup.checklist(self.factory, p.pid)["items"]
        said = " ".join(i["why"] for i in items)
        self.assertNotIn("kernel.", said)
        self.assertNotIn("open the project to set it up", said)

    def test_FR_SWO1_AC_7_a_scanned_project_has_its_activity_measured(self):
        from kernel import adopted_state

        p = adopted(self.factory)
        self.assertFalse(adopted_state.state(p)["activity"]["measured"])
        p.write("scans/SCAN-0001.json", {"at": "2026-11-30T10:00:00Z", "roots": [
            {"label": "engine", "activity": {"here": True, "recent": 4, "unit": "commits"}},
            {"label": "docs", "activity": {"here": True, "recent": 0, "unit": "commits"}}]})
        act = adopted_state.state(p)["activity"]
        self.assertTrue(act["measured"])
        self.assertIn("engine 4 commits", act["line"])

    def test_FR_SWO1_AC_7_activity_from_a_scan_is_dated_by_that_scan(self):
        from kernel import adopted_state

        p = adopted(self.factory)
        p.write("scans/SCAN-0001.json", {"at": "2026-10-02T10:00:00Z", "roots": [
            {"label": "engine", "activity": {"here": True, "recent": 0, "unit": "commits"}}]})
        act = adopted_state.state(p)["activity"]
        self.assertTrue(act["line"].startswith("by the scan of 2026-10-02, "), act["line"])
        self.assertEqual(act["at"], "2026-10-02T10:00:00Z")

    def test_FR_SWO1_AC_7_a_control_is_said_in_a_sentence(self):
        from kernel.control_words import said

        self.assertEqual(said({"label": "Set it up for me", "where": "each project on the Projects page",
                               "does": "applies every fix"}),
                         "Set it up for me is in each project on the Projects page: it applies every fix.")
        self.assertEqual(said({"label": "Real or fixture", "where": "Assessment, a secret",
                               "does": "real or a test fixture, per file"}),
                         "Real or fixture is in the Assessment (a secret): real or a test fixture, per file.")
        self.assertEqual(said({"label": "Agent rules", "where": "Context", "does": "open the rules"}),
                         "Agent rules are in Context: they open the rules.")


class ChurnTest(FactoryTestCase):
    def test_FR_SWO1_AC_8_commits_are_counted_once_however_many_areas_they_touched(self):
        from kernel import insights_facts

        p = adopted(self.factory)
        p.write("areas.json", {"measured": True, "activity": {
            "windows": {"30": [{"area": "engine", "commits": 3, "files": 4}, {"area": "docs", "commits": 2, "files": 2}]},
            "authors": {"30": [{"name": "A", "commits": 3}]}}})
        c = insights_facts.churn(p)
        self.assertEqual((c["commits"], [r["commits"] for r in c["rows"]]), (3, [3, 2]))
        self.assertEqual(insights_facts.distinct_commits({"window_commits": {"30": 7}, "authors": {}}), 7)


class LiveTest(CockpitTestCase):
    def test_FR_SWO1_AC_9_live_is_one_definition_on_home_and_the_square(self):
        from kernel.dashboard import catalogue_state
        from kernel.deliver import in_production

        stock = adopted(self.factory, title="Stock levels service", maturity="production", intent="maintain")
        adopted(self.factory, title="Equipment loans", stage=5)
        self.assertTrue(in_production(stock))
        self.assertEqual(catalogue_state(stock), "in_use")
        sq = self.call("GET", "/api/square")[1]
        k = self.call("GET", "/api/dashboard")[1]["kpis"]
        self.assertEqual((sq["in_production"], [x["project"] for x in sq["production"]], k["in_use"]["value"]),
                         (1, [stock.pid], 1))
        self.assertEqual(sq["corners"]["live"], 1)


class WaitsTest(CockpitTestCase):
    def test_FR_SWO1_AC_10_what_waits_is_counted_once_on_home_and_in_decide(self):
        from kernel.learn import factory_project

        Canon(factory_project(self.factory)).card("change", "A default check for every new project")
        p = self.new()
        Canon(p).card("approval", "Approve the plan")
        dash = self.call("GET", "/api/dashboard?persona=business_owner")[1]["kpis"]["decisions"]["value"]
        decide = self.call("GET", "/api/decide?persona=business_owner")[1]["stats"]["open"]
        self.assertEqual(dash, decide)
        self.assertIn('plural(cards.length, "card")', (STATIC / "people.js").read_text(encoding="utf-8"))

    def test_FR_SWO1_AC_10_home_s_decisions_list_counts_what_its_figure_counts(self):
        from kernel.learn import factory_project

        Canon(factory_project(self.factory)).card("change", "A default check for every new project")
        Canon(self.new()).card("approval", "Approve the plan")
        dash = self.call("GET", "/api/dashboard?persona=business_owner")[1]
        self.assertEqual(len(dash["decisions"]), dash["kpis"]["decisions"]["value"])
        self.assertIn("_factory", {d["project"] for d in dash["decisions"]})

    def test_FR_SWO1_AC_10_home_lists_the_actions_and_assumptions_decide_counts(self):
        from kernel.dashboard import with_queue

        card = {"project": "p1", "card": "C-0001", "kind": "change", "age_hours": 2.0}
        row = {"project": "p1", "project_title": "Harbour", "ref": "A-001", "kind": "assumption", "title": "Loans",
               "deciders": [], "wait_h": None, "blocking": True, "href": "#/p/p1/assumptions/A-001"}
        q = {"items": [row | {"source": "assumption"}, row | {"source": "repo", "ref": "align:look"}],
             "stats": {"open": 2, "oldest_h": 2.0}}
        listed, waits = with_queue([card], q)
        self.assertEqual([x["card"] for x in listed], ["C-0001", "A-001"])
        self.assertEqual((waits["open"], len(listed), listed[1]["href"]), (2, 2, "#/p/p1/assumptions/A-001"))
        self.assertEqual(with_queue([card], None)[1], {"open": 1, "oldest_h": 2.0})

    def test_FR_SWO1_AC_10_runs_with_no_price_and_the_projects_compared_have_one_count(self):
        from kernel import insights_facts, scorecard

        with mock.patch("kernel.insights.read", lambda *a, **k: {"tiles": [
                {"key": "cost", "measured": False, "why": "13 runs had no price (the priced part is 3.06 USD)"}]}), \
                mock.patch("kernel.model_status.unpriced", lambda f, w="30d", pid=None: {"runs": 16}):
            self.assertEqual(insights_facts.usage(self.factory, None)["unpriced"], 16)
        rows = [{"own": False, "tally": {"failing": 1}}, {"own": True, "tally": {}}]
        self.assertTrue(scorecard.line(rows).startswith("1 project and Rihmasto itself:"))


class AssessWordsTest(unittest.TestCase):
    def test_FR_SWO1_AC_11_the_assessment_is_said_honestly(self):
        from kernel.assess_headline import _next
        from kernel.journeys import journey

        self.assertEqual(_next([f"F-{i}" for i in range(62)], 0, 0, None, False)[0]["label"],
                         "Tick the first 5 of 62 by priority")
        self.assertEqual(_next(["F-1", "F-2"], 0, 0, None, False)[0]["label"], "Tick the 2 worth acting on")
        text = json.dumps(journey("brownfield"), default=str)
        self.assertNotIn("By rule it takes seconds", text)
        self.assertIn("a large one a minute or more", text)


if __name__ == "__main__":
    unittest.main()
