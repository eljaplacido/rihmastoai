"""Insights per persona (FR-INS2; the owner's FB-0017, FB-0022 and FB-0014 for Insights, Home and Projects).

Each persona's lens answers its questions from the records, each answer with its impact and the one action that
moves the needle most; Now vs should is the scorecard's aggregate across the areas, never Insights' own verdict;
what a game runs (its multiplayer server, its environments, whether each part is checked) and what its tester should
play-test, with the play-test recorded signed in the ledger and never in the project's folder; security as Health
judges it; Ask Rihma's answers; and the routes. A small game adopted from a local repository (no network, no model).
"""

import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import insights_lens_fixture as fx  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import fixes, insights_chat, insights_facts, insights_infra, insights_lens, insights_playtest  # noqa: E402
from kernel import itops, scorecard  # noqa: E402
from kernel.insights_playtest import PlaytestRefused  # noqa: E402

AINO = "Aino Example"


def itops_enabled(project):
    """The checks on for a project (kernel/checks/store.py)."""
    from kernel.checks import store

    return store.enabled(project)


def folder_hash(root: Path) -> str:
    """Every file under ``root`` (but git's own folder) and its bytes, as one digest."""
    h = hashlib.sha256()
    for f in sorted(p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts):
        h.update(str(f.relative_to(root)).encode())
        h.update(f.read_bytes())
    return h.hexdigest()


class Base(FactoryTestCase):
    def setUp(self):
        super().setUp()
        fx.clear()
        self.addCleanup(fx.clear)
        self.game = fx.game(self)
        self.plain = fx.plain(self)


class LensTest(Base):
    def test_FR_INS2_AC_1_every_lens_answers_its_questions_with_impact_rows_and_an_action(self):
        for persona in ("business_owner", "developer", "it", "end_user", "ai_architect", "product_owner", "operations"):
            for project in (None, self.game, self.plain):
                m = insights_lens.lens(self.factory, persona, project)
                self.assertEqual(m["lens"], insights_lens.lens_of(persona))
                self.assertTrue(3 <= len(m["questions"]) <= 5, (persona, m["questions"]))
                for q in m["questions"]:
                    self.assertTrue(q["answer"].strip(), q)
                    self.assertIn(q["state"], scorecard.STATES, q)
                    self.assertNotIn("Could not be read", q["answer"], (persona, q))
                    for r in q["rows"]:
                        self.assertTrue(r["href"] and r["href"].startswith("#/"), (persona, q["id"], r))
        bo = {q["id"]: q for q in insights_lens.lens(self.factory, "business_owner")["questions"]}
        self.assertEqual(bo["needle"]["action"]["kind"], "fix")                      # the one action, applied by Rihma
        self.assertIn(bo["needle"]["action"]["fix"]["id"], {f["id"] for f in insights_lens.Ctx(self.factory, None,
                                                                                               "x").fixes})
        risk = bo["risk"]
        self.assertIn(fx.TITLE, [r["label"] for r in risk["rows"]])
        self.assertTrue(risk["impact"])

    def test_FR_INS2_AC_1_missing_records_say_so_with_the_fix_never_a_zero(self):
        dev = {q["id"]: q for q in insights_lens.lens(self.factory, "developer", self.plain)["questions"]}
        self.assertEqual(dev["churn"]["state"], "not_measured")
        self.assertIn("not read", dev["churn"]["answer"])
        tester = {q["id"]: q for q in insights_lens.lens(self.factory, "end_user", self.plain)["questions"]}
        self.assertIn("map where the project states its behaviours", tester["play"]["answer"])
        sec = {q["id"]: q for q in insights_lens.lens(self.factory, "it", self.plain)["questions"]}["security"]
        self.assertEqual(sec["state"], "not_measured")
        self.assertNotIn(" 0 ", f" {sec['answer']} ")


