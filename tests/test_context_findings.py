"""FR-CTX1-AC-10 (M-216): the compression findings grouped, and one fix filed on Rihmasto (kernel/context_findings.py,
kernel/context_findings_chat.py, docs/guides/context-and-data.md).

The same kind of finding on the same pack, found in many projects, is one group: its count, the projects, samples,
the code that builds the pack and the proposal. Filing it makes one change on Rihmasto's own project (a pack is
built by Rihmasto's code, never the adopted project's), signed by a person and ledgered; filing it again says it is
filed already. Ask Rihma names the top groups and proposes filing them, platform-wide.
"""

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402
from test_context import planned  # noqa: E402

from kernel import context_audit, context_findings  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.learn import FACTORY_PID, factory_project  # noqa: E402

AINO = "Aino Virtanen"


class FindingsTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        lanes = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        lanes.start()
        self.addCleanup(lanes.stop)
        self.one, self.two = planned(self, title="One"), planned(self, title="Two")

    def grouped(self):
        return context_findings.groups(context_audit.audit(self.factory, None, commands=False),
                                       context_findings.filed(self.factory))

    def test_FR_CTX1_AC_10_one_kind_on_one_pack_across_projects_is_one_group_with_its_code(self):
        rows = self.grouped()
        self.assertTrue(rows, "the planned projects' packs give at least one finding")
        g = rows[0]
        self.assertEqual(g["id"], context_findings.gid(g["kind"], g["where"]))
        self.assertEqual(sorted(g["projects"]), sorted([self.one.pid, self.two.pid]))
        self.assertGreaterEqual(g["count"], 2)
        self.assertTrue(g["code"] and g["proposal"] and g["samples"])
        self.assertLessEqual(len(g["samples"]), 3)
        self.assertEqual(len({r["id"] for r in rows}), len(rows))

    def test_FR_CTX1_AC_10_filing_makes_one_change_on_rihmasto_signed_and_ledgered_once(self):
        g = self.grouped()[0]
        with self.assertRaises(PermissionError):
            context_findings.file_group(self.factory, g["id"], person="agent", persona="developer")
        out = context_findings.file_group(self.factory, g["id"], person=AINO, persona="developer")
        self.assertFalse(out["already"])
        rihma = factory_project(self.factory)
        self.assertEqual(rihma.pid, FACTORY_PID)
        [led] = rihma.ledger().of_kind("context_finding_filed")
        self.assertEqual((led["event"]["payload"]["group"], led["event"]["payload"]["person"]), (g["id"], AINO))
        for p in (self.one, self.two):
            self.assertFalse(p.ledger().of_kind("context_finding_filed"))       # never on the adopted project
        again = context_findings.file_group(self.factory, g["id"], person=AINO, persona="developer")
        self.assertEqual((again["already"], again["card"]["id"]), (True, out["card"]["id"]))
        self.assertEqual(len(rihma.ledger().of_kind("context_finding_filed")), 1)
        self.assertEqual(self.grouped()[0]["card"], out["card"]["id"])
        with self.assertRaises(KeyError):
            context_findings.file_group(self.factory, "CF-0000000000", person=AINO, persona="developer")

    def test_FR_CTX1_AC_10_ask_rihma_names_the_top_groups_and_proposes_filing_platform_wide(self):
        out = ask(self.factory, "What are the compression findings?", persona="developer")
        g = self.grouped()[0]
        self.assertIn(g["code"], out["answer"])
        [p] = [p for p in out["propose"] if p["args"]["group"] == g["id"]]
        self.assertEqual((p["args"]["op"], p["scope"]), ("file_context_finding", "platform"))
        self.assertEqual(p["args"]["call"]["path"], "/api/context/findings/file")
        context_findings.file_group(self.factory, g["id"], person=AINO, persona="developer")
        after = ask(self.factory, "What are the compression findings?", persona="developer")
        self.assertFalse([p for p in after["propose"] if p["args"]["group"] == g["id"]])
        self.assertIn("filed as", after["answer"])


class FindingsRoutesTest(CockpitTestCase):
    def test_FR_CTX1_AC_10_the_cockpit_shows_groups_and_files_signed(self):
        with mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")}):
            p = planned(self, title="One")
            planned(self, title="Two")
            status, health, _ = self.call("GET", "/api/context/health")
            self.assertEqual(status, 200, health)
            g = health["groups"][0]
            status, audit, _ = self.call("GET", f"/api/projects/{p.pid}/context/audit")
            self.assertEqual(status, 200, audit)
            self.assertIn(g["id"], [x["id"] for x in audit["groups"]])
            self.assertEqual(len(g["projects"]), 2)
            self.assertEqual(len(next(x for x in audit["groups"] if x["id"] == g["id"])["projects"]), 1)
            status, out, _ = self.call("POST", "/api/context/findings/file", {"group": g["id"], "person": "agent",
                                                                             "persona": "developer"})
            self.assertEqual(status, 403, out)
            status, out, _ = self.call("POST", "/api/context/findings/file", {"group": g["id"], "person": AINO,
                                                                             "persona": "developer"})
            self.assertEqual(status, 201, out)
            status, again, _ = self.call("POST", "/api/context/findings/file", {"group": g["id"], "person": AINO,
                                                                               "persona": "developer"})
            self.assertEqual((status, again["already"]), (200, True))
            status, gone, _ = self.call("POST", "/api/context/findings/file", {"group": "CF-0000000000",
                                                                              "person": AINO, "persona": "developer"})
            self.assertEqual(status, 404, gone)
            status, none, _ = self.call("POST", "/api/context/findings/file", {"person": AINO, "persona": "developer"})
            self.assertEqual(status, 400, none)


if __name__ == "__main__":
    unittest.main()
