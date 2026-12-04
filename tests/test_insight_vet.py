"""Vetting insights from elsewhere (FR-INS3): accepted ones become changes through the same path as a filed change,
dismissed ones stay out, a feed for all projects routes by each item's project, and Decide what matters and the
Insights card count what waits, non-blocking, with the live state of an accepted item's card."""

from __future__ import annotations

import contextlib
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from insight_import_fixture import DEV, IT, OWNER, InsightCase, strings  # noqa: E402

from kernel import decide_queue, scope_table  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.insight_import import (  # noqa: E402
    PLATFORM,
    InsightRefused,
    collect,
    feeds,
    inbox,
    parse,
    record,
    vet,
    view,
)


class AcceptTest(InsightCase):
    def setUp(self) -> None:
        super().setUp()
        self.fid = self.add_folder()["feed"]["id"]
        self.ids = [i["id"] for i in sorted(inbox.items(self.shop), key=lambda i: i["id"])]

    def test_FR_INS3_AC_3_accepted_items_become_triaged_changes_and_a_question_with_the_insight_referenced(self):
        got = vet.accept(self.factory, self.shop.pid, self.ids[:2], as_="change", **OWNER)
        self.assertEqual([a["item"] for a in got["accepted"]], self.ids[:2])
        canon = Canon(self.shop)
        for a in got["accepted"]:
            card = canon.get_card(a["card"])
            self.assertEqual(card["kind"], "change")
            self.assertEqual(card["refs"]["insight"], a["item"])
            self.assertEqual(card["payload"]["insight"]["feed"], self.fid)
            text = card["payload"]["text"]
            self.assertTrue(text.startswith(f"[insight {a['item']} via {self.fid}] "), text)
            self.assertTrue(decide_queue._clean(text).startswith(inbox.get(self.shop, a["item"])["title"]))
            self.assertIsNotNone((card["payload"].get("triage") or {}).get("class"))
        source = canon.get_card(got["accepted"][1]["card"])["payload"]["text"]
        self.assertIn("Source:", source)
        infra = vet.accept(self.factory, self.shop.pid, [self.ids[2]], as_="change", **IT)
        self.assertEqual(infra["accepted"][0]["class"], "infra_change")     # IT's acceptance is infrastructure
        pasted = inbox.paste(self.factory, self.shop.pid, "---\ntitle: Gift cards?\n---\nDo shoppers want gift cards?",
                             fmt="md", **OWNER)["counts"]["items"]
        q = vet.accept(self.factory, self.shop.pid, pasted, as_="question", **OWNER)
        card = canon.get_card(q["accepted"][0]["card"])
        self.assertEqual((card["payload"]["hint"], q["accepted"][0]["class"]), ("question", "question"))
        logged = self.events(self.shop, "insights_accepted")
        self.assertEqual(logged[0]["items"], self.ids[:2])
        self.assertEqual(logged[0]["cards"], [a["card"] for a in got["accepted"]])
        self.assertEqual({i["state"] for i in inbox.items(self.shop)}, {"accepted"})

    def test_FR_INS3_AC_3_an_accepted_or_unknown_id_is_refused_by_name_before_anything_is_written(self):
        vet.accept(self.factory, self.shop.pid, [self.ids[0]], **OWNER)
        cards = len(Canon(self.shop).cards(state=None))
        ledger = len(self.shop.ledger().records())
        with self.assertRaises(InsightRefused) as caught:
            vet.accept(self.factory, self.shop.pid, [self.ids[1], self.ids[0], "IN-0999"], **OWNER)
        said = str(caught.exception)
        self.assertIn(f"{self.ids[0]} is accepted", said)
        self.assertIn("IN-0999 is not here", said)
        self.assertEqual(len(Canon(self.shop).cards(state=None)), cards)
        self.assertEqual(len(self.shop.ledger().records()), ledger)
        self.assertEqual(inbox.get(self.shop, self.ids[1])["state"], "unvetted")

    def test_FR_INS3_AC_4_dismissed_with_a_reason_stay_out_and_the_ledger_holds_ids_and_the_category(self):
        got = vet.dismiss(self.factory, self.shop.pid, self.ids[:2], reason="not_now",
                          note="after the sale season", **DEV)
        self.assertEqual(got["dismissed"], sorted(self.ids[:2]))
        for iid in self.ids[:2]:
            item = inbox.get(self.shop, iid)
            self.assertEqual((item["state"], item["dismissed"]["reason"], item["dismissed"]["note"]),
                             ("dismissed", "not_now", "after the sale season"))
        logged = self.events(self.shop, "insights_dismissed")
        self.assertEqual((logged[0]["items"], logged[0]["reason"]), (sorted(self.ids[:2]), "not_now"))
        self.assertNotIn("sale season", strings(logged))
        fps = inbox.doc(self.shop)["dismissed_fps"]
        self.assertEqual(len(fps), 2)
        # the same content arriving from any feed is not a new item
        out = inbox.paste(self.factory, self.shop.pid, json.dumps({"title": inbox.get(self.shop, self.ids[0])["title"],
                                                                   "text": inbox.get(self.shop, self.ids[0])["text"]}),
                          fmt="jsonl", **OWNER)
        self.assertEqual((out["counts"]["new"], out["counts"]["dismissed_again"]), (0, 1))
        with self.assertRaises(ValueError):
            vet.dismiss(self.factory, self.shop.pid, [self.ids[2]], reason="because", **DEV)