class NowVsShouldTest(Base):
    def test_FR_INS2_AC_2_now_vs_should_is_the_areas_own_aggregate_with_insights_two_columns(self):
        m = insights_lens.lens(self.factory, "it")
        grid = scorecard.grid(self.factory, persona="it")
        self.assertEqual([c["key"] for c in m["grid"]["columns"]], [c["key"] for c in grid["columns"]])
        self.assertEqual({r["project"]: r["cells"] for r in m["grid"]["rows"]},
                         {r["project"]: r["cells"] for r in grid["rows"]})             # the same verdicts, not a second
        self.assertIn("insights", [c["key"] for c in grid["columns"]])
        self.assertTrue(m["grid"]["columns"][0]["focus"])                              # the lens's columns first
        own = scorecard.grid(self.factory, area="insights", project=self.game.pid)
        self.assertEqual([c["key"] for c in own["columns"]], ["infra", "playtest"])
        cells = own["rows"][0]["cells"]
        self.assertEqual(cells["infra"]["state"], "look")                              # a finding inside a part
        self.assertEqual(cells["infra"]["fix"], "insights.infra.types")
        self.assertEqual(cells["playtest"]["state"], "gap")                            # never play-tested
        plain = scorecard.grid(self.factory, area="insights", project=self.plain.pid)["rows"][0]["cells"]
        self.assertEqual(list(plain), ["infra"])                                       # not a game: no play-test
        self.assertEqual(plain["infra"]["state"], "na")
        areas = {a["area"]: a for a in m["areas"]}
        self.assertEqual(areas["insights"]["href"], "#/insights")
        self.assertEqual(sum(areas["insights"]["counts"].values()), 2)
        # by perspective across the projects, the lens's first; the area aggregate above stays as By area
        self.assertEqual([c["key"] for c in m["matrix"]["columns"]][:2], ["infra", "cicd"])
        self.assertEqual({r["label"] for r in m["matrix"]["rows"]}, {fx.TITLE, fx.PLAIN})


class InfraTest(Base):
    def test_FR_INS2_AC_3_what_a_game_runs_is_read_from_its_files_and_said_checked_or_not(self):
        r = insights_infra.read(self.game)
        kinds = {c["kind"]: c for c in r["components"]}
        self.assertEqual(set(kinds), {"cloud", "database", "multiplayer", "network"})
        self.assertEqual(kinds["cloud"]["environments"], ["dev", "prod", "test"])
        self.assertEqual(kinds["cloud"]["provider"], "Google Cloud")
        self.assertIn("Nakama", kinds["multiplayer"]["label"])
        self.assertEqual(kinds["multiplayer"]["findings"][0]["title"], "Container runs as root")
        self.assertEqual(r["examples"], ["main: demo/output/app/Dockerfile"])          # not where it runs
        self.assertTrue(all(c["checked"]["state"] == "unchecked" for c in r["components"]))
        self.assertEqual(r["implied"], ["database", "web_service"])
        self.assertIn("no_address", [c["id"] for c in r["concerns"]])
        self.assertIn("nowhere", insights_infra.read(self.plain)["said"].replace("no code folder", "nowhere"))

    def test_FR_INS2_AC_3_the_fixes_build_the_it_set_from_what_it_runs_then_turn_its_checks_on(self):
        found = {f.id: f for f in fixes.collect(self.factory)[0] if f.area == "insights"}
        types = found["insights.infra.types"]
        self.assertEqual(types.op, "set_it_types")
        self.assertEqual(types.args_for(self.game.pid)["types"], ["database", "game", "web_service"])
        self.assertIn(fx.TITLE, types.evidence["said"])

        def run(op, pid, args, person, persona):
            p = self.factory.project(pid)
            if op == "set_it_types":
                return itops.set_types(p, args["types"], person=person, persona=persona)
            return itops.apply(p, person=person, persona=persona, only=args.get("only"))

        out = fixes.apply(self.factory, ["insights.infra.types"], person=AINO, persona="it", run=run)
        self.assertEqual(len(out["applied"]), 1, out)
        fx.clear()
        found = {f.id: f for f in fixes.collect(self.factory)[0] if f.area == "insights"}
        self.assertEqual(list(found), ["insights.infra.checks"])                       # the next step, now offered
        fixes.apply(self.factory, ["insights.infra.checks"], person=AINO, persona="it", run=run)
        fx.clear()
        server = {c["kind"]: c for c in insights_infra.read(self.game)["components"]}["multiplayer"]
        self.assertEqual(server["checked"]["state"], "unchecked")      # turned on, never run: it watches nothing yet
        self.assertIn("app", server["checked"]["on"])
        self.assertTrue(any("have not measured yet" in c["said"] for c in insights_infra.read(self.game)["concerns"]))
        key = next(k for k, e in itops_enabled(self.game).items() if (e.get("kind") or k.split(":")[0]) == "app")
        self.game.write("checks/results.json", {key: [{"at": "2026-11-21T10:00:00Z", "verdict": "passed",
                                                       "summary": "the server answered"}]})
        fx.clear()
        server = {c["kind"]: c for c in insights_infra.read(self.game)["components"]}["multiplayer"]
        self.assertEqual((server["checked"]["state"], server["checked"]["by"]), ("checked", ["app"]))

    def test_FR_INS2_AC_3_security_is_healths_judgement_of_what_is_real(self):
        s = insights_facts.security(self.game)
        self.assertTrue(s["measured"])
        self.assertIn("Health's rule", s["source"])
        self.assertEqual((s["tally"]["noise"], s["tally"]["real"], s["tally"]["look"]), (1, 0, 0))   # a test fixture
        self.assertEqual(s["other"][0]["title"], "Container runs as root")
        self.assertFalse(insights_facts.security(self.plain)["measured"])


