"""The Square and its signals (FR-SIG1, FB-0015, FB-0014): where each project's users already talk is found by rule,
Rihma proposes it and collects it on one signed confirmation, what people say is grouped into themes that become
changes, every signal traces to where it came from and to the loop from report to running, and the testers see what
to test in each build.

A small game adopted from a local repository (tests/signal_fixture.py) keeps its players' and testers' reports in a
JSON Lines file with every revision, a playtest note, a website form a host keeps and links to a Telegram group and
a Discord server. Skipped when git is not installed.
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import signal_fixture  # noqa: E402

from kernel import automations, embeds, fixes, incidents, scorecard, signal_adapters, signal_detect  # noqa: E402
from kernel import signal_found, signal_loop, signal_sources, signal_themes, signal_try, signal_view  # noqa: E402
from kernel import signals, signals_chat  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

WHO = {"person": "Aino Example", "persona": "product_owner"}


def tree_of(root: Path) -> dict[str, float]:
    return {str(p): p.stat().st_mtime for p in root.rglob("*") if p.is_file() and ".git" not in p.parts}


class SquareCase(unittest.TestCase):
    def setUp(self) -> None:
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-sig-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.factory = Factory(self.tmp / "home", clock=FixedClock("2026-11-23T12:00:00Z"))
        signal_detect.clear()
        signal_found.forget()
        self.game = signal_fixture.adopted(self)
        self.repo = self.tmp / "sig-repo-lakeside-village"

    def finds(self) -> dict[str, dict]:
        signal_found.forget()
        return {f["key"]: f for f in signal_found.detect(self.factory, self.game)["finds"]}

    def connect(self, key: str) -> dict:
        return signal_sources.connect(self.factory, self.game, key, **WHO)


class DetectTest(SquareCase):
    def test_FR_SIG1_AC_1_rihma_finds_where_users_already_talk_by_rule_and_writes_nothing(self):
        before = tree_of(self.repo)
        f = self.finds()
        reports = f["file:docs/evidence/reports.jsonl"]
        self.assertEqual((reports["family"], reports["how"], reports["count"]), ("testers", "connectable", 3))
        self.assertIn("2 open", reports["said"])            # the latest revision of each report counts, once
        notes = f["playtest:docs/playtests"]
        self.assertEqual((notes["family"], notes["count"]), ("testers", 2))
        self.assertEqual((f["form"]["how"], f["form"]["form"]), ("needs_it", "game-feedback"))
        self.assertTrue(f["form"]["steps"])                 # IT's steps are said, Rihma sets no secret
        self.assertEqual(f["telegram"]["how"], "needs_it")
        self.assertEqual(f["discord"]["how"], "no_connector")
        applies = signal_found.detect(self.factory, self.game)["applies"]
        self.assertTrue(applies["people"] and applies["testers"] and applies["issues"] and applies["chat"])
        self.assertFalse(applies["rihmasto"])
        self.assertEqual(tree_of(self.repo), before)        # the project's folder is never written

    def test_FR_SIG1_AC_1_only_real_incidents_are_signals(self):
        incidents.open_incident(self.factory, kind="product_not_running", where="production", message="down",
                                project=self.game.pid)
        incidents.open_incident(self.factory, kind="check_failed", where="ci", message="no remote",
                                project=self.game.pid, cause="ci_repo_unknown")   # a set-up gap: Health's
        found = self.finds()["incidents"]
        self.assertEqual(found["count"], 1)
        self.assertIn("1 set-up gaps left out", found["said"])


class CollectTest(SquareCase):
    def test_FR_SIG1_AC_2_connecting_is_signed_sets_its_automation_and_reads_people_only(self):
        out = self.connect("file:docs/evidence/reports.jsonl")
        src = out["source"]
        self.assertEqual((src["id"], src["state"], src["by"]["person"]), ("SS-1", "connected", "Aino Example"))
        a = automations.get(self.factory, out["automation"])
        self.assertEqual((a["action"]["kind"], a["action"]["source"], a["trigger"]["kind"]), ("collect", "SS-1", "schedule"))
        self.assertEqual((out["read"]["count"], out["read"]["left_out"]), (3, 1))   # the agent's own find is left out
        kinds = [r["event"]["kind"] for r in self.game.ledger().records()]
        self.assertIn("signal_source_connected", kinds)
        self.assertIn("signal_source_read", kinds)
        recs = signal_themes.records(self.game)
        boat = next(r for r in recs if r["id"] == "r1.boat-sinks")
        self.assertEqual((boat["status"], boat["voice"], boat["path"]), ("fixed", "person", "docs/evidence/reports.jsonl"))
        with self.assertRaises(signal_sources.SignalRefused):           # connected already
            self.connect("file:docs/evidence/reports.jsonl")
        with self.assertRaises(signal_sources.SignalRefused):           # needs IT: said, not faked
            self.connect("form")
        # the automation's own run reads it again, with its owner's rights
        ran = signal_sources.handle(self.factory, a, {"project": self.game.pid}, None)
        self.assertEqual(ran["outcome"], "done")
        stopped = signal_sources.stop(self.factory, self.game, "SS-1", **WHO, reason="enough")
        self.assertEqual(stopped["state"], "stopped")
        self.assertEqual(automations.get(self.factory, out["automation"])["state"], "paused")

    def test_FR_SIG1_AC_3_scorecard_and_fixes_say_now_against_should_and_connect_on_one_signature(self):
        row = scorecard.grid(self.factory, "signals", self.game.pid)["rows"][0]["cells"]
        self.assertEqual((row["testers"]["state"], row["testers"]["fix"]), ("suggested", "signals.collect.records_file"))
        self.assertEqual(row["people"]["state"], "unavailable")          # the form needs IT
        self.assertTrue(row["testers"]["evidence_href"].startswith("#/square?project="))
        found = {f.id: f for f in fixes.collect(self.factory)[0] if f.area == "signals"}
        fix = found["signals.collect.records_file"]
        self.assertEqual((fix.op, fix.priority, fix.args[self.game.pid]["source"]),
                         ("connect_signal_source", "P2", "file:docs/evidence/reports.jsonl"))

        def run(op, pid, args, person, persona):
            self.assertEqual(op, "connect_signal_source")
            return signal_sources.connect(self.factory, self.factory.project(pid), args["source"], person=person,
                                          persona=persona)

        done = fixes.apply(self.factory, ["signals.collect.records_file"], run=run, **WHO)
        self.assertEqual(len(done["applied"]), 1)
        signal_found.forget()
        row = scorecard.grid(self.factory, "signals", self.game.pid)["rows"][0]["cells"]
        self.assertEqual((row["testers"]["state"], row["testers"]["count"]), ("ok", 2))


class ThemesTest(SquareCase):
    def setUp(self) -> None:
        super().setUp()
        self.connect("file:docs/evidence/reports.jsonl")
        self.connect("playtest:docs/playtests")

    def test_FR_SIG1_AC_4_themes_by_area_and_a_theme_becomes_one_change(self):
        themes = {t["key"]: t for t in signal_themes.themes(self.game, self.factory.clock.stamp())}
        boats = themes["area:boats"]
        self.assertEqual((boats["open"], boats["total"], boats["fixed"]), (1, 2, 1))
        nav = themes["area:navigation"]                                   # a note keeps no status: left to act on
        self.assertEqual((nav["open"], nav["no_status"], nav["undecided"]), (0, 1, 1))
        out = signal_themes.to_change(self.factory, self.game, "area:boats", **WHO)
        from kernel.canon import Canon

        card = Canon(self.game).get_card(out["card"])
        self.assertEqual((card["payload"]["theme"], card["payload"]["source"]), ("area:boats", "end_user"))
        self.assertIn("The dock rope floats", card["body"])
        with self.assertRaises(signal_sources.SignalRefused):
            signal_themes.to_change(self.factory, self.game, "area:boats", **WHO)
        sq = signal_view.square(self.factory, self.game.pid)
        steps = {s["id"]: s["count"] for s in sq["flow"]["steps"]}
        self.assertEqual((steps["arrived"], steps["change"]), (5, 1))
        self.assertEqual(sq["volume"]["undated"], 0)
        self.assertEqual(sum(sum(v) for v in sq["volume"]["series"].values()), 5)   # every dated one, 12 weeks

    def test_FR_SIG1_AC_5_every_signal_traces_to_its_source_and_its_loop(self):
        t = signal_view.trace(self.factory, self.game, "SS-1:r1.boat-sinks")
        self.assertEqual(t["record"]["path"], "docs/evidence/reports.jsonl")
        self.assertEqual(t["source"]["id"], "SS-1")
        loop = {s["id"]: s for s in t["loop"]}
        self.assertEqual(loop["fix"]["state"], "ok")
        self.assertIn("the boat floats", loop["fix"]["said"])
        self.assertEqual(loop["shipped"]["state"], "ok")
        self.assertEqual(loop["ci"]["state"], "not_measured")          # said, never assumed
        self.assertEqual(loop["running"]["state"], "not_measured")
        self.assertIn("reached fix commit; next: ci", signal_loop.summary(t["loop"]))
        open_one = signal_view.trace(self.factory, self.game, "SS-1:r3.dock-rope")
        self.assertEqual([s["state"] for s in open_one["loop"]][1], "waiting")
        signal_themes.mark_noise(self.factory, self.game, "SS-1:r3.dock-rope", **WHO, reason="a duplicate")
        self.assertNotIn("SS-1:r3.dock-rope", [r["ref"] for r in signal_themes.records(self.game)])

    def test_FR_SIG1_AC_6_testers_see_what_to_test_in_this_build_and_what_is_known(self):
        v = signal_try.view(self.factory, self.game)
        self.assertEqual(v["build"]["id"], "main")
        tested = [i["id"] for g in v["test_this"] for i in g["items"]]
        self.assertEqual(tested, ["r1.boat-sinks"])                      # fixed in this build's two weeks
        self.assertEqual({r["id"] for r in v["known"]} & {"r2.map-too-dark", "r3.dock-rope"},
                         {"r2.map-too-dark", "r3.dock-rope"})


class ChatAndHeldTest(SquareCase):
    def test_FR_SIG1_AC_7_ask_rihma_answers_where_users_talk_what_they_say_and_what_happened(self):
        a = signals_chat.answer(self.factory, "Where do my users tell me things about Lakeside Village?", None,
                                "product_owner")
        self.assertIn("reports.jsonl", a["answer"])
        self.assertIn("connect_signal_source", [p["args"].get("op") for p in a["propose"]])
        self.connect("file:docs/evidence/reports.jsonl")
        said = signals_chat.answer(self.factory, "What are people saying about Lakeside Village?", None, "product_owner")
        self.assertIn("boats", said["answer"])
        self.assertIn("theme_to_change", [p["args"].get("op") for p in said["propose"]])
        traced = signals_chat.answer(self.factory, "trace SS-1:r1.boat-sinks", self.game, "developer")
        self.assertIn("Fix commit", traced["answer"])
        self.assertIsNone(signals_chat.answer(self.factory, "what happened to my feedback?", None, "developer"))

    def test_FR_SIG1_AC_7_collect_the_feedback_in_a_project_proposes_the_places_rihma_found_first(self):
        from kernel import assistant_chain

        for q in ("collect the user feedback", "gather the players' feedback", "get feedback from users"):
            out = assistant_chain.first(self.factory, q, self.game, "product_owner", None)
            ops = [p["args"].get("op") for p in out["propose"] if p.get("action") == "act"]
            self.assertIn("connect_signal_source", ops, (q, out["answer"]))
            self.assertIn("reports.jsonl", out["answer"], q)
            self.assertIn("create_embed", [p.get("action") for p in out["propose"]], "the website chat stays an option")
        self.assertIsNotNone(signals_chat.WHERE.search("gather the players' feedback"))
        self.assertIsNotNone(signals_chat.WHERE.search("get feedback from users"))
        self.assertIsNone(signals_chat.WHERE.search("get feedback on my pull request"))
        web = self.factory.new_project("Booking site", mode="assume", maturity="demo", profile="web_service")
        none = assistant_chain.first(self.factory, "collect the user feedback", web, "product_owner", None)
        self.assertEqual([p.get("action") for p in none["propose"]], ["create_embed"], none["answer"])
        self.assertIn("chat on your website", none["answer"])
        embeds.create(self.factory, kind="feedback", origins=["https://booking.example"], person=WHO["person"],
                      persona=WHO["persona"], project_id=web.pid)
        signal_found.forget()
        has = assistant_chain.first(self.factory, "collect the user feedback", web, "product_owner", None)
        self.assertNotIn("create_embed", [p.get("action") for p in has["propose"]], has["answer"])  # it has its chat
        self.assertNotIn("One more way", has["answer"])

    def test_FR_SIG1_AC_8_a_held_signal_is_marked_never_deleted_and_an_archived_target_is_said(self):
        s = signals.receive(self.factory, "Test", channel="manual", source="a test")
        with self.assertRaises(ValueError):
            signals.mark(self.factory, s["id"], verdict="noise", person="Aino Example", persona="product_owner")
        out = signals.mark(self.factory, s["id"], verdict="noise", reason="a test", person="Aino Example",
                           persona="product_owner")
        self.assertEqual((out["state"], out["noise"]["why"]), ("rejected", "a test"))
        with self.assertRaises(ValueError):                 # about a project: which one is said, never a 404
            signals.mark(self.factory, s["id"], verdict="project", person="Aino Example", persona="product_owner")
        self.assertEqual(len(signals.signals(self.factory)), 1)
        self.assertTrue(signals.gone(self.factory, {"routed_to": {"project": "gone-0a1b2c"}}))
        self.assertFalse(signals.gone(self.factory, {"routed_to": {"project": self.game.pid}}))

    def test_FR_SIG1_AC_2_a_gh_reader_says_why_it_could_not_read(self):
        f = signal_adapters.RUNNER["gh"]
        signal_adapters.RUNNER["gh"] = lambda argv: (1, "not logged in")
        self.addCleanup(signal_adapters.RUNNER.__setitem__, "gh", f)
        with self.assertRaises(signal_adapters.SourceUnread):
            signal_adapters.github_issues(self.factory, self.game, {"where": "someone/game"})
        signal_adapters.RUNNER["gh"] = lambda argv: (0, '[{"number": 7, "title": "Crash on start", "state": "OPEN", '
                                                    '"createdAt": "2026-11-20T08:00:00Z", "labels": [{"name": "crash"}], '
                                                    '"author": {"login": "a-player"}, "url": "https://example.invalid/7"}]')
        recs, _ = signal_adapters.github_issues(self.factory, self.game, {"where": "someone/game"})
        self.assertEqual((recs[0]["id"], recs[0]["area"], recs[0]["status"], recs[0]["voice"]),
                         ("#7", "crash", "open", "person"))


class ReviewFindingsTest(SquareCase):
    """What the review on a copy of a real home found (2026-12-01), each held by a test."""

    def test_FR_SIG1_AC_1_a_tracker_counts_open_as_its_reader_does_and_an_odd_revision_never_breaks_a_read(self):
        rows = [{"id": "t-1", "title": "Drain the lint debt", "status": "ready", "issue_type": "task"},
                {"id": "t-2", "title": "A saturated benchmark", "status": "blocked", "issue_type": "task"},
                {"id": "t-3", "title": "Score is always 1.0", "status": "closed", "issue_type": "bug"}]
        found = signal_detect._records_file(".beads/issues.jsonl", "\n".join(json.dumps(r) for r in rows))
        self.assertEqual(found["family"], "issues")
        self.assertIn("(2 open)", found["said"])                   # ready and blocked are open, as once collected
        odd = signal_detect.latest([(1, {"id": "a", "rev": "v2"}), (2, {"id": "a", "rev": 3}), (3, {"id": "b", "rev": None})])
        self.assertEqual(sorted(n for n, _ in odd), [2, 3])         # a revision that is not a number counts as 0

    def test_FR_SIG1_AC_5_a_commit_a_file_names_is_never_given_to_git_as_an_option(self):
        rec = signal_adapters.record({"summary": "x", "fixed_commit": "--output=../../written-by-a-report"}, rid="r",
                                     who="player")
        self.assertIsNone(rec["fixed_commit"])
        self.assertEqual(signal_adapters.record({"summary": "x", "fixed_commit": "abc1234"}, rid="r", who="player")
                         ["fixed_commit"], "abc1234")
        self.assertIsNone(signal_loop.commit(self.repo, "--output=written-by-a-report"))
        self.assertIsNone(signal_loop.holds(self.repo, "-p", "main"))
        before = tree_of(self.tmp)
        steps = signal_loop.stages(self.game, {"fixed_commit": "--output=x", "status": "fixed", "who": "player"})
        self.assertEqual(steps[1]["state"], "look")                 # said as closed with no commit named
        self.assertEqual(set(tree_of(self.tmp)) - set(before), set())

    def test_FR_SIG1_AC_5_every_loop_step_has_plain_words_for_a_business_owner(self):
        self.connect("file:docs/evidence/reports.jsonl")
        for ref in ("SS-1:r1.boat-sinks", "SS-1:r3.dock-rope"):
            for s in signal_view.trace(self.factory, self.game, ref)["loop"]:
                self.assertTrue(s["plain"])
                self.assertNotRegex(s["plain"], r"(?i)\b(ci|commit|upstream|repository|jsonl)\b")
        said = signals_chat.answer(self.factory, "what happened to SS-1:r1.boat-sinks?", self.game, "business_owner")
        self.assertIn("In the main version: yes", said["answer"])
        self.assertNotIn("upstream", said["answer"])
        self.assertNotIn("Fix commit", said["answer"])

    def test_FR_SIG1_AC_4_a_theme_with_nothing_open_is_not_made_a_change(self):
        self.connect("file:docs/evidence/reports.jsonl")
        signal_themes.mark_noise(self.factory, self.game, "SS-1:r3.dock-rope", **WHO, reason="a duplicate")
        boats = next(t for t in signal_themes.themes(self.game, self.factory.clock.stamp()) if t["key"] == "area:boats")
        self.assertEqual((boats["open"], boats["total"]), (0, 1))
        with self.assertRaises(signal_sources.SignalRefused):
            signal_themes.to_change(self.factory, self.game, "area:boats", **WHO)

    def test_FR_SIG1_AC_2_collecting_again_after_a_stop_resumes_its_own_automation(self):
        first = self.connect("file:docs/evidence/reports.jsonl")
        signal_sources.stop(self.factory, self.game, "SS-1", **WHO, reason="a pause")
        again = self.connect("file:docs/evidence/reports.jsonl")
        self.assertEqual(again["automation"], first["automation"])
        self.assertEqual(automations.get(self.factory, first["automation"])["state"], "active")
        collects = [a for a in automations.automations(self.factory) if a["action"].get("kind") == "collect"]
        self.assertEqual(len(collects), 1)

    def test_FR_SIG1_AC_3_a_project_with_no_code_and_one_with_no_github_say_why_and_how(self):
        web = self.factory.new_project("Booking site", mode="assume", maturity="demo", profile="web_service")
        sq = signal_view.square(self.factory)
        gaps = {(g["project"], g["family"]): g for g in sq["gaps"]}
        self.assertIn("no code of this project", gaps[(web.pid, "code")]["how"])
        det = signal_found.detect(self.factory, self.game)
        self.assertTrue(det["no_github"])                           # adopted from a folder with no remote
        self.assertIn(det["no_github"], gaps[(self.game.pid, "issues")]["how"])
        cell = scorecard.grid(self.factory, "signals", self.game.pid)["rows"][0]["cells"]["issues"]
        self.assertIn(det["no_github"], cell["why"])
        alone = signal_view.square(self.factory, web.pid)
        self.assertIn(web.pid, [g["project"] for g in alone["gaps"]])

    def test_FR_SIG1_AC_7_ask_rihma_follows_a_held_need_and_stops_or_reads_a_source_in_words(self):
        s = signals.receive(self.factory, "Riders want a night ferry", channel="manual", source="a call")
        held = signals_chat.answer(self.factory, f"what happened to {s['id']}?", None, "business_owner")
        self.assertIn("Riders want a night ferry", held["answer"])
        self.assertIn("waiting for its triage", held["answer"])
        listening = signals_chat.answer(self.factory, "is anyone listening to the users of Lakeside Village?", None,
                                        "business_owner")
        self.assertIn("Not hearing from their users yet: Lakeside Village", listening["answer"])
        self.assertIn("connect_signal_source", [p["args"].get("op") for p in listening["propose"]])
        it = signals_chat.answer(self.factory, "how do I set up the Telegram group of Lakeside Village?", None, "it")
        self.assertIn("TELEGRAM_BOT_TOKEN", it["answer"])          # IT's steps, said
        self.connect("file:docs/evidence/reports.jsonl")
        self.connect("playtest:docs/playtests")
        stop = signals_chat.answer(self.factory, "stop collecting the playtest notes of Lakeside Village", None,
                                   "developer")
        self.assertEqual([(p["args"]["op"], p["args"]["source"]) for p in stop["propose"]], [("stop_signal_source", "SS-2")])
        again = signals_chat.answer(self.factory, "read the reports of Lakeside Village again", None, "developer")
        self.assertEqual([(p["args"]["op"], p["args"]["source"]) for p in again["propose"]], [("read_signal_source", "SS-1")])
        signal_sources.stop(self.factory, self.game, "SS-2", **WHO, reason="enough")
        stopped = signals_chat.answer(self.factory, "read the playtest notes of Lakeside Village again", None, "developer")
        self.assertIn("Stopped already", stopped["answer"])
        self.assertEqual(stopped["propose"][0]["args"]["op"], "connect_signal_source")


if __name__ == "__main__":
    unittest.main()
