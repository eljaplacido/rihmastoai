"""Another tool pushes insights to the cockpit's one intake door (FR-INS4-AC-5, AC-6), and who may set up which
read in a team and alone (FR-INS4-AC-8). The real cockpit server on a free loopback port; no real remote."""

from __future__ import annotations

import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import insight_import_fakes as fakes  # noqa: E402
from insight_import_fixture import DEV, IT, strings  # noqa: E402
from test_cockpit import _DIRECT, CockpitTestCase  # noqa: E402

from kernel import intake_door as door  # noqa: E402
from kernel import modules, scoped_tokens  # noqa: E402
from kernel.insight_import import FeedRefused, feeds, inbox, push, record, transport, vet  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

ITEMS = [{"title": "Cache the price list", "text": "Keep the price list in memory for a minute.", "id": "r-1",
          "source": "research-job"},
         {"title": "Retry the order sync", "text": "The sync gives up after one try.", "id": "r-2"},
         {"title": "Cache the price list", "text": "Keep the price list in memory for a minute.", "id": "r-9"}]


class PushCase(CockpitTestCase):
    def setUp(self):
        super().setUp()
        door.TRIES.by.clear()
        scoped_tokens.RATE.seen.clear()
        self.shop = self.factory.new_project("Webshop", mode="assume", maturity="demo")
        self.feed = feeds.add(self.factory, self.shop.pid, {"kind": "push", "label": "Research job"}, **DEV)["feed"]
        self.made = push.make_token(self.factory, self.shop.pid, self.feed["id"], **DEV)
        self.tok = {"X-Rihmasto-Token": self.made["token"]}

    def post(self, path="/i/v1/insights", body=b"[]", *, method="POST", ctype="application/json", headers=None):
        hdrs = {"Content-Type": ctype, **(headers if headers is not None else self.tok)}
        req = urllib.request.Request(self.origin + path, data=body if method != "GET" else None, headers=hdrs,
                                     method=method)
        try:
            with _DIRECT.open(req, timeout=10) as res:
                return res.status, json.loads(res.read() or b"{}")
        except urllib.error.HTTPError as exc:
            with exc:
                return exc.code, json.loads(exc.read() or b"{}")


