"""Data and context, every number traced (FR-DAT1; the owner's FB-0018 and FB-0014 for Data).

Each project's sources with what they hold, when they were read, how fresh they are (high within a day, medium
within a week, low beyond, none never) and whether the code moved on since; the data area of the scorecard and its
fixes, applied through Rihma's suggestions; a record by its id with its file and ledger trail; the home's stores
all named, incidents counted where they are kept, archived ledgers verified; Ask Rihma's answers; and the signed
sync of an adopted project's code.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from data_fixture import adopted  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import alignment_records as ar  # noqa: E402
from kernel import data_chat, data_scorecard, data_sources, data_stores, fixes_hub, record_trail, scorecard  # noqa: E402
from kernel.canon import Canon  # noqa: E402

AINO, DEV = "Aino Example", "developer"
SCAN = {"n": 1, "at": "2026-11-22T11:00:00Z", "by": {"person": AINO}, "revision": "a" * 40, "read_from": "upstream",
        "structure": {"tasks": [{}] * 19, "architecture": [{}] * 66, "ci": [{}] * 7, "contracts": [{}] * 3},
        "proposal": {"items": [{}] * 124, "summary": {}, "counts": {}}}


def row(rows, sid):
    return next(r for r in rows if r["id"] == sid)


class SourcesTest(FactoryTestCase):
    def test_FR_DAT1_AC_1_each_source_says_what_it_holds_when_it_was_read_how_fresh_and_what_fixes_it(self):
        p = adopted(self)
        rows = data_sources.sources(p)
        self.assertEqual(row(rows, "origin")["state"], "ok")
        self.assertIn("brought in to maintain from", row(rows, "origin")["detail"])     # not "no request yet"
        st = row(rows, "structure")
        self.assertEqual((st["state"], st["level"], st["fix"]), ("gap", "none", "data.structure.missing"))
        self.assertEqual(st["reread"]["path"], f"/api/projects/{p.pid}/repo-alignment/scan")
        self.assertEqual(row(rows, "repository")["reread"]["op"], "sync_upstream")
        # the real alignment scan's shape counts its structure and its proposal, never "0 items"
        p.write("alignment/scan.json", SCAN)
        st = data_sources.one(p, "structure")
        self.assertIn("19 tasks, 66 architecture notes, 7 CI files, 3 contracts", st["detail"])
        self.assertIn("124 items proposed", st["detail"])
        self.assertEqual((st["level"], st["state"], st["fix"]), ("high", "ok", None))   # an hour old at 12:00
        self.clock.advance(days=3)
        self.assertEqual(data_sources.one(p, "structure")["level"], "medium")
        self.clock.advance(days=5)
        st = data_sources.one(p, "structure")
        self.assertEqual((st["level"], st["state"], st["cell"], st["fix"]), ("low", "look", "old", "data.structure"))
        # read before a sync that brought new code: behind, with what moved
        a = p.read("adopted.json")
        a["last_sync"] = {"upstream": "b" * 40, "new_commits": 20, "files_changed": 532, "at": "2026-11-29T00:00:00Z"}
        p.write("adopted.json", a)
        self.clock.advance(days=-7)
        st = data_sources.one(p, "structure")
        self.assertEqual((st["state"], st["cell"], st["fix"]), ("look", "behind", "data.structure"))
        self.assertIn("20 new commits", st["behind"])
        # a project built here: its code is built here, nothing to read again; no own-plans or structure column
        built = self.new(title="Built here")
        ids = {r["id"] for r in data_sources.sources(built)}
        self.assertNotIn("structure", ids)
        self.assertNotIn("own_plans", ids)
        with self.assertRaises(KeyError):
            data_sources.one(built, "structure")

    def test_FR_DAT1_AC_1_the_summary_says_what_it_tells_and_what_to_do_from_its_own_numbers(self):
        adopted(self)
        self.new(title="Built here")
        s = data_sources.summary(self.factory)
        self.assertEqual(len(s["projects"]), 2)
        self.assertIn("2 projects", s["tells"])
        self.assertIn("1 with nothing to read again", s["tells"])
        self.assertIn("Loans of the data desk", s["do"])
        self.assertIn("Rihma can read 1 project again", s["do"])
        self.assertEqual(data_sources.explain([], {})["tells"], "No project is here yet, so Rihma knows nothing to show.")

    def test_FR_DAT1_AC_1_the_ai_tool_conventions_row_counts_its_parts_and_never_a_sample_projects_rules(self):
        from kernel import agent_rules, agent_rules_view, project_parts

        p = adopted(self)
        part, sample = self.tmp / "build-run", self.tmp / "kernel-part"
        (part / ".cursor" / "rules").mkdir(parents=True)
        (part / "AGENTS.md").write_text("Run the tests: `pytest`\n", encoding="utf-8")
        (part / ".cursor" / "rules" / "style.mdc").write_text("---\nalwaysApply: true\n---\nShort names.\n",
                                                               encoding="utf-8")
        (sample / "blueprint" / "run-a").mkdir(parents=True)
        (sample / "blueprint" / "run-a" / "CLAUDE.md").write_text("Run `npm test`\n", encoding="utf-8")
        before = data_sources.one(p, "conventions")["detail"]
        for folder, label in ((part, "build run"), (sample, "kernel")):
            project_parts.add(p, str(folder), label=label, person=AINO, persona=DEV)
        agent_rules.clear_cache()
        got = data_sources.one(p, "conventions")
        self.assertTrue(got["present"])
        self.assertEqual(got["detail"], before + "; in its parts: build run 2 files")   # not the sample's rules
        view = agent_rules_view.view(p)
        kernel = next(s for s in view["sources"] if s["label"] == "kernel")
        self.assertEqual((sum(kernel["counts"].values()), kernel["samples"]), (0, ["blueprint/run-a/"]))
        build = next(s for s in view["sources"] if s["label"] == "build run")
        self.assertEqual(sum(build["counts"].values()), 2)             # the AI tools view counts the same files
        # a record taken before the sample rule counts as the view does now
        mp = p.read("material.json")
        mp["agent_context"] = {"instructions": [{"path": "blueprint/run-a/CLAUDE.md"}],
                               "stated": [{"file": "blueprint/run-a/CLAUDE.md", "command": "npm test"}]}
        p.write("material.json", mp)
        self.assertTrue(data_sources.one(p, "conventions")["detail"].startswith("its main folder holds no"))


class ScorecardTest(FactoryTestCase):
    def test_FR_DAT1_AC_2_the_data_area_is_on_the_scorecard_and_its_fixes_read_a_source_again(self):
        p = adopted(self)
        self.new(title="Built here")
        g = scorecard.grid(self.factory, area="data")
        cols = [c["key"] for c in g["columns"]]
        for key in ("origin", "repository", "structure", "own_plans", "assessment", "ledger"):
            self.assertIn(key, cols)
        mine = next(r for r in g["rows"] if r["project"] == p.pid)
        self.assertEqual(mine["cells"]["structure"]["state"], "gap")
        self.assertEqual(mine["cells"]["structure"]["fix"], "data.structure.missing")
        self.assertEqual(mine["cells"]["structure"]["evidence_href"], f"#/p/{p.pid}/context?source=structure")
        self.assertEqual(mine["cells"]["own_plans"]["state"], "not_measured")          # none mapped: said, not hidden
        self.assertEqual(mine["cells"]["ledger"]["state"], "ok")
        built = next(r for r in g["rows"] if r["project"] != p.pid)
        self.assertEqual(built["cells"]["structure"]["state"], "na")
        # the fixes: one per source kind, on every project it fits, each its own operation
        fixes = {f["id"]: f for f in fixes_hub.view(self.factory)["fixes"] if f["area"] == "data"}
        self.assertEqual(fixes["data.structure.missing"]["op"], "align_scan")
        self.assertEqual(fixes["data.structure.missing"]["projects"], [p.pid])
        self.assertEqual(fixes["data.structure.missing"]["priority"], "P2")
        self.assertEqual(fixes["data.assessment.missing"]["op"], "run_assessment")
        self.assertIn("never read", fixes["data.structure.missing"]["evidence"]["said"])
        self.assertEqual(data_scorecard.provide(self.factory, p)[0].area, "data")


class TrailTest(FactoryTestCase):
    def test_FR_DAT1_AC_3_a_record_by_its_id_has_its_file_and_its_ledger_trail_and_reading_writes_nothing(self):
        p = self.new()
        card = Canon(p).card("change", "Add a return date")
        p.log("card_decided", {"card": card["id"], "verdict": "accept", "person": AINO, "persona": DEV,
                               "scenario": "held out"})
        before = len(p.ledger().records())
        rec = record_trail.record(p, card["id"])
        self.assertEqual((rec["kind"], rec["file"]), ("card", f"canon/inbox/{card['id']}.json"))
        self.assertEqual(rec["title"], "Add a return date")
        last = rec["trail"][-1]
        self.assertEqual(last["kind"], "card_decided")
        self.assertEqual(last["who"]["name"], AINO)
        self.assertNotIn("scenario", last["payload"])                              # holdout detail never served
        self.assertEqual(last["redacted"], ["scenario"])
        seq = last["seq"]
        one = record_trail.record(p, f"L-{seq}")
        self.assertEqual((one["file"], one["line"]), ("ledger.jsonl", seq + 1))
        self.assertIn("hash", one["record"])
        listed = record_trail.records(p, "cards")
        self.assertEqual([r["ref"] for r in listed["rows"]], [card["id"]])
        with self.assertRaises(KeyError) as ctx:
            record_trail.record(p, "D-999")
        self.assertIn("Ids look like", str(ctx.exception))
        with self.assertRaises(KeyError):
            record_trail.records(p, "nonsense")
        self.assertEqual(len(p.ledger().records()), before)


class StoresTest(FactoryTestCase):
    def test_FR_DAT1_AC_4_every_store_is_named_incidents_counted_archived_ledgers_verified_and_said(self):
        from kernel import incidents
        from kernel.project_archive import archive

        home = Path(self.factory.home)
        p = self.new()
        old = self.new(title="Put away")
        archive(self.factory, old.pid, person=AINO, persona=DEV, reason="done")
        incidents.open_incident(self.factory, kind="job_failed", where="a test", message="it broke", project=p.pid)
        (home / "_journeys").mkdir()
        (home / "_journeys" / "guides.json").write_text("{}", encoding="utf-8")
        (home / "mystery").mkdir()
        (home / "mystery" / "x.bin").write_bytes(b"x" * 10)
        v = data_stores.view(self.factory)
        stores = {s["store"]: s for s in v["stores"]}
        self.assertEqual(stores["heal"]["label"], "Incidents and feedback")
        self.assertEqual(stores["_journeys"]["label"], "Guided journeys")
        self.assertTrue(stores["mystery"]["unnamed"])
        self.assertEqual(v["incidents"], {"total": 1, "open": 1})
        led = {l["project"]: l for l in v["ledgers"]}
        self.assertTrue(led[old.pid]["archived"])
        self.assertTrue(led[old.pid]["intact"])
        self.assertEqual(len(led[p.pid]["daily"]), 14)
        self.assertGreater(led[p.pid]["daily"][-1], 0)
        self.assertIn("1 archived", v["explain"]["ledgers"]["tells"].replace("1 of them archived", "1 archived"))
        self.assertIn("mystery", v["explain"]["stores"]["do"])
        self.assertIn("1 incident recorded, 1 still open", v["explain"]["incidents"]["tells"])
        d = data_stores.store_detail(self.factory, "projects")
        self.assertLessEqual({"Equipment loans", "Put away"}, {e["title"] for e in d["entries"]})
        self.assertIn("Kept:", d["said"])
        with self.assertRaises(KeyError):
            data_stores.store_detail(self.factory, "nowhere")


class ChatTest(FactoryTestCase):
    def test_FR_DAT1_AC_5_ask_rihma_answers_freshness_trails_and_disk_by_rule_with_the_next_step(self):
        p = adopted(self)
        a = data_chat.answer(self.factory, "how fresh is the data of Loans of the data desk?", None, DEV)
        self.assertEqual(a["navigate"]["control"], "data_sources")
        self.assertTrue(a["navigate"]["route"].startswith(f"#/p/{p.pid}/context?source="))
        self.assertIn("need you", a["answer"])
        self.assertTrue(any(x["args"]["op"] == "apply_fixes" for x in a["propose"]))
        a = data_chat.answer(self.factory, "which projects does Rihma understand least?", None, DEV)
        self.assertEqual(a["navigate"]["route"], "#/data")
        self.assertIn("Least understood: Loans of the data desk", a["answer"])
        card = Canon(p).card("change", "Add a return date")
        a = data_chat.answer(self.factory, f"trace {card['id']}", p, DEV)
        self.assertEqual(a["navigate"], {"route": f"#/p/{p.pid}/context?trace={card['id']}", "control": "record_trail"})
        self.assertIn("kept in canon/inbox", a["answer"])
        a = data_chat.answer(self.factory, "what takes the most disk?", None, DEV)
        self.assertEqual(a["navigate"]["control"], "data_cleanup")
        self.assertIn("What this home keeps on disk", a["answer"])
        self.assertIsNone(data_chat.answer(self.factory, "pause the project", p, DEV))


class RoutesTest(CockpitTestCase):
    def test_FR_DAT1_AC_5_the_routes_read_every_drill_and_the_sync_is_signed_and_recorded(self):
        p = adopted(self)
        status, out, _ = self.call("GET", "/api/data/sources")
        self.assertEqual(status, 200, out)
        self.assertIn("tells", out)
        self.assertEqual(out["grid"]["area"], "data")
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/data/source?source=structure")
        self.assertEqual(status, 200, out)
        self.assertEqual(out["source"]["fix"], "data.structure.missing")
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/data/source?source=origin")
        self.assertEqual(out["file"], "adopted.json")
        self.assertIn("baseline", json.dumps(out["record"]))
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/data/source?source=nonsense")
        self.assertEqual(status, 404)
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/trail?ref=L-0")
        self.assertEqual((status, out["ref"]), (200, "L-0"))
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/trail?ref=Q-404")
        self.assertEqual(status, 404)
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/records?kind=decisions")
        self.assertEqual((status, out["label"]), (200, "Decisions"))
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/ledger/recent?limit=3")
        self.assertEqual((status, len(out["records"])), (200, 3))
        status, out, _ = self.call("GET", "/api/data/store?store=projects")
        self.assertEqual(status, 200, out)
        # the sync: refused unsigned, done signed and recorded with who asked
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/data/sync", {"person": "assistant", "persona": DEV})
        self.assertEqual(status, 403)
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/data/sync", {"person": AINO, "persona": DEV})
        self.assertEqual(status, 200, out)
        self.assertEqual(out["verdict"], "passed")
        self.assertEqual(out["source"]["id"], "repository")
        done = p.ledger().of_kind("data_source_reread")[-1]["event"]["payload"]
        self.assertEqual((done["person"], done["source"]), (AINO, "repository"))
        built = self.new(title="Built here")
        status, out, _ = self.call("POST", f"/api/projects/{built.pid}/data/sync", {"person": AINO, "persona": DEV})
        self.assertEqual(status, 409)
        # a fix applied through Rihma's suggestions runs the source's own operation, signed once
        status, out, _ = self.call("POST", "/api/fixes/apply", {"fixes": ["data.structure.missing"],
                                                                "projects": [p.pid], "person": AINO, "persona": DEV})
        self.assertEqual(status, 200, out)
        self.assertEqual(len(out["applied"]), 1, out)
        self.assertTrue(p.path("alignment", "scan.json").exists())
        self.assertEqual(data_sources.one(p, "structure")["state"], "ok")
        self.assertEqual(ar.view(p)["scanned"], True)


class LargeStoreSizeTest(unittest.TestCase):
    """A large store is counted once per few minutes and says when; a small one is counted on every read."""

    def test_FR_DAT1_AC_1_a_large_store_is_counted_once_and_says_when(self):
        import tempfile
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            big, small = Path(tmp) / "big", Path(tmp) / "small"
            big.mkdir(); small.mkdir()
            (small / "a.txt").write_text("x", encoding="utf-8")
            data_stores.forget_sizes()
            with mock.patch.object(data_stores, "BIG", 3):
                for i in range(4):
                    (big / f"{i}.txt").write_text("x", encoding="utf-8")
                b, n, counted = data_stores._sized(big)
                self.assertEqual(n, 4)
                self.assertTrue(counted)
                (big / "more.txt").write_text("x", encoding="utf-8")
                self.assertEqual(data_stores._sized(big)[1], 4)            # reused, with when it was counted
                data_stores.forget_sizes()                                 # a clean-up forgets
                self.assertEqual(data_stores._sized(big)[1], 5)
                self.assertEqual(data_stores._sized(small)[:2], (1, 1))
                (small / "b.txt").write_text("x", encoding="utf-8")
                self.assertEqual(data_stores._sized(small), (2, 2, None))   # small: counted now, no time
            data_stores.forget_sizes()


if __name__ == "__main__":
    unittest.main()
