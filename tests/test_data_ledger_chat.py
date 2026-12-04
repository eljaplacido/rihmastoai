"""Ask Rihma answers ledger activity and knowledge coverage from the records, with next steps (FR-DAT1-AC-10).

A project with a few days of records (people deciding, an automation running checks, its spec written) is asked
what automations did yesterday, who changed its spec and whether its ledger is intact; across projects the answer
counts each project's records and names a broken ledger; a confidential project's records are named by kind only;
"what did the agents do since yesterday?" stays the development trace's. An adopted project never read is asked
where Rihma's knowledge is thinnest: the gaps are named, not measured is never a failure, and the data area's fixes
are proposed. The Who acted view opens the window a Take me there asks for.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from graph_map_fixture import rich  # noqa: E402

from kernel import assistant, data_chat, data_ledger_chat, who_did  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
AINO = "Aino Example"


class LedgerTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = rich(self, title="Trail game")          # 2026-11-22 12:00: its spec written, Aino decided
        self.clock.advance(days=1)                       # 2026-11-23
        self.p.log("check_ran", {"automation": "AU-001", "check": "tests", "verdict": "passed"})
        self.p.log("check_ran", {"automation": "AU-001", "check": "secrets", "verdict": "passed"})
        self.clock.advance(days=1)                       # 2026-11-24: today
        self.p.log("check_ran", {"automation": "AU-001", "check": "tests", "verdict": "failed"})

    def ask(self, question: str, pid: str | None = None, persona: str = "developer") -> dict:
        return assistant.ask(self.factory, question, persona=persona, project_id=pid, person=AINO)

    def test_FR_DAT1_AC_10_what_automations_did_yesterday_is_counted_from_the_ledger_with_take_me_there(self):
        out = self.ask("What did automations do in Trail game yesterday?")
        self.assertEqual(out["matches"], ["who_did"], out)
        text = out["answer"]
        self.assertIn("Trail game, yesterday: 2 records by automations", text)
        seqs = [r["seq"] for r, _ in who_did.events(self.p) if r["kind"] == "check_ran"]
        self.assertIn(f"L-{seqs[1]} 2026-11-23 12:00", text)
        self.assertNotIn(f"L-{seqs[2]}", text, "today's run is not yesterday's")
        self.assertIn("Next step: Take me there opens Who acted", text)
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/who?window=7d", "control": "who_did"})
        today = self.ask("what did automations do today?", self.p.pid)
        self.assertIn("1 record by automations", today["answer"])
        self.assertEqual(today["navigate"]["route"], f"#/p/{self.p.pid}/who?window=24h")
        none = self.ask("what did people do today?", self.p.pid)
        self.assertIn("no records by people in its ledger", none["answer"])

    def test_FR_DAT1_AC_10_who_changed_the_spec_names_the_records_whose_kind_names_it(self):
        out = self.ask("Who changed the spec of Trail game?")
        self.assertEqual(out["matches"], ["who_did"], out)
        self.assertIn("the last 7 days: 1 record about the spec", out["answer"])
        self.assertIn("Spec written", out["answer"])
        ever = self.ask("who changed the decisions in Trail game ever?")
        self.assertIn("ever:", ever["answer"])
        self.assertIn(AINO.split()[0], ever["answer"])
        self.assertEqual(ever["navigate"]["route"], f"#/p/{self.p.pid}/who?window=all")

    def test_FR_DAT1_AC_10_a_confidential_project_is_answered_by_kind_only(self):
        self.p.log("decision", {"id": "D-0099", "kind": "question", "verdict": "answer", "card": "C-0001",
                                "person": AINO, "persona": "business_owner", "text": "the night shift lends drills"})
        self.p.update_meta(confidential=True)
        out = data_ledger_chat.ledger_answer(self.factory, self.p, "what did people do today?")
        self.assertIn("confidential: named by kind only", out["answer"])
        self.assertIn(f"{AINO} (person): decision", out["answer"])
        self.assertNotIn("Decided C-0001", out["answer"])
        self.assertNotIn("night shift", out["answer"])

    def test_FR_DAT1_AC_10_across_projects_the_records_per_project_and_every_ledgers_integrity(self):
        other = self.new(title="Loans desk")
        other.log("check_ran", {"automation": "AU-002", "check": "ci"})
        out = self.ask("what did automations do yesterday?")
        self.assertIn("Across your projects, yesterday, records by automations: Trail game: 2.", out["answer"])
        self.assertIn("2 of 2 ledgers are intact", out["answer"])
        self.assertEqual(out["navigate"]["route"], "#/data")
        self.assertIn("Trail game's ledger is intact: its hash chain of", self.ask("is its ledger intact?",
                                                                               self.p.pid)["answer"])
        path = other.path("ledger.jsonl")
        lines = path.read_text(encoding="utf-8").splitlines()
        rec = json.loads(lines[-1])
        rec["event"]["payload"]["check"] = "changed after"
        path.write_text("\n".join([*lines[:-1], json.dumps(rec)]) + "\n", encoding="utf-8")
        broken = self.ask("Are the ledgers intact?")
        self.assertIn("1 of 2 projects' ledgers are intact", broken["answer"])
        self.assertIn(f"broken: Loans desk at L-{rec['seq']}", broken["answer"])
        self.assertIn("report it", broken["answer"])
        self.assertEqual(broken["navigate"], {"route": "#/data", "control": "data_ledgers"})
        self.assertEqual(out["navigate"]["control"], "data_ledgers", "the ledgers card, pointed at")

    def test_FR_DAT1_AC_10_an_archived_project_is_not_among_the_busiest(self):
        old = self.new(title="Old desk")
        for check in ("ci", "lint", "tests"):
            old.log("check_ran", {"automation": "AU-003", "check": check})
        self.assertIn("Old desk: 3", self.ask("what did automations do today?")["answer"])
        old.update_meta(archived=True)
        out = self.ask("what did automations do today?")
        self.assertIn("records by automations: Trail game: 1.", out["answer"])
        self.assertNotIn("Old desk", out["answer"])

    def test_FR_DAT1_AC_10_the_ledgers_card_is_on_the_map_and_only_read(self):
        from kernel import parity
        from kernel.assistant_rules import ui_map
        from kernel.control_pages import CONTROL_PAGES

        control = {c["id"]: c for c in ui_map()["controls"]}["data_ledgers"]
        self.assertIn("hash chain", control["does"])
        self.assertIn("are the ledgers intact", control["synonyms"])
        self.assertIn("data_ledgers", parity.READS)
        self.assertEqual(CONTROL_PAGES["data_ledgers"], (None, "data_all"))
        js = (ROOT / "cockpit" / "static" / "data_view.js").read_text(encoding="utf-8")
        self.assertIn('"data-control": "data_ledgers"', js)

    def test_FR_DAT1_AC_10_the_development_trace_keeps_its_question(self):
        self.assertFalse(data_ledger_chat.asks_ledger("What did the agents do since yesterday?"))
        self.assertTrue(data_ledger_chat.asks_ledger("what did automations do in Trail game yesterday?"))
        self.assertFalse(data_ledger_chat.asks_ledger("who approved this release?"), "Review's question")
        self.assertFalse(data_ledger_chat.asks_ledger("what did AU-001 do?"), "an automation's own trace")
        self.assertIsNone(data_chat.answer(self.factory, "what happened since yesterday?", self.p, "developer"))

    def test_FR_DAT1_AC_10_the_who_acted_view_opens_the_window_asked_for(self):
        js = (ROOT / "cockpit" / "static" / "whoacted.js").read_text(encoding="utf-8")
        self.assertIn('get("window")', js)
        self.assertIn("askedWindow() || local.get", js)


class CoverageTest(FactoryTestCase):
    def test_FR_DAT1_AC_10_where_rihmas_knowledge_is_thinnest_names_the_gaps_and_proposes_the_fixes(self):
        p = self.new(title="Plain service")
        p.write("adopted.json", {"origin": {"kind": "local"}})
        for question in ("What are the context gaps?", "Where is Rihma's knowledge thinnest?"):
            out = assistant.ask(self.factory, question, persona="it", person=AINO)
            self.assertEqual(out["matches"], ["data_sources"], (question, out))
            self.assertIn("thinnest in 1 project. The most gaps: Plain service (", out["answer"])
            self.assertIn("its own plans none mapped", out["answer"])
            self.assertIn("never a failure", out["answer"])
            ops = [x["args"]["op"] for x in out["propose"] if x.get("action") == "act"]
            self.assertTrue(ops and set(ops) == {"apply_fixes"}, out["propose"])
        here = assistant.ask(self.factory, "What does Rihma not know about Plain service?", persona="it", person=AINO)
        self.assertIn("Plain service: Rihma's knowledge is thinnest at 3 sources", here["answer"])
        self.assertTrue(here["navigate"]["route"].startswith(f"#/p/{p.pid}/context?source="))
        least = assistant.ask(self.factory, "Which projects does Rihma understand least?", persona="it", person=AINO)
        self.assertIn("Where Rihma's knowledge of your", least["answer"], "the freshness answer stays")


if __name__ == "__main__":
    unittest.main()
