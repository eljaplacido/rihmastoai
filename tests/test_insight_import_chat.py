"""Ask Rihma about insights from elsewhere (FR-INS3-AC-8): by rule from the records, each act one proposal of the
operation table that the person confirms (Ask Rihma writes nothing), feeds for all projects proposed with scope
platform, a persona who may not add a feed told whose act it is, the snapshot carrying counts only, and the Square's
and the lenses' own phrases still answered by their own modules."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from insight_import_fixture import InsightCase, strings, tree  # noqa: E402

from kernel import assistant_chain, assistant_ops, assistant_snapshot  # noqa: E402
from kernel.insight_import import chat, feeds, inbox  # noqa: E402


class ChatTest(InsightCase):
    def setUp(self) -> None:
        super().setUp()
        self.add_folder()

    def ask(self, q: str, project=None, persona: str = "developer") -> dict:
        return assistant_chain.first(self.factory, q, project, persona, None)

    def acts(self, out: dict) -> list[dict]:
        return [p for p in out["propose"] if p.get("action") == "act"]

    def assert_checked(self, out: dict, op: str, persona: str = "developer", project=None) -> dict:
        acts = self.acts(out)
        self.assertTrue(acts, out)
        self.assertEqual(acts[0]["args"]["op"], op)
        args = dict(acts[0]["args"])
        self.assertIsNone(assistant_ops.check(self.factory, project, persona, args), args)
        return acts[0]

    def test_FR_INS3_AC_8_each_family_is_answered_by_rule_and_each_act_is_a_checked_proposal(self):
        home = tree(Path(self.factory.home))
        came = self.ask("What came in from elsewhere?", self.shop)
        self.assertEqual((came["by"], came["matches"]), ("rule", ["insights_in"]))
        self.assertIn("3 to vet from Notes", came["answer"])
        take = next(p for p in came["propose"] if p.get("action") == "open")
        self.assertEqual((take["why"], take["args"]["control"]), ("Take me there", "insights_in"))
        where = self.ask("Where do my insights come from?", self.shop)
        self.assertIn("IF-1 Notes", where["answer"])
        folder = self.tmp / "more"
        folder.mkdir()
        add = self.ask(f"Import insights from {folder}", self.shop)
        act = self.assert_checked(add, "add_insight_feed", project=self.shop)
        self.assertEqual((act["args"]["kind"], act["args"]["path"], act["scope"]), ("folder", str(folder), "project"))
        self.assert_checked(self.ask("Read the insight feeds now", self.shop), "read_insight_feed", project=self.shop)
        ids = [i["id"] for i in inbox.items(self.shop)][:2]
        files = self.ask(f"File {ids[0]} and {ids[1]} as questions", self.shop, "business_owner")
        act = self.assert_checked(files, "accept_insights", "business_owner", self.shop)
        self.assertEqual((sorted(act["args"]["ids"]), act["args"]["as"]), (sorted(ids), "question"))
        dis = self.ask(f"Dismiss {ids[0]} as a duplicate", self.shop)
        self.assertEqual(self.assert_checked(dis, "dismiss_insights", project=self.shop)["args"]["reason"], "duplicate")
        pasted = self.ask("Import this insight: the cart forgets items after a day", self.shop)
        act = self.assert_checked(pasted, "paste_insights", project=self.shop)
        self.assertEqual(act["args"]["text"], "the cart forgets items after a day")
        stop = self.ask("Stop the Notes feed of insights", self.shop)
        self.assertEqual(self.assert_checked(stop, "stop_insight_feed", project=self.shop)["args"]["feed"], "IF-1")
        # Ask Rihma wrote nothing
        self.assertEqual(tree(Path(self.factory.home)), home)

    def test_FR_INS3_AC_8_duplicates_proposal_and_unrouted_items(self):
        second = self.tmp / "second"
        second.mkdir()
        (second / "x.md").write_text("---\ntitle: Slow checkout on phones\n---\nCheckout takes 4 s on a phone today.\n",
                                     encoding="utf-8")
        feeds.add(self.factory, self.shop.pid, {"kind": "folder", "label": "Second", "path": str(second)},
                  person="Dana Developer", persona="developer")
        dups = self.ask("Dismiss the duplicate insights", self.shop)
        act = self.assert_checked(dups, "dismiss_insights", project=self.shop)
        self.assertEqual(act["args"]["reason"], "duplicate")
        self.assertEqual(len(act["args"]["ids"]), 1)
        # an unrouted item of a feed for all projects is dismissed from Rihmasto's own records
        allf = self.tmp / "all"
        allf.mkdir()
        (allf / "a.md").write_text("---\ntitle: Nobody's idea\n---\nAn idea that names no project.\n", encoding="utf-8")
        feeds.add(self.factory, None, {"kind": "folder", "label": "All", "path": str(allf)},
                  person="Dana Developer", persona="developer")
        unrouted = next(i["id"] for i in inbox.items(feeds.holder(self.factory, "_factory", create=False)))
        out = self.ask(f"Dismiss {unrouted} from elsewhere, not now", None)
        act = self.assert_checked(out, "dismiss_insights")
        self.assertEqual((act["scope"], act["args"].get("project")), ("platform", None))

    def test_FR_INS3_AC_8_feeds_for_all_projects_and_a_persona_who_may_not(self):
        out = self.ask("Add a push feed of insights for all projects", None)
        act = self.assert_checked(out, "add_insight_feed")
        self.assertEqual((act["scope"], act["args"]["kind"]), ("platform", "push"))
        self.assertNotIn("project", act["args"])
        self.assertNotIn("xi_", strings(out))                 # a token is never shown in chat
        self.team()
        refused = self.ask("Add a push feed of insights for all projects", None, "developer")
        self.assertEqual(self.acts(refused), [])
        self.assertIn("is it's act", refused["answer"])
        stop = chat.answer(self.factory, "Stop the Notes feed of insights", self.shop, "end_user")
        self.assertEqual(self.acts(stop), [])                   # proposed only where the persona may

    def test_FR_INS3_AC_8_the_snapshot_carries_counts_only(self):
        snap = assistant_snapshot.snapshot(self.factory, project=self.shop, persona="developer")
        self.assertEqual(snap["project"]["insights_in"], {"unvetted": 3, "feeds": 1, "not_read_now": 0})
        said = strings(snap)
        for title in ("Cache the price list", "Slow checkout", "price list is read"):
            self.assertNotIn(title, said)

    def test_FR_INS3_AC_8_the_square_and_the_lenses_still_answer_their_own(self):
        square = self.ask(f"Where do my users tell me things about {self.shop.meta['title']}?", None)
        self.assertNotEqual(square["matches"], ["insights_in"])
        lens = self.ask("What should I play-test today?", self.shop, "end_user")
        self.assertEqual(lens["matches"], ["insights_lens"])
        for q in ("read the playtest notes of Webshop again", "stop collecting the GitHub issues of Webshop",
                  "What are people saying about Webshop?"):
            self.assertIsNone(chat.answer(self.factory, q, self.shop, "developer"), q)


if __name__ == "__main__":
    unittest.main()
