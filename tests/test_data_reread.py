"""Reading a stale source again (FR-DAT2-AC-1): the folder map and the AI tool conventions each have their signed
re-read, the drawer's confirmation says what is read, from where and what is written, and Ask Rihma proposes the same.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from data_fixture import adopted  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import data_chat, data_reread, data_scorecard, data_sources, fixes_hub  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402

AINO, DEV = "Aino Example", "developer"


def behind(p, clock) -> None:
    """The code synced after the folder map was read, at a revision it was not read at."""
    clock.advance(days=2)
    a = p.read("adopted.json", {})
    a["last_sync"] = {"at": clock.stamp(), "upstream": "f" * 40, "new_commits": 3}
    p.write("adopted.json", a)


class RereadTest(FactoryTestCase):
    def test_FR_DAT2_AC_1_the_folder_map_and_conventions_have_a_reread_that_says_what_it_reads(self):
        p = adopted(self)
        self.assertIs(data_sources.REREAD, data_reread.REREAD)
        for sid, op in (("material", "reread_material"), ("conventions", "record_agent_rules")):
            r = data_sources.one(p, sid)["reread"]
            self.assertEqual(r["op"], op, sid)
            self.assertIn("as last fetched", r["from"])
            self.assertFalse(r["model"])
            self.assertTrue(r["reads"] and r["writes"], r)
        self.assertEqual(data_sources.one(p, "material")["reread"]["path"],
                         f"/api/projects/{p.pid}/data/material/reread")

    def test_FR_DAT2_AC_1_taken_once_sources_are_a_fix_only_when_the_code_moved_on(self):
        p = adopted(self)
        self.clock.advance(days=40)
        self.assertIsNone(data_sources.one(p, "material")["fix"])          # old, but taken once: no fix
        behind(p, self.clock)
        row = data_sources.one(p, "material")
        self.assertEqual(row["fix"], "data.material", row)
        found = [f for f in fixes_hub.suggest(self.factory, p) if f["id"] == "data.material"]
        self.assertEqual(found[0]["op"], "reread_material")
        self.assertEqual(found[0]["title"], data_scorecard.TITLES["material"][0])

    def test_FR_DAT2_AC_1_reread_material_is_signed_and_records_the_new_map_with_its_revision(self):
        p = adopted(self)
        with self.assertRaises(DecisionRefused):
            data_reread.reread_material(p, person="assistant", persona=DEV)
        before = len(p.ledger().of_kind("material_scanned"))
        out = data_reread.reread_material(p, person=AINO, persona=DEV)
        self.assertIn("Nothing was sent to a model", out["said"])
        recs = p.ledger().of_kind("material_scanned")
        self.assertEqual(len(recs), before + 1)
        self.assertEqual(recs[-1]["event"]["payload"]["person"], AINO)
        mp = p.read("material.json")
        self.assertEqual(mp["revision"], out["revision"])
        self.assertTrue(p.path("material.md").exists())

    def test_FR_DAT2_AC_1_a_folder_not_on_this_computer_is_not_measured_never_failed(self):
        p = self.new(title="Folder only")
        p.write("material.json", {"folder": str(self.tmp / "gone"), "totals": {}, "files": []})
        with self.assertRaises(ValueError) as cm:
            data_reread.reread_material(p, person=AINO, persona=DEV)
        self.assertIn("not measured", str(cm.exception))
        self.assertTrue(data_reread.describe("material", p)["not_measured"])

    def test_FR_DAT2_AC_1_a_newer_record_of_the_agent_rules_changes_the_counts_shown(self):
        p = adopted(self)
        doc = {"found": True, "instructions": [{"path": f"docs/rule{i}.md"} for i in range(4)], "stated": [],
               "skills": [], "mcp": []}
        p.write("agent_context.json", doc)
        p.log("agent_context_read", {"person": AINO, "persona": DEV, "files": 4})
        self.assertIn("4 instruction files", data_sources.one(p, "conventions")["detail"])

    def test_FR_DAT2_AC_1_ask_rihma_proposes_the_reread_with_what_it_reads(self):
        p = adopted(self)
        a = data_chat.answer(self.factory, "read the folder map again", p, DEV)
        self.assertEqual(a["navigate"]["control"], "data_reread")
        self.assertIn("Nothing is sent to a model", a["answer"])
        op = a["propose"][0]["args"]
        self.assertEqual((op["op"], op["call"]["path"]), ("reread_material", f"/api/projects/{p.pid}/data/material/"
                                                                             "reread"))
        a = data_chat.answer(self.factory, "refresh the conventions", p, DEV)
        self.assertEqual(a["propose"][0]["args"]["op"], "record_agent_rules")

    def test_FR_DAT2_AC_1_the_command_line_reads_the_folder_map_again_signed(self):
        import contextlib
        import io

        from kernel.cli import main

        p = adopted(self)
        before = len(p.ledger().of_kind("material_scanned"))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--home", str(self.factory.home), "data", "reread", p.pid, "--person", AINO,
                         "--persona", DEV])
        self.assertEqual(code, 0, err.getvalue())
        self.assertIn("Nothing was sent to a model", json.loads(out.getvalue())["said"])
        self.assertEqual(len(p.ledger().of_kind("material_scanned")), before + 1)


class RereadRouteTest(CockpitTestCase):
    def test_FR_DAT2_AC_1_the_route_reads_it_again_signed_and_says_not_measured_for_a_missing_folder(self):
        p = adopted(self)
        path = f"/api/projects/{p.pid}/data/material/reread"
        status, out, _ = self.call("POST", path, {"person": "assistant", "persona": DEV})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("POST", path, {"person": AINO, "persona": DEV})
        self.assertEqual(status, 200, out)
        self.assertEqual(out["source"]["id"], "material")
        self.assertEqual(out["source"]["state"], "ok")
        gone = self.new(title="Folder only")
        gone.write("material.json", {"folder": str(self.tmp / "gone"), "totals": {}, "files": []})
        status, out, _ = self.call("POST", f"/api/projects/{gone.pid}/data/material/reread",
                                   {"person": AINO, "persona": DEV})
        self.assertEqual(status, 400, out)
        self.assertIn("not measured", json.dumps(out))


if __name__ == "__main__":
    unittest.main()
