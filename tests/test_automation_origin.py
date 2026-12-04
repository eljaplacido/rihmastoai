"""FR-AUM1 (M-157): why an automation exists. The origin it is set with (the builder, a template, Ask Rihma, a
description, a suggestion, a watch, the sources, a signal source, the command line) is kept on its record and in
its ``automation_set`` record, so the map says it as it is and not as read back from the builder."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import automation_fixture as fx  # noqa: E402
from console_fakes import PERSON  # noqa: E402
from test_automation_map import World, needs_git  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assistant_ops, automation_origin  # noqa: E402
from kernel import automation_map as amap  # noqa: E402
from kernel import automations as au  # noqa: E402
from kernel.learn import factory_project  # noqa: E402


class OriginTest(World):
    def spec(self, name):
        return dict(fx.AUTOMATION, name=name, scope={"kind": "project", "projects": [self.loans.pid]})

    def item(self, aid):
        amap.clear_cache()
        return next(it for it in amap.view(self.factory)["items"] if it["id"] == aid)

    def test_FR_AUM1_AC_2_a_chat_made_and_a_described_automation_read_their_real_origin(self):
        # Ask Rihma's add_automation always sends that it comes from Ask Rihma, whatever the proposal says
        call = assistant_ops.call("add_automation", {"automation": self.spec("x"), "origin": {"via": "cli"}}, None)
        self.assertEqual(call["body"]["origin"], {"via": "chat"})
        chat = au.add(self.factory, self.spec("From chat"), person=PERSON, persona="developer",
                      origin=call["body"]["origin"])
        described = au.add(self.factory, self.spec("Described"), person=PERSON, persona="developer",
                           origin="describe")
        self.assertEqual(chat["origin"]["via"], "chat")
        self.assertEqual(chat["origin"]["by"], PERSON)
        self.assertEqual(au.get(self.factory, chat["id"])["origin"]["via"], "chat")      # kept on the record
        it = self.item(chat["id"])
        self.assertEqual((it["origin"]["via"], it["origin"]["derived"]), ("chat", False))
        self.assertIn("from Ask Rihma", it["origin_said"])
        self.assertNotIn("read back", it["origin_said"])
        it = self.item(described["id"])
        self.assertEqual((it["origin"]["via"], it["origin"]["derived"]), ("describe", False))
        self.assertIn("described by " + PERSON, it["origin_said"])
        # in the ledger's record of it, and an edit keeps it as it is
        rows = [r["event"]["payload"] for r in factory_project(self.factory).ledger().of_kind("automation_set")
                if r["event"]["payload"].get("id") == chat["id"]]
        self.assertEqual(rows[-1]["origin"]["via"], "chat")
        au.edit(self.factory, chat["id"], {"name": "From chat, renamed"}, person=PERSON, persona="developer")
        self.assertEqual(au.get(self.factory, chat["id"])["origin"]["via"], "chat")
        # one set before origins were kept still reads back as the builder's, marked derived
        old = self.item(self.w["automation"])
        self.assertEqual((old["origin"]["via"], old["origin"]["derived"]), ("builder", True))
        self.assertIn("read back", old["origin_said"])

    def test_FR_AUM1_AC_2_an_origin_not_on_the_list_is_refused_and_each_caller_names_its_own(self):
        for bad in ({"via": "magic"}, "anywhere", {"via": "chat", "ref": "x" * 121},
                    {"via": "chat", "project": "../etc"}, ["chat"]):
            with self.assertRaises(ValueError, msg=repr(bad)):
                au.add(self.factory, self.spec("bad"), person=PERSON, persona="developer", origin=bad)
        self.assertEqual(len([a for a in au.automations(self.factory) if a["name"] == "bad"]), 0)
        for via in automation_origin.VIA:
            said = automation_origin.origin_said(self.factory, {"via": via, "by": PERSON, "at": "2026-12-02"})
            self.assertIn(PERSON, said)
            self.assertNotIn(f"({via})", said)              # each has its own words, not the fallback


class OriginRoutesTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        needs_git(self)
        amap.clear_cache()
        self.w = fx.world(self.factory, self.tmp)

    def body(self, **extra):
        spec = dict(fx.AUTOMATION, scope={"kind": "project", "projects": [self.w["loans"].pid]})
        return {"person": PERSON, "persona": "developer", "automation": spec, **extra}

    def test_FR_AUM1_AC_2_the_cockpit_keeps_where_an_automation_was_set_up(self):
        status, out, _ = self.call("POST", "/api/automations", self.body(origin={"via": "template",
                                                                                  "ref": "nightly_regate"}))
        self.assertEqual(status, 201, out)
        kept = au.get(self.factory, out["automation"]["id"])["origin"]
        self.assertEqual((kept["via"], kept["ref"]), ("template", "nightly_regate"))
        status, out, _ = self.call("POST", "/api/automations", self.body())
        self.assertEqual(au.get(self.factory, out["automation"]["id"])["origin"]["via"], "builder")
        status, out, _ = self.call("POST", "/api/automations", self.body(origin="describe"))
        self.assertEqual(au.get(self.factory, out["automation"]["id"])["origin"]["via"], "describe")
        status, out, _ = self.call("POST", "/api/automations", self.body(origin="somewhere"))
        self.assertEqual(status, 400, out)


if __name__ == "__main__":
    unittest.main()
