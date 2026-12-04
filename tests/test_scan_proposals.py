"""FR-OBD1-AC-3: what a scan proposes is accepted or dismissed, and a "Not this" is remembered across rescans.

A project with its own work list and an agent's session (tests/status_fakes.py) is scanned, decided on and scanned
again after its task list changed. Everything is invented in a temp folder; nothing reads the person's own home.
"""

from __future__ import annotations

import datetime as dt
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import status_fakes as sf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import (  # noqa: E402
    board_more_cards,
    organic_board,
    project_origin,
    project_scan,
    scan_proposals,
    scan_proposals_chat,
)
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.store import FixedClock  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}


class ProposalCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.clock = FixedClock(dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.factory.clock = self.clock
        project_origin.clear_cache()
        board_more_cards.clear_cache()
        root = Path(tempfile.mkdtemp(dir=self.tmp))
        self.p, self.main, self.run, self.home = sf.project(self.factory, root)

    def scan(self):
        return project_scan.scan(self.p, home=self.home, **DANA)

    def own(self):
        return {c["title"]: c for c in organic_board.board(self.p)["cards"]
                if c["source"]["kind"] in scan_proposals.AUTO_KINDS}

    def by_title(self, title):
        return next(c for c in project_scan.latest(self.p)["cards"] if c["title"] == title)


class DecideTest(ProposalCase):
    def test_FR_OBD1_AC_3_a_dismissed_card_stays_off_after_a_rescan_and_a_new_card_is_proposed(self):
        self.scan()
        sheet = scan_proposals.sheet(self.p)
        self.assertTrue(sheet["auto_own"])
        self.assertEqual(sheet["auto_own_from"], "platform default")
        first = sheet["proposed"]
        self.assertGreater(first, 0)
        self.assertEqual(organic_board.board(self.p)["proposed"], first)
        guide = self.by_title("Write the onboarding guide")
        logging = self.by_title("Tidy the logging")
        scan_proposals.decide(self.p, dismiss=[guide["id"]], accept=[logging["id"]], reason="not ours", **DANA)
        rec = self.p.ledger().records()[-1]["event"]
        self.assertEqual((rec["kind"], rec["payload"]["dismissed"], rec["payload"]["accepted"]),
                         ("scan_proposals_decided", 1, 1))
        (self.main / "TASKS.md").write_text(sf.TASKS_MD + "- [ ] Translate the sign-in page\n", encoding="utf-8")
        self.scan()                                                     # the card ids are stable across scans
        own = self.own()
        self.assertNotIn("Write the onboarding guide", own)
        self.assertIn("Tidy the logging", own)
        self.assertIn("Translate the sign-in page", own)                # shown: the project's own record
        proposed = {c["title"] for g in scan_proposals.sheet(self.p)["groups"] for c in g["cards"]}
        self.assertIn("Translate the sign-in page", proposed)          # and proposed, nobody decided it yet
        self.assertNotIn("Tidy the logging", proposed)
        self.assertNotIn("Write the onboarding guide", proposed)

    def test_FR_OBD1_AC_3_not_this_source_hides_that_sources_new_cards_and_restore_brings_them_back(self):
        self.scan()
        src = scan_proposals.source_key(self.by_title("Write the onboarding guide"))
        self.assertEqual(src, "TASKS.md")
        scan_proposals.decide(self.p, dismiss_source=[src], **DANA)
        (self.main / "TASKS.md").write_text(sf.TASKS_MD + "- [ ] Translate the sign-in page\n", encoding="utf-8")
        self.scan()
        own = self.own()
        self.assertNotIn("Translate the sign-in page", own)
        self.assertNotIn("Write the onboarding guide", own)
        self.assertIn("Remember the device", own)                         # another source is untouched
        scan_proposals.restore(self.p, [], sources=[src], **DANA)
        self.assertIn("Translate the sign-in page", self.own())

    def test_FR_OBD1_AC_3_with_the_projects_own_setting_off_only_accepted_cards_show(self):
        self.scan()
        keep = self.by_title("Remember the device")
        scan_proposals.decide(self.p, auto=False, accept=[keep["id"]], **DANA)
        sheet = scan_proposals.sheet(self.p)
        self.assertEqual((sheet["auto_own"], sheet["auto_own_from"]), (False, "this project's own setting"))
        self.assertEqual(set(self.own()), {"Remember the device"})
        scan_proposals.decide(self.p, accept="all", **DANA)
        self.assertGreater(len(self.own()), 3)

    def test_FR_OBD1_AC_3_an_unsigned_or_empty_decision_is_refused_and_writes_nothing(self):
        self.scan()
        n = len(self.p.ledger().records())
        with self.assertRaises(DecisionRefused):
            scan_proposals.decide(self.p, dismiss=["own-x"], person="", persona="developer")
        with self.assertRaises(ValueError):
            scan_proposals.decide(self.p, **DANA)
        self.assertEqual(len(self.p.ledger().records()), n)
        self.assertFalse(self.p.path(scan_proposals.FILE).exists())

    def test_FR_OBD1_AC_3_never_scanned_the_sheet_says_so(self):
        sheet = scan_proposals.sheet(self.p)
        self.assertFalse(sheet["scanned"])
        self.assertIn("Never scanned", sheet["said"])


class ChatTest(ProposalCase):
    def test_FR_OBD1_AC_3_ask_rihma_lists_the_proposals_and_proposes_accept_all_or_not_this(self):
        never = scan_proposals_chat.answer(self.factory, "what did the scan propose?", self.p, "developer")
        self.assertEqual(never["propose"][0]["args"]["op"], "scan_project")
        self.scan()
        listed = scan_proposals_chat.answer(self.factory, "what did the scan propose?", self.p, "developer")
        self.assertIn("TASKS.md", listed["answer"])
        self.assertIn("Accept all", listed["answer"])
        every = scan_proposals_chat.answer(self.factory, "accept all scan proposals", self.p, "developer")
        self.assertEqual(every["propose"][0]["args"]["call"]["body"], {"accept": "all"})
        one = scan_proposals_chat.answer(self.factory, "not this: Write the onboarding guide", self.p, "developer")
        args = one["propose"][0]["args"]
        self.assertEqual((args["op"], args["dismiss"]), ("dismiss_scan_proposal",
                                                          [self.by_title("Write the onboarding guide")["id"]]))

    def test_FR_OBD1_AC_3_the_whole_ask_chain_takes_it(self):
        from kernel import assistant

        self.scan()
        out = assistant.ask(self.factory, "what did the scan propose?", persona="developer", project_id=self.p.pid)
        self.assertEqual(out["navigate"]["control"], "scan_proposals")


class ChatParityTest(ProposalCase):
    """Every control of the sheet is doable through Ask Rihma (M-235): Restore, Not this source and the project's own
    setting for its own records, each proposed by rule from the sheet's state."""

    def ask(self, question: str) -> dict:
        from kernel import assistant

        return assistant.ask(self.factory, question, persona="developer", project_id=self.p.pid, person="Dana")

    @staticmethod
    def acts(out: dict) -> list:
        return [p["args"] for p in out.get("propose") or [] if p.get("action") == "act"]

    def test_FR_OBD1_AC_3_ask_rihma_lists_the_dismissed_and_proposes_restore(self):
        self.scan()
        guide = self.by_title("Write the onboarding guide")
        src = scan_proposals.source_key(self.by_title("Remember the device"))
        scan_proposals.decide(self.p, dismiss=[guide["id"]], dismiss_source=[src], **DANA)
        every = self.ask("bring back the dismissed cards")
        self.assertIn("Write the onboarding guide", every["answer"])
        self.assertIn(src, every["answer"])
        self.assertEqual([(a["op"], a["call"]["body"]) for a in self.acts(every)],
                         [("restore_scan_proposal", {"ids": [guide["id"]], "sources": [src]})])
        for question in ("restore dismissed card: onboarding guide", "bring back Write the onboarding guide"):
            one = self.acts(self.ask(question))
            self.assertEqual([(a["op"], a["call"]["body"]) for a in one],
                             [("restore_scan_proposal", {"ids": [guide["id"]]})], question)
        scan_proposals.restore(self.p, [guide["id"]], sources=[src], **DANA)
        none = self.ask("bring back the dismissed cards")
        self.assertEqual(self.acts(none), [])
        self.assertIn("Nothing is dismissed", none["answer"])

    def test_FR_OBD1_AC_3_ask_rihma_proposes_not_this_source(self):
        self.scan()
        out = self.ask("not this source: TASKS.md")
        self.assertEqual([(a["op"], a["call"]["body"]) for a in self.acts(out)],
                         [("dismiss_scan_source", {"dismiss_source": ["TASKS.md"], "reason": "not this source"})])
        unknown = self.ask("not this source: nowhere.md")
        self.assertEqual(self.acts(unknown), [])
        self.assertIn("TASKS.md", unknown["answer"])                     # the sources it can dismiss are listed

    def test_FR_OBD1_AC_3_ask_rihma_says_whose_setting_shows_own_records_and_proposes_the_change(self):
        self.scan()
        off = self.ask("show only accepted cards")
        self.assertIn("platform default", off["answer"])
        self.assertEqual([(a["op"], a["call"]["body"]) for a in self.acts(off)],
                         [("set_scan_auto_own", {"auto_own": False})])
        scan_proposals.decide(self.p, auto=False, **DANA)
        state = self.ask("do its own records show without accepting?")
        self.assertIn("this project's own setting", state["answer"])
        self.assertEqual([a["call"]["body"] for a in self.acts(state)], [{"auto_own": True}])
        on = self.ask("show the project's own records without accepting")
        self.assertEqual([a["call"]["body"] for a in self.acts(on)], [{"auto_own": True}])
        same = self.ask("show only accepted cards")
        self.assertEqual(self.acts(same), [])
        self.assertIn("already", same["answer"])


class RouteTest(CockpitTestCase):
    def test_FR_OBD1_AC_3_the_routes_read_the_sheet_and_decide_signed(self):
        import board_fakes as bf

        p = self.new(title="Bookings")
        bf.scan_doc(p, [bf.card()], number=1)
        base = f"/api/projects/{p.pid}/scan/proposals"
        status, sheet, _ = self.call("GET", base)
        self.assertEqual((status, sheet["proposed"]), (200, 1))
        status, out, _ = self.call("POST", base, {"dismiss": [bf.CARD], "person": "", "persona": "developer"})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("POST", base, {"dismiss": [bf.CARD], **DANA})
        self.assertEqual(status, 200, out)
        status, b, _ = self.call("GET", f"/api/projects/{p.pid}/board/organic")
        self.assertEqual([c for c in b["cards"] if c["id"] == bf.CARD], [])
        status, out, _ = self.call("POST", base + "/restore", {"ids": [bf.CARD], **DANA})
        self.assertEqual(status, 200, out)


class SourceProposalsTest(CockpitTestCase):
    """FR-STA1-AC-25: detected native sources accepted with one signature, ledgered as scan_accepted."""

    def test_FR_STA1_AC_25_accept_maps_keys_logs_scan_accepted_and_refuses_unsigned(self):
        from native_fixture import make_repo

        from kernel.attach import attach

        repo = self.tmp / "own-repo"
        make_repo(repo)
        proj = attach(self.factory, "Ledgered Sources", repo=repo, **DANA)
        offered = scan_proposals.sources(proj)
        self.assertGreaterEqual(len(offered), 1)
        keys = [p["key"] for p in offered[:2]]
        with self.assertRaises(DecisionRefused):
            scan_proposals.accept_sources(proj, keys, person="", persona="developer")
        status, bad, _ = self.call("POST", f"/api/projects/{proj.pid}/scan/accept",
                                   {"keys": keys, "person": "", "persona": "developer"})
        self.assertEqual(status, 403, bad)
        status, out, _ = self.call("POST", f"/api/projects/{proj.pid}/scan/accept", {"keys": keys, **DANA})
        self.assertEqual(status, 200, out)
        self.assertEqual(out["accepted"], keys)
        events = proj.ledger().of_kind("scan_accepted")
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["event"]["payload"]["keys"], keys)
        remaining = {p["key"] for p in scan_proposals.sources(proj)}
        for k in keys:
            self.assertNotIn(k, remaining)


if __name__ == "__main__":
    import unittest

    unittest.main()