class PlaytestTest(Base):
    def test_FR_INS2_AC_4_the_play_test_map_puts_what_changed_with_open_issues_first(self):
        v = insights_playtest.view(self.game)
        self.assertTrue(v["game"])
        self.assertEqual([r["key"] for r in v["rows"]][0], "ford")
        ford = v["rows"][0]
        self.assertEqual((ford["changed"], ford["open"], ford["laws"], ford["state"]), (1, 1, 2, "test"))
        self.assertEqual({r["key"]: r["state"] for r in v["rows"][1:]}, {"carts": "never", "sea": "never"})
        self.assertEqual(v["unmapped"]["items"][0]["id"], "r2.menu")                     # never guessed
        self.assertEqual(v["open"], 2)
        self.assertIn("not verified", v["build"]["said"])
        self.assertIn("Play-test ford first", v["said"])
        plain = insights_playtest.view(self.plain)
        self.assertEqual(plain["rows"], [])
        self.assertIn("map where", plain["said"])

    def test_FR_INS2_AC_4_a_play_test_is_recorded_signed_in_the_ledger_never_in_the_folder(self):
        repo = self.tmp / "harbour-quest"
        before = folder_hash(repo)
        with self.assertRaises(PlaytestRefused):
            insights_playtest.record(self.game, subsystem="ford", verdict="passed", person="assistant",
                                     persona="end_user")
        with self.assertRaises(PlaytestRefused):
            insights_playtest.record(self.game, subsystem="ford", verdict="passed", person=AINO, persona="it")
        with self.assertRaises(PlaytestRefused):
            insights_playtest.record(self.game, subsystem="nowhere", verdict="passed", person=AINO,
                                     persona="end_user")
        out = insights_playtest.record(self.game, subsystem="ford", verdict="failed", person=AINO,
                                       persona="end_user", notes="followers stuck at the gate")
        self.assertIn("failed in play", out["said"])
        rec = self.game.ledger().of_kind("playtest_recorded")[-1]["event"]["payload"]
        self.assertEqual((rec["subsystem"], rec["verdict"], rec["person"]), ("ford", "failed", AINO))
        ford = next(r for r in insights_playtest.view(self.game)["rows"] if r["key"] == "ford")
        self.assertEqual((ford["changed"], ford["state"]), (0, "test"))                 # failed in play: play it again
        self.assertIn("failed in play", ford["why"])
        cell = scorecard.grid(self.factory, area="insights", project=self.game.pid)["rows"][0]["cells"]["playtest"]
        self.assertEqual(cell["state"], "look")
        insights_playtest.record(self.game, subsystem="ford", verdict="passed", person=AINO, persona="end_user")
        ford = next(r for r in insights_playtest.view(self.game)["rows"] if r["key"] == "ford")
        self.assertEqual((ford["changed"], ford["state"]), (0, "ok"))                   # passed since it changed
        self.assertEqual(folder_hash(repo), before)


