"""Insights "what changed since last time" (FR-INS2-AC-7): the latest assessment against the one before, as a card of
the business owner's, the developer's and IT's lens, in Ask Rihma and on its route.

Two assessment records of the adopted game (tests/insights_lens_fixture.py) give a finding new, one resolved, one
still open whose severity rose, and one no longer measured, each with its title and severity; one record, or none,
says not measured with the action to run the assessment, never a 0. No network, no model.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import insights_lens_fixture as fx  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assistant, insights_chat, insights_lens, insights_since, insights_since_chat  # noqa: E402

TOKEN = "security.RT-SECRET-PATTERN:tests/network/fixtures/auth.json:1"
ROOT = "security.RT-DOCKER-ROOT:server/docker/Dockerfile:1"
PINNED = "cicd.actions_pinned"
SQL = "security.RT-SQL-CONCAT:server/modules/match.lua:12"


def check(key, verdict, severity, title, perspective="security"):
    return {"key": key, "perspective": perspective, "verdict": verdict, "severity": severity, "title": title}


def two_records(project):
    """AS-1 and AS-2 as kernel/assess.py keeps them: the index and each record with its id, revision and time."""
    one = [check(TOKEN, "failed", "info", "Credential with a known format in the source"),
           check(ROOT, "failed", "medium", "Container runs as root"),
           check(PINNED, "failed", "low", "Actions pinned to a commit", "cicd")]
    two = [check(ROOT, "failed", "high", "Container runs as root"),
           check(PINNED, "passed", "low", "Actions pinned to a commit", "cicd"),
           check(SQL, "failed", "critical", "SQL built from a player's input")]
    project.write("assessments/index.json", [{"id": "AS-1", "version": 1, "at": "2026-11-20T10:00:00Z"},
                                             {"id": "AS-2", "version": 2, "at": "2026-11-21T10:00:00Z"}])
    for n, checks in ((1, one), (2, two)):
        project.write(f"assessments/AS-{n}.json", {"id": f"AS-{n}", "version": n, "revision": f"{n}" * 40,
                                                   "at": f"2026-11-2{n - 1}T10:00:00Z", "checks": checks})


class Base(FactoryTestCase):
    def setUp(self):
        super().setUp()
        fx.clear()
        self.addCleanup(fx.clear)
        self.game = fx.game(self)
        self.plain = fx.plain(self)


class SinceTest(Base):
    def test_FR_INS2_AC_7_two_records_give_each_change_with_its_title_and_severity(self):
        two_records(self.game)
        s = insights_since.since(self.game)
        self.assertEqual(s["state"], "measured")
        self.assertEqual((s["from"]["id"], s["to"]["id"]), ("AS-1", "AS-2"))
        self.assertEqual([(i["key"], i["title"], i["severity"]) for i in s["new"]],
                         [(SQL, "SQL built from a player's input", "critical")])
        self.assertEqual([i["title"] for i in s["resolved"]], ["Actions pinned to a commit"])
        self.assertEqual([i["key"] for i in s["still"]], [ROOT])
        self.assertEqual([i["key"] for i in s["unmeasured"]], [TOKEN])
        self.assertEqual([(i["key"], i["from"], i["severity"]) for i in s["severity_changed"]],
                         [(ROOT, "medium", "high")])
        self.assertEqual([(v["key"], v["from"], v["to"]) for v in s["verdict_changed"]], [(PINNED, "failed", "passed")])
        self.assertEqual(s["counts"], {"new": 1, "resolved": 1, "still": 1, "unmeasured": 1, "severity_changed": 1,
                                       "verdict_changed": 1})
        self.assertTrue(all(i["href"] == f"#/p/{self.game.pid}/assessment" for i in s["new"] + s["resolved"]))

    def test_FR_INS2_AC_7_one_record_or_none_is_not_measured_with_the_action_never_a_zero(self):
        one = insights_since.since(self.game)
        self.assertEqual((one["state"], one["counts"]), ("not_measured", None))
        self.assertIn("one assessment only", one["why"])
        self.assertEqual(one["action"]["op"], "run_assessment")
        none = insights_since.since(self.plain)
        self.assertIn("never assessed", none["why"])
        self.assertEqual(none["action"]["label"], "Run the assessment")
        card = {q["id"]: q for q in insights_lens.lens(self.factory, "developer", self.plain)["questions"]}["since"]
        self.assertEqual(card["state"], "not_measured")
        self.assertNotIn(" 0 ", f" {card['answer']} ")
        self.assertEqual(card["action"]["kind"], "link")

    def test_FR_INS2_AC_7_the_lens_card_lists_the_changes_and_across_projects_the_one_with_most_new_first(self):
        two_records(self.game)
        for persona in ("developer", "it", "business_owner"):
            self.assertIn("since", [q["id"] for q in insights_lens.lens(self.factory, persona)["questions"]])
        q = {x["id"]: x for x in insights_lens.lens(self.factory, "developer", self.game)["questions"]}["since"]
        self.assertEqual(q["state"], "look")
        self.assertEqual(q["rows"][0]["label"], "SQL built from a player's input")
        self.assertEqual(q["rows"][0]["state"], "failing")                         # a critical new finding
        self.assertIn("First new: SQL built", q["answer"])
        self.assertTrue(all(r["href"].startswith(f"#/p/{self.game.pid}/assessment") for r in q["rows"]))
        across = {x["id"]: x for x in insights_lens.lens(self.factory, "business_owner")["questions"]}["since"]
        self.assertEqual([r["label"] for r in across["rows"]], [fx.TITLE])           # the plain one has no diff
        self.assertEqual(across["rows"][0]["value"], "1 new, 1 resolved")
        self.assertEqual(insights_chat.card_of(q["ask"] + f" ({fx.TITLE})"), "since")


class AskTest(Base):
    def test_FR_INS2_AC_7_ask_rihma_gives_the_counts_the_first_new_and_the_next_step(self):
        two_records(self.game)
        out = insights_since_chat.answer(self.factory, "What changed since last time?", self.game, "developer")
        self.assertIn("1 new, 1 resolved, 1 still open, 1 no longer measured", out["answer"])
        self.assertIn("- new: SQL built from a player's input (critical, security)", out["answer"])
        self.assertIn("Resolved: Actions pinned to a commit.", out["answer"])
        self.assertIn("Next: open the first new finding on Assessment", out["answer"])
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.game.pid}/insights?lens=developer",
                                           "control": "insights_since"})
        self.assertEqual(out["propose"][0]["args"]["route"], f"#/p/{self.game.pid}/assessment")
        fi = insights_since_chat.answer(self.factory, "mikä muuttui?", self.game, "it")
        self.assertEqual(fi["navigate"]["route"], f"#/p/{self.game.pid}/insights?lens=it")
        never = insights_since_chat.answer(self.factory, "what is new in the assessment", self.plain, "developer")
        self.assertIn("never assessed", never["answer"])
        self.assertEqual(never["propose"][0]["args"]["op"], "run_assessment")
        self.assertIsNone(insights_since_chat.answer(self.factory, "what changed since I last looked?", self.game,
                                                     "developer"))            # the Review's own question
        self.assertIsNone(insights_since_chat.answer(self.factory, "what changed since last run?", self.game,
                                                     "developer"))            # the Board's, about the code
        whole = assistant.ask(self.factory, "What changed since the last assessment?", persona="developer",
                              project_id=self.game.pid)
        self.assertEqual(whole.get("matches"), ["insights_since"], whole.get("answer"))
        across = assistant.ask(self.factory, "What changed since last time?", persona="business_owner")
        self.assertIn(fx.TITLE, across["answer"])


class RoutesTest(CockpitTestCase):
    def test_FR_INS2_AC_7_the_route_serves_what_changed_and_reads_only(self):
        fx.clear()
        self.addCleanup(fx.clear)
        g = fx.game(self)
        status, out, _ = self.call("GET", f"/api/projects/{g.pid}/insights/since")
        self.assertEqual((status, out["state"]), (200, "not_measured"))
        two_records(g)
        status, out, _ = self.call("GET", f"/api/projects/{g.pid}/insights/since")
        self.assertEqual((status, out["counts"]["new"]), (200, 1))
        self.assertEqual(self.call("GET", "/api/projects/_factory/insights/since")[0], 200)
        self.assertEqual(self.call("GET", "/api/projects/no-such-project/insights/since")[0], 404)


if __name__ == "__main__":
    unittest.main()