class PlatformTest(InsightCase):
    def test_FR_INS3_AC_5_a_feed_for_all_projects_routes_by_project_and_the_rest_wait_unrouted(self):
        from kernel import project_archive

        gone = self.factory.new_project("Old shop", mode="assume", maturity="demo")
        project_archive.archive(self.factory, gone.pid, person="Bo Owner", persona="business_owner")
        folder = self.tmp / "all"
        folder.mkdir()
        rows = [{"title": "Faster search", "text": "Search the catalogue with an index.", "id": "a1",
                 "project": self.shop.pid},
                {"title": "Old prices", "text": "The old shop's prices are stale.", "id": "a2", "project": gone.pid},
                {"title": "Unknown place", "text": "Somewhere else entirely.", "id": "a3", "project": "nowhere-1"},
                {"title": "No place", "text": "An idea for nobody in particular.", "id": "a4"}]
        (folder / "all.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        depth, most = [0], [0]
        real = inbox.updating_json

        @contextlib.contextmanager
        def counted(*a, **k):
            depth[0] += 1
            most[0] = max(most[0], depth[0])
            try:
                with real(*a, **k) as doc:
                    yield doc
            finally:
                depth[0] -= 1

        with mock.patch.object(inbox, "updating_json", counted):
            out = feeds.add(self.factory, None, {"kind": "folder", "label": "All notes", "path": str(folder)}, **DEV)
        self.assertEqual(most[0], 1)                                 # never two item files locked at once
        self.assertEqual(out["scope"], "platform")
        here = inbox.items(self.shop)
        self.assertEqual([(i["title"], i["state"], i["feed_scope"]) for i in here],
                         [("Faster search", "unvetted", "platform")])
        waiting = {i["title"]: i for i in inbox.items(feeds.holder(self.factory, PLATFORM, create=False))}
        self.assertEqual(set(waiting), {"Old prices", "Unknown place", "No place"})
        self.assertIn("archived", waiting["Old prices"]["unrouted"])
        self.assertIn("no project", waiting["Unknown place"]["unrouted"])
        self.assertIn("names no project", waiting["No place"]["unrouted"])
        self.assertEqual(view.across(self.factory)["unrouted"], 3)
        # a person routes one to a project: de-duplicated there, recorded in both ledgers
        got = vet.route(self.factory, [waiting["No place"]["id"]], to=self.orders.pid, **DEV)
        self.assertEqual(got["counts"]["new"], 1)
        self.assertEqual([i["title"] for i in inbox.items(self.orders)], ["No place"])
        self.assertEqual(len(inbox.items(feeds.holder(self.factory, PLATFORM, create=False))), 2)
        self.assertTrue(self.events(self.orders, "insights_routed"))
        from kernel.learn import factory_project

        self.assertTrue(self.events(factory_project(self.factory), "insights_routed"))
        with self.assertRaises(InsightRefused):
            vet.route(self.factory, [waiting["Old prices"]["id"]], to=gone.pid, **DEV)
        # the scope table: routed here from a feed for all projects, or its own
        self.assertEqual(view.scope_of(self.factory, self.orders), "home")
        self.add_folder(self.orders)
        self.assertEqual(view.scope_of(self.factory, self.orders), "project")
        row = next(r for r in scope_table.SURFACES if r[0] == "insight_feeds")
        self.assertEqual(row[-1](self.factory, self.orders), "project")
        self.assertEqual(row[-1](self.factory, self.shop), "home")


class RouteKeysTest(InsightCase):
    """Items sent from Rihmasto's own records keep their own key and feed; a feed for all projects never passes for a
    project's own feed of the same id."""

    def platform_feed(self, label: str) -> dict:
        return feeds.add(self.factory, None, {"kind": "push", "label": label}, **IT)["feed"]

    def arrive(self, pid: str, feed: dict, *titles: str, project: str | None = None) -> list[str]:
        rows = [parse.from_object({"title": t, "text": f"{t}: the words of it.", **({"project": project}
                                                                                     if project else {})},
                                  path=None, line=None) for t in titles]
        return inbox.ingest(self.factory, pid, feed, rows, via="push")["items"]

    def test_FR_INS3_AC_5_routing_id_less_pushed_items_keeps_every_one_under_its_own_feed(self):
        first, second = self.platform_feed("All tools"), self.platform_feed("Research job")
        ids = self.arrive(PLATFORM, first, "First idea", "Second idea") + self.arrive(PLATFORM, second, "Third idea")
        self.assertEqual(len(ids), 3)
        got = vet.route(self.factory, ids, to=self.orders.pid, **DEV)
        self.assertEqual((got["counts"]["new"], got["counts"]["updated"], got["full"]), (3, 0, []))
        there = {i["title"]: i for i in inbox.items(self.orders)}
        self.assertEqual(set(there), {"First idea", "Second idea", "Third idea"})
        self.assertTrue(all(i["revisions"] == 1 for i in there.values()))
        self.assertEqual({t: i["feed"] for t, i in there.items()},
                         {"First idea": f"{PLATFORM}:{first['id']}", "Second idea": f"{PLATFORM}:{first['id']}",
                          "Third idea": f"{PLATFORM}:{second['id']}"})
        self.assertEqual(inbox.items(feeds.holder(self.factory, PLATFORM, create=False)), [])
        # the same item arriving later by its project is the same item there, not a second one
        again = self.arrive(PLATFORM, first, "First idea", project=self.orders.pid)
        self.assertEqual((again, len(inbox.items(self.orders))), ([], 3))

    def test_FR_INS3_AC_5_a_feed_for_all_projects_never_mixes_with_a_projects_own_feed_of_the_same_id(self):
        from kernel.insight_import import push

        own = feeds.add(self.factory, self.shop.pid, {"kind": "push", "label": "Shop job"}, **DEV)["feed"]
        everyone = self.platform_feed("All tools")
        self.assertEqual(own["id"], everyone["id"])                                # both IF-1
        mine = self.arrive(self.shop.pid, own, "Own idea")
        routed = self.arrive(PLATFORM, everyone, "Routed idea", project=self.shop.pid)
        self.assertEqual([i["id"] for i in inbox.items(self.shop, feed=own["id"])], mine)
        self.assertEqual([i["id"] for i in inbox.items(self.shop, feed=f"{PLATFORM}:{everyone['id']}")], routed)
        _, status = push.status_of(self.factory, {"id": "XI-000001", "scope": {"project": self.shop.pid,
                                                                                "feed": own["id"]}}, b"{}",
                                   "application/json")
        self.assertEqual([r["item"] for r in status["items"]], mine)             # never the routed item
        items, _ = decide_queue.project_items(self.factory, self.shop)
        rows = {r["ref"]: r["title"] for r in items if r["cause"] == "insight"}
        self.assertEqual(rows, {own["id"]: "1 insight from Shop job to vet",
                                f"{PLATFORM}:{own['id']}": "1 insight from All tools (for all projects) to vet"})
        card = vet.accept(self.factory, self.shop.pid, routed, **OWNER)["accepted"][0]["card"]
        text = Canon(self.shop).get_card(card)["payload"]["text"]
        self.assertTrue(text.startswith(f"[insight {routed[0]} via {everyone['id']}] Routed idea"), text)
        self.assertIn("a feed for all projects", text)
        self.assertEqual(decide_queue._clean(text).splitlines()[0], "Routed idea")


class FullTest(InsightCase):
    def test_FR_INS3_AC_2_a_full_holder_keeps_no_new_item_and_refuses_a_paste_until_a_person_vets(self):
        with mock.patch.object(record, "KEPT_MAX", 2):
            out = self.add_folder()
            self.assertEqual((out["read"]["counts"]["new"], out["read"]["counts"]["full"]), (2, 1))
            self.assertIn("1 not kept", out["read"]["said"])
            self.assertEqual(len(inbox.items(self.shop)), 2)
            self.assertEqual(inbox.room(self.shop), 0)
            with self.assertRaises(InsightRefused) as caught:
                inbox.paste(self.factory, self.shop.pid, '{"title": "More", "text": "One more idea."}', fmt="jsonl",
                            **OWNER)
            self.assertIn("vets what is there first", str(caught.exception))
            vet.dismiss(self.factory, self.shop.pid, [inbox.items(self.shop)[0]["id"]], reason="not_now", **DEV)
            again = collect.read(self.factory, self.shop.pid, out["feed"]["id"], **DEV)
            self.assertEqual(again["counts"]["new"], 1)                        # the one left out comes in now
            self.assertEqual(len(inbox.items(self.shop)), 2)                   # the dismissed one fell out
            self.assertEqual(len(inbox.items(self.shop, state="unvetted")), 2)


class DecideTest(InsightCase):
    def test_FR_INS3_AC_7_one_non_blocking_row_per_feed_with_the_duplicates_proposal_and_live_card_state(self):
        self.add_folder()
        second = self.tmp / "second"
        second.mkdir()
        (second / "x.jsonl").write_text(json.dumps({"title": "Slow checkout on phones",
                                                    "text": "Checkout takes 4 s on a phone today.", "id": "w"}) + "\n",
                                        encoding="utf-8")
        feeds.add(self.factory, self.shop.pid, {"kind": "folder", "label": "Second", "path": str(second)}, **DEV)
        before = view.project_view(self.factory, self.shop.pid)
        self.assertIsNone(before["counts"]["acceptance_rate"])
        self.assertTrue(any(n["what"] == "acceptance rate" for n in before["not_measured"]))
        items, _ = decide_queue.project_items(self.factory, self.shop)
        rows = [i for i in items if i["cause"] == "insight"]
        self.assertEqual(sorted(r["ref"] for r in rows), ["IF-1", "IF-2"])
        self.assertTrue(all(r["blocking"] is False and r["proposal"] is None for r in rows))
        self.assertEqual({r["ref"]: r["count"] for r in rows}, {"IF-1": 3, "IF-2": 1})
        dup = next(r for r in rows if r["ref"] == "IF-2")
        self.assertIn("Rihma proposes dismissing the 1 likely duplicate", dup["stays"])
        self.assertEqual(dup["href"], f"#/p/{self.shop.pid}/insights")
        self.assertIsNotNone(dup["wait_h"])
        self.assertLess(decide_queue.ORDER.index("insight"), decide_queue.ORDER.index("other"))
        self.assertTrue(any(p["op"] == "dismiss_insights" for p in before["proposals"]))
        # an accepted item shows its card's present state, read live
        iid = next(i["id"] for i in inbox.items(self.shop) if i["title"] == "Cache the price list")
        card = vet.accept(self.factory, self.shop.pid, [iid], **OWNER)["accepted"][0]["card"]
        row = next(i for i in view.project_view(self.factory, self.shop.pid, state="accepted")["items"])
        self.assertEqual(row["card"]["id"], card)
        self.assertEqual(row["card"]["state"], Canon(self.shop).get_card(card)["state"])
        self.assertEqual(view.project_view(self.factory, self.shop.pid)["counts"]["acceptance_rate"], 1.0)
        # the snapshot carries counts only
        snap = view.snapshot(self.factory, self.shop)
        self.assertEqual(snap, {"unvetted": 3, "feeds": 2, "not_read_now": 0})


if __name__ == "__main__":
    unittest.main()