class ChatTest(Base):
    def ask(self, q, project=None, persona="end_user"):
        return insights_chat.answer(self.factory, q, project, persona)

    def test_FR_INS2_AC_5_ask_rihma_answers_lenses_play_tests_infrastructure_and_set_up(self):
        out = self.ask("What should I play-test today?", self.game)
        self.assertIn("ford", out["answer"])
        self.assertEqual(out["navigate"]["route"], f"#/p/{self.game.pid}/insights?lens=end_user")
        part = self.ask("What should I play-test in ford, and what should I check?", self.game)
        self.assertIn("Two followers keep up", part["answer"])
        rec = self.ask("I played the ford: the followers got stuck at the gate", self.game)
        act = rec["propose"][0]
        self.assertEqual((act["args"]["op"], act["args"]["subsystem"], act["args"]["verdict"]),
                         ("record_playtest", "ford", "failed"))
        infra = self.ask(f"What infrastructure does {fx.TITLE} run?", None, "it")
        self.assertIn("Nakama", infra["answer"])
        self.assertEqual(infra["propose"][0]["args"]["fixes"], ["insights.infra.types"])
        setup = self.ask("Set it up for me", self.game, "it")
        self.assertEqual(setup["propose"][0]["args"]["op"], "apply_fixes")
        self.assertEqual(setup["propose"][0]["args"]["projects"], [self.game.pid])
        lens = self.ask("What does the tester see?", self.game, "business_owner")
        self.assertTrue(lens["answer"].startswith("Tester's view of " + fx.TITLE))
        stand = self.ask("How do my projects stand now against what they should be?", None, "business_owner")
        self.assertIn("Business owner's view of every project", stand["answer"])
        self.assertIsNone(self.ask("Where is this running?", self.game))                # Destinations' question
        self.assertEqual(insights_chat.persona_in("what does it see for IT?", "x"), "it")
        self.assertEqual(insights_chat.persona_in("is it fine?", "x"), "x")             # "it" the pronoun


class ReviewTest(Base):
    """What the adversarial review of the branch found on a copy of a real home, each kept fixed."""

    def test_FR_INS2_AC_5_every_cards_own_ask_rihma_line_is_answered_by_rule_with_its_action(self):
        for persona in ("business_owner", "developer", "it", "end_user", "ai_architect"):
            for project in (None, self.game, self.plain):
                for q in insights_lens.lens(self.factory, persona, project)["questions"]:
                    title = f" ({project.meta.get('title')})" if project is not None else ""
                    if q["id"] != "play":                  # what to play-test has its own, richer answer
                        self.assertEqual(insights_chat.card_of(q["ask"] + title), q["id"], (persona, q["ask"]))
                    out = insights_chat.answer(self.factory, q["ask"] + title, project, persona)
                    self.assertEqual((out["by"], out["matches"]), ("rule", ["insights_lens"]), (persona, q["ask"]))
                    self.assertTrue(out["answer"].startswith(q["answer"][:40]), (persona, q["id"], out["answer"]))
                    if q["action"] and q["action"]["kind"] in ("fix", "link"):
                        self.assertTrue(out["propose"], (persona, q["id"]))

    def test_FR_INS2_AC_5_the_owners_plain_words_reach_the_right_lens_and_card(self):
        it = insights_chat.answer(self.factory, f"What does the IT person see for {fx.TITLE}?", None, "business_owner")
        self.assertTrue(it["answer"].startswith("IT and admin's view of " + fx.TITLE), it["answer"][:80])
        read = self.game.read("native_read.json")
        read["requirements"].append({"ref": "look.sky", "title": "The sky darkens at dusk", "statement": "The sky "
                                     "darkens at dusk", "tests": [], "path": "data/laws/look.json", "line": 1})
        self.game.write("native_read.json", read)                   # a part named like the asking words
        fx.clear()
        play = insights_chat.answer(self.factory, "What should my tester look at here?", self.game, "business_owner")
        self.assertTrue(play["answer"].startswith("Play-test ford first"), play["answer"][:80])
        worst = insights_chat.answer(self.factory, "Which project is in the worst shape?", None, "business_owner")
        self.assertEqual(worst["navigate"]["route"], "#/insights?lens=business_owner")
        self.assertIn(fx.TITLE, worst["answer"])

    def test_FR_INS2_AC_1_a_card_that_shows_a_problem_always_offers_a_way_to_act(self):
        for persona in ("business_owner", "developer", "it", "end_user", "ai_architect"):
            for project in (None, self.game, self.plain):
                for q in insights_lens.lens(self.factory, persona, project)["questions"]:
                    if q["state"] in ("failing", "look", "not_measured", "gap", "unavailable"):
                        self.assertTrue(q["action"], (persona, project and project.pid, q["id"], q["answer"]))
                        if q["action"]["kind"] == "link":
                            self.assertTrue(q["action"]["href"].startswith("#/"), q["action"])
        dev = {q["id"]: q for q in insights_lens.lens(self.factory, "developer", self.plain)["questions"]}
        if dev["churn"]["action"]["kind"] != "fix":     # no fix of Rihma's: it never promises one
            self.assertNotIn("one confirmation", dev["churn"]["answer"])

    def test_FR_INS2_AC_4_a_test_run_that_failed_for_a_setup_cause_is_not_a_red_build(self):
        by = {"person": AINO, "persona": "developer"}
        self.game.write("checks.json", {"enabled": {"tests": {"kind": "tests", "by": by}}})
        run = {"at": "2026-11-21T10:00:00Z", "verdict": "failed", "summary": "pytest: exit 2"}
        self.game.write("checks/results.json", {"tests": [run | {"cause": "tests_wrong_folder"}]})
        fx.clear()
        build = insights_playtest.view(self.game)["build"]
        self.assertEqual(build["tests"], "not_measured")
        self.assertIn("Tests run from the wrong folder", build["said"])
        tester = {q["id"]: q for q in insights_lens.lens(self.factory, "end_user", self.game)["questions"]}
        self.assertEqual(tester["build"]["state"], "not_measured")                     # as Health says, not failing
        self.game.write("checks/results.json", {"tests": [run | {"cause": "tests_failing"}]})
        fx.clear()
        self.assertEqual(insights_playtest.view(self.game)["build"]["tests"], "failed")

    def test_FR_INS2_AC_2_the_line_counts_projects_only_not_rihmastos_own_records(self):
        m = insights_lens.lens(self.factory, "business_owner")
        projects = [r for r in m["grid"]["rows"] if not r["own"]]
        self.assertTrue(m["line"].startswith(f"{len(projects)} project"), m["line"])
        risk = {q["id"]: q for q in m["questions"]}["risk"]
        self.assertTrue(risk["impact"].startswith(f"{len(projects)} project"), risk["impact"])
        needle = {q["id"]: q for q in m["questions"]}["needle"]
        self.assertNotRegex(needle["impact"], r"\bP[123]\b")                      # plain words, no code

    def test_FR_INS2_AC_3_a_placeholder_line_is_quoted_with_any_key_on_it_masked(self):
        line = 'TODO deploy: token = "ghp_' + "a1B2c3D4" * 5 + '"'
        tree = type("Tree", (), {"text": lambda self, rel: line})()
        stub = insights_infra._stub(tree, ["deploy.yml"])
        self.assertIsNotNone(stub)
        self.assertNotIn("a1B2c3D4a1B2c3D4", stub["text"])
        self.assertIn("TODO deploy", stub["text"])