class PushTest(PushCase):
    def test_FR_INS4_AC_5_a_tool_pushes_json_and_markdown_and_asks_what_became_of_it(self):
        self.assertTrue(self.made["token"].startswith("xi_"))
        self.assertTrue(self.made["shown_once"])
        kept = "".join(p.read_text(encoding="utf-8", errors="replace") for p in Path(self.factory.home).rglob("*")
                       if p.is_file())
        self.assertNotIn(self.made["token"], kept)                         # only its hash is kept
        issued = [r["event"]["payload"] for r in factory_project(self.factory).ledger().of_kind("insight_token_made")]
        self.assertIn(self.made["id"], strings(issued))
        self.assertIn(self.made["expires"][:10], strings(scoped_tokens.listed(self.factory, push.KIND)))
        status, out = self.post(body=json.dumps(ITEMS).encode("utf-8"),
                                headers={**self.tok, "Authorization": "Bearer nonsense"})   # Authorization ignored
        self.assertEqual(status, 202, out)
        self.assertEqual((out["new"], out["duplicates"], out["refused"]), (2, 1, []))
        items = inbox.items(self.shop)
        self.assertEqual({i["state"] for i in items}, {"unvetted"})
        self.assertTrue(all(i["feed"] == self.feed["id"] and i["source"]["token"] == self.made["id"] for i in items))
        md = b"---\ntitle: Gift cards\nkind: idea\n---\nShoppers ask for gift cards.\n"
        status, out = self.post(body=md, ctype="text/markdown")
        self.assertEqual((status, out["new"]), (202, 1))
        status, out = self.post(body=b"[]")                                       # nothing new: nothing logged
        self.assertEqual(status, 202)
        pushed = self.shop.ledger().of_kind("insights_pushed")
        self.assertEqual(len(pushed), 2)
        self.assertNotIn("price list", strings(pushed))
        status, out = self.post("/i/v1/insights/status", b"{}")
        self.assertEqual(status, 200, out)
        self.assertEqual(len(out["items"]), 3)
        self.assertTrue(all(i["state"] == "unvetted" for i in out["items"]))
        # only this feed's items: another feed's do not show
        other = feeds.add(self.factory, self.shop.pid, {"kind": "push", "label": "Other"}, **DEV)["feed"]
        inbox.ingest(self.factory, self.shop.pid, other, [{"title": "x", "text": "another feed's item",
                                                            "source_id": "z"}], via="push")
        self.assertEqual(len(self.post("/i/v1/insights/status", b"{}")[1]["items"]), 3)
        iid = next(i["id"] for i in items if i["title"] == "Retry the order sync")
        card = vet.accept(self.factory, self.shop.pid, [iid], **DEV)["accepted"][0]["card"]
        row = next(i for i in self.post("/i/v1/insights/status", b"{}")[1]["items"] if i.get("card") == card)
        self.assertEqual(row["state"], "accepted")

    def test_FR_INS4_AC_5_a_push_to_a_full_inbox_keeps_what_fits_then_is_refused_until_a_person_vets(self):
        with mock.patch.object(record, "KEPT_MAX", 1):
            status, out = self.post(body=json.dumps(ITEMS).encode("utf-8"))
            self.assertEqual((status, out["new"], out["not_kept_full"], out["duplicates"]), (202, 1, 1, 1), out)
            status, out = self.post(body=json.dumps(ITEMS[1:2]).encode("utf-8"))
            self.assertEqual(status, 429, out)
            self.assertIn("vets what is there first", out["error"])
            self.assertEqual(len(inbox.items(self.shop)), 1)
            vet.dismiss(self.factory, self.shop.pid, [inbox.items(self.shop)[0]["id"]], reason="not_now", **DEV)
            status, out = self.post(body=json.dumps(ITEMS[1:2]).encode("utf-8"))
            self.assertEqual((status, out["new"]), (202, 1), out)                # vetting made room again

    def test_FR_INS4_AC_6_the_door_refuses_each_wrong_push_with_its_status_and_writes_nothing(self):
        before = (len(inbox.items(self.shop)), len(self.shop.ledger().records()))
        bad = {"X-Rihmasto-Token": "xi_" + "x" * 43}
        self.assertEqual(self.post(headers=bad)[0], 401)
        self.assertEqual(self.post(headers={})[0], 401)
        self.assertEqual(self.post(headers={**self.tok, "Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.post(body=b"[" + b" " * (70 * 1024) + b"]")[0], 413)
        self.assertEqual(self.post(body=b"a=b", ctype="application/x-www-form-urlencoded")[0], 415)
        status, out = self.post(body=json.dumps([{"title": "t", "text": "x"}] * 101).encode("utf-8"))
        self.assertEqual(status, 400, out)
        self.assertEqual(self.post(method="GET")[0], 405)
        old = push.make_token(self.factory, self.shop.pid, self.feed["id"], days=1, **DEV)
        self.clock.advance(days=2)
        self.assertEqual(self.post(headers={"X-Rihmasto-Token": old["token"]})[0], 403)
        revoked = push.make_token(self.factory, self.shop.pid, self.feed["id"], **DEV)
        push.revoke_token(self.factory, self.shop.pid, self.feed["id"], revoked["id"], **DEV)
        self.assertEqual(self.post(headers={"X-Rihmasto-Token": revoked["token"]})[0], 403)
        self.assertEqual((len(inbox.items(self.shop)), len(self.shop.ledger().records())), before)
        modules.set_modules(self.shop, person="Ilkka IT", persona="it", preset="spec_only")
        self.assertEqual(self.post()[0], 403)
        modules.set_modules(self.shop, person="Ilkka IT", persona="it", inherit=True)
        feeds.stop(self.factory, self.shop.pid, self.feed["id"], **IT)
        self.assertEqual(self.post(headers={"X-Rihmasto-Token": self.made["token"]})[0], 403)
        self.assertEqual(len(inbox.items(self.shop)), before[0])

    def test_FR_INS4_AC_6_too_many_requests_wait_and_an_internal_error_says_one_line(self):
        statuses = [self.post()[0] for _ in range(31)]
        self.assertEqual(statuses[:30], [202] * 30)
        self.assertEqual(statuses[30], 429)
        scoped_tokens.RATE.seen.clear()
        with mock.patch.object(inbox, "ingest", side_effect=RuntimeError("a detail never shown")):
            status, out = self.post(body=json.dumps(ITEMS[:1]).encode("utf-8"))
        self.assertEqual(status, 500)
        self.assertNotIn("detail never shown", strings(out))


class WhoMayTest(PushCase):
    def setUp(self):
        super().setUp()
        from kernel import machines

        machines.add(self.factory, {"name": "build-server", "reach": "ssh", "address": "dev@build-server.example.com",
                                    "os": "linux"}, **IT)
        for seam, key, value in ((transport.RUNNER, "sftp", fakes.fake_sftp({})),
                                 (transport.RESOLVE, "dns", fakes.public_dns),
                                 (transport.OPENER, "https", fakes.fake_opener({}))):
            self.enterContext(mock.patch.dict(seam, {key: value}))

    def kinds(self) -> dict:
        return {"machine": {"kind": "machine", "machine": "build-server", "path": "/srv/notes"},
                "https": {"kind": "https", "url": "https://insights.example.com/feed"},
                "git_ssh": {"kind": "git", "address": "dev@build-server.example.com:repos/insights.git"},
                "push": {"kind": "push"}}

    def test_FR_INS4_AC_8_in_a_team_it_sets_up_reads_alone_a_developer_may_too(self):
        alone = {k: feeds.may_add(self.factory, v["kind"], "developer", v.get("address", ""), self.shop.pid)
                 for k, v in self.kinds().items()}
        self.assertEqual(alone, {"machine": None, "https": None, "git_ssh": None, "push": None})
        with mock.patch("kernel.teams.is_solo", return_value=False):
            team = {k: feeds.may_add(self.factory, v["kind"], "developer", v.get("address", ""), self.shop.pid)
                    for k, v in self.kinds().items()}
            self.assertIsNone(team["machine"])                       # a registered machine: developer or IT
            self.assertIsNone(team["git_ssh"])
            self.assertIn("it's act", team["https"])
            self.assertIn("it's act", team["push"])
            self.assertIsNone(feeds.may_add(self.factory, "git", "business_owner",
                                            "https://git.example.com/x.git", self.shop.pid))
            with self.assertRaises(FeedRefused):
                feeds.add(self.factory, self.shop.pid, self.kinds()["https"], **DEV)
            with self.assertRaises(FeedRefused):
                push.make_token(self.factory, self.shop.pid, self.feed["id"], **DEV)
            got = feeds.add(self.factory, self.shop.pid, self.kinds()["https"], **IT)
            self.assertEqual(got["feed"]["kind"], "https")
            made = push.make_token(self.factory, self.shop.pid, self.feed["id"], **IT)
            push.revoke_token(self.factory, self.shop.pid, self.feed["id"], made["id"], **IT)
            self.assertEqual(self.post(headers={"X-Rihmasto-Token": made["token"]})[0], 403)   # refused at once
            stopped = feeds.stop(self.factory, self.shop.pid, self.feed["id"], **IT)
            self.assertIn(self.made["id"], stopped["revoked"])                 # stopping revokes its tokens
            self.assertEqual(self.post()[0], 403)
        logged = strings([r for p in (self.shop, factory_project(self.factory)) for r in p.ledger().records()])
        for secret in ("/srv/notes", "insights.example.com", self.made["token"], made["token"]):
            self.assertNotIn(secret, logged)


if __name__ == "__main__":
    unittest.main()