class RoutesTest(CockpitTestCase):
    def test_FR_INS2_AC_5_the_routes_serve_the_lens_the_map_its_signed_record_and_what_it_runs(self):
        fx.clear()
        self.addCleanup(fx.clear)
        g = fx.game(self)
        status, out, _ = self.call("GET", f"/api/insights/lens?persona=end_user&project={g.pid}")
        self.assertEqual(status, 200, out)
        self.assertEqual([q["id"] for q in out["questions"]], ["play", "open_issues", "build"])
        self.assertEqual(self.call("GET", "/api/insights/lens?persona=wizard")[0], 400)
        status, out, _ = self.call("GET", f"/api/projects/{g.pid}/playtest")
        self.assertEqual((status, out["rows"][0]["key"]), (200, "ford"))
        status, out, _ = self.call("GET", f"/api/projects/{g.pid}/infra")
        self.assertEqual(status, 200, out)
        self.assertIn("multiplayer", [c["kind"] for c in out["components"]])
        status, out, _ = self.call("POST", f"/api/projects/{g.pid}/playtest",
                                   {"subsystem": "ford", "verdict": "passed", "person": "assistant",
                                    "persona": "end_user"})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("POST", f"/api/projects/{g.pid}/playtest",
                                   {"subsystem": "ford", "verdict": "passed", "person": AINO, "persona": "it"})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("POST", f"/api/projects/{g.pid}/playtest",
                                   {"subsystem": "ford", "verdict": "passed", "notes": "the gate opens",
                                    "person": AINO, "persona": "end_user"})
        self.assertEqual(status, 200, out)
        self.assertEqual(out["playtest"]["played"], 1)


if __name__ == "__main__":
    unittest.main()
